"""Stage-cached PipelineOrchestrator and sequential laptop-safe embedded worker."""

from __future__ import annotations

import asyncio
import gc
import logging
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

from music_vibe.core.database import Database, ProjectRecord
from music_vibe.core.events import EventBus
from music_vibe.core.storage import ProjectWorkspace
from music_vibe.llm.base import LLMProvider
from music_vibe.llm.vocal_critic import LocalAcousticsVocalCritic, VocalCriticBackend
from music_vibe.mir import LocalPythonMIRRunner, MIRRunner
from music_vibe.profiles import GenreProfileRegistry, default_profile_registry
from music_vibe.storyboard import StoryboardDraft, VideoRenderStatus, build_initial_storyboard
from music_vibe.theory import (
    AnalyzerRegistry,
    MusicalIR,
    apply_overrides,
    default_analyzer_registry,
)
from music_vibe.video import VideoRenderRunner, detect_best_h264_encoder

PIPELINE_STAGES: tuple[str, ...] = ("mir", "theory", "essay", "storyboard")


@dataclass
class AnalysisTask:
    job_id: str
    project_id: str
    force_stages: tuple[str, ...] = ()


@dataclass
class VideoRenderTask:
    job_id: str
    project_id: str


WorkerTask = AnalysisTask | VideoRenderTask


class PipelineOrchestrator:
    """Runs stage-cached analysis and 4K video renders sequentially so laptop peak RAM stays bounded."""

    def __init__(
        self,
        *,
        db: Database,
        projects_dir: Path,
        event_bus: EventBus,
        llm_provider: LLMProvider,
        mir_runner: MIRRunner | None = None,
        vocal_critic: VocalCriticBackend | None = None,
        video_renderer: VideoRenderRunner | None = None,
        profile_registry: GenreProfileRegistry = default_profile_registry,
        analyzer_registry: AnalyzerRegistry = default_analyzer_registry,
    ) -> None:
        self.db = db
        self.projects_dir = projects_dir
        self.event_bus = event_bus
        self.llm_provider = llm_provider
        self.mir_runner = mir_runner or LocalPythonMIRRunner()
        self.vocal_critic = vocal_critic or LocalAcousticsVocalCritic()
        self.video_renderer = video_renderer or VideoRenderRunner()
        self.profile_registry = profile_registry
        self.analyzer_registry = analyzer_registry

        self._queue: asyncio.Queue[WorkerTask] = asyncio.Queue()
        self._worker_task: asyncio.Task[None] | None = None

    def workspace_for(self, project_id: str) -> ProjectWorkspace:
        return ProjectWorkspace(self.projects_dir / project_id)

    def start_worker(self) -> None:
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._worker_loop(), name="music-vibe-worker")

    async def stop_worker(self) -> None:
        if self._worker_task is not None and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass

    async def enqueue_analysis(
        self,
        project_id: str,
        *,
        force_stages: Iterable[str] = (),
    ) -> str:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        self.db.create_job(job_id=job_id, project_id=project_id, job_type="analyze")
        self.db.update_project(project_id, status="queued", current_stage="queued", error_message="")
        self.event_bus.publish(
            project_id,
            "stage_update",
            {"job_id": job_id, "status": "queued", "stage": "queued", "progress": 0.0, "message": "Queued for sequential laptop execution"},
        )
        await self._queue.put(AnalysisTask(job_id=job_id, project_id=project_id, force_stages=tuple(force_stages)))
        return job_id

    async def enqueue_video_render(self, project_id: str) -> VideoRenderStatus:
        """Queue a sequential 4K/1080p MP4 render so it never overlaps with MIR."""
        project = self.db.get_project(project_id)
        if project is None:
            raise KeyError(f"Project '{project_id}' not found")
        ws = self.workspace_for(project_id)
        draft = ws.load_storyboard()
        if draft is None:
            raise ValueError("Storyboard draft must exist before rendering video.")
        job_id = f"render_{uuid.uuid4().hex[:10]}"
        _, encoder = detect_best_h264_encoder()
        status = VideoRenderStatus(
            status="queued",
            job_id=job_id,
            resolution=draft.video_config.resolution,
            fps=draft.video_config.fps,
            encoder=encoder,
            engine="remotion_cli",
            progress=0.0,
            message=f"Queued {draft.video_config.resolution} MP4 render",
        )
        ws.save_render_status(status)
        self.db.create_job(job_id=job_id, project_id=project_id, job_type="render_video")
        self.event_bus.publish(
            project_id,
            "video_render",
            status.model_dump(),
        )
        await self._queue.put(VideoRenderTask(job_id=job_id, project_id=project_id))
        return status

    async def _worker_loop(self) -> None:
        while True:
            task = await self._queue.get()
            try:
                if isinstance(task, VideoRenderTask):
                    await self.run_video_render(task.project_id, job_id=task.job_id)
                else:
                    await self.run_analysis(task.project_id, job_id=task.job_id, force_stages=task.force_stages)
            except Exception as exc:  # noqa: BLE001
                # Errors are persisted into DB/status and published via SSE inside run_* methods.
                logger.warning("Background worker task %s failed: %s", task.job_id, exc)
            finally:
                self._queue.task_done()

    async def run_analysis(
        self,
        project_id: str,
        *,
        job_id: str | None = None,
        force_stages: Iterable[str] = (),
    ) -> ProjectRecord:
        """Execute pipeline stages sequentially, reusing cached artifacts whenever possible."""
        force_set = set(force_stages)
        project = self.db.get_project(project_id)
        if project is None:
            raise KeyError(f"Project '{project_id}' not found")

        workspace = self.workspace_for(project_id)
        workspace.ensure_dirs()
        profile = self.profile_registry.get(project.genre_profile)

        def emit(stage: str, progress: float, message: str, status: str = "analyzing") -> None:
            self.db.update_project(
                project_id,
                status=status,
                current_stage=stage,
                progress=progress,
                completed_stages=workspace.detected_cached_stages(),
            )
            if job_id:
                self.db.update_job(job_id, status="running" if status == "analyzing" else status, stage=stage, progress=progress, message=message)
            self.event_bus.publish(
                project_id,
                "stage_update",
                {
                    "job_id": job_id,
                    "status": status,
                    "stage": stage,
                    "progress": progress,
                    "message": message,
                    "completed_stages": workspace.detected_cached_stages(),
                },
            )

        try:
            # Stage 1: Symbolic Score Ingestion or Local Python MIR (cached in mir/raw_analysis.json)
            raw_ir = workspace.load_raw_ir()
            if raw_ir is None or "mir" in force_set:
                score_path = workspace.get_score_path(project.score_filename)
                audio_path = workspace.get_audio_path(project.audio_filename)
                if score_path is None and audio_path is None:
                    raise FileNotFoundError(
                        "Cannot run analysis without an uploaded audio or symbolic score file."
                    )

                def mir_cb(substage: str, pct: float, msg: str) -> None:
                    emit(substage, round(0.1 + pct * 0.45, 2), msg)

                if score_path is not None:
                    from music_vibe.mir.symbolic import extract_symbolic_ir

                    mode_msg = (
                        f"hybrid symbolic ({score_path.name}) + audio ({audio_path.name})"
                        if audio_path is not None
                        else f"symbolic score ({score_path.name})"
                    )
                    emit("mir", 0.1, f"Extracting {mode_msg} for {profile.display_name}")
                    stem_backend = getattr(self.mir_runner, "stem_backend", "auto")
                    raw_ir = await asyncio.to_thread(
                        extract_symbolic_ir,
                        score_path,
                        project.title,
                        profile,
                        workspace.root,
                        audio_path=audio_path,
                        stem_backend=stem_backend,
                        on_progress=mir_cb,
                    )
                else:
                    assert audio_path is not None
                    emit("mir", 0.1, f"Running {self.mir_runner.name} for {profile.display_name}")
                    raw_ir = await asyncio.to_thread(
                        self.mir_runner.extract,
                        audio_path,
                        project.title,
                        profile,
                        workspace.root,
                        mir_cb,
                    )
                workspace.save_raw_ir(raw_ir)
                gc.collect()
            else:
                emit("mir", 0.55, "Loaded cached MIR output (skipping heavy audio models)")

            # Stage 2: Symbolic Theory & Conditional Vocal Performance Passes
            if workspace.load_analysis() is None or "theory" in force_set or "mir" in force_set:
                emit("theory", 0.65, f"Running {profile.display_name} analyzer DAG ({', '.join(profile.analyzer_passes)})")
                overrides = workspace.load_overrides()
                ir = apply_overrides(raw_ir, overrides)
                vocals_stem = workspace.mir_dir / "stems" / "vocals.wav"
                if ir.vocal_analysis.present and vocals_stem.exists() and self.vocal_critic.name != "local_acoustics":
                    ir.vocal_analysis = await self.vocal_critic.enrich(
                        vocals_stem, ir.vocal_analysis, genre_name=profile.display_name
                    )
                pass_results = self.analyzer_registry.run_all(ir, profile)
                workspace.save_analysis(ir)
                summary_notes = ", ".join(
                    f"{r.pass_id}:{'skipped' if r.skipped else 'ok'}" for r in pass_results
                )
                emit("theory", 0.75, f"Theory & vocal analysis complete ({summary_notes})")
            else:
                ir = workspace.load_analysis()
                assert ir is not None
                emit("theory", 0.75, "Loaded cached theory analysis")

            # Stage 3: Grounded Theory & Vocal Essay
            if workspace.load_essay() is None or "essay" in force_set or "theory" in force_set:
                emit("essay", 0.85, f"Generating grounded essay via {self.llm_provider.provider_name}")
                essay_md = await self.llm_provider.generate_essay(ir, profile, language=project.language)
                workspace.save_essay(
                    essay_md,
                    depth="intermediate",
                    provider=self.llm_provider.provider_name,
                    language=project.language,
                )
            else:
                emit("essay", 0.85, "Loaded cached analysis essay")

            # Stage 4: 4K Video Draft & Visual Storyboard
            existing_draft = workspace.load_storyboard()
            if existing_draft is None or "storyboard" in force_set or "theory" in force_set:
                emit("storyboard", 0.95, "Building 4K visual storyboard & timeline draft")
                draft: StoryboardDraft = build_initial_storyboard(ir, profile, language=project.language)
                if existing_draft is not None:
                    draft.video_config = existing_draft.video_config
                    draft.qa_comparisons = existing_draft.qa_comparisons
                workspace.save_storyboard(draft)
            else:
                emit("storyboard", 0.95, "Loaded cached video storyboard draft")

            emit("draft_ready", 1.0, "Analysis & 4K video draft ready for review", status="draft_ready")
            if job_id:
                self.db.update_job(job_id, status="completed", stage="draft_ready", progress=1.0, message="Completed")
            updated = self.db.get_project(project_id)
            assert updated is not None
            return updated

        except Exception as exc:
            self.db.update_project(project_id, status="failed", error_message=str(exc))
            if job_id:
                self.db.update_job(job_id, status="failed", message=str(exc))
            self.event_bus.publish(
                project_id,
                "stage_update",
                {"job_id": job_id, "status": "failed", "stage": "failed", "progress": 0.0, "message": str(exc)},
            )
            raise

    async def rederive_after_overrides(self, project_id: str) -> MusicalIR:
        """Fast re-derivation after user edits overrides.json (skips MIR completely)."""
        await self.run_analysis(project_id, force_stages=("theory", "storyboard"))
        ir = self.workspace_for(project_id).load_analysis()
        assert ir is not None
        return ir

    async def run_video_render(self, project_id: str, *, job_id: str | None = None) -> VideoRenderStatus:
        """Execute a 4K/1080p MP4 render and stream live progress over SSE."""
        project = self.db.get_project(project_id)
        if project is None:
            raise KeyError(f"Project '{project_id}' not found")
        ws = self.workspace_for(project_id)
        ir = ws.load_analysis()
        draft = ws.load_storyboard()
        if ir is None or draft is None:
            raise ValueError("Analysis and storyboard draft must exist before rendering video.")

        _, encoder = detect_best_h264_encoder()
        resolution = draft.video_config.resolution
        fps = draft.video_config.fps

        def emit_progress(pct: float, message: str) -> None:
            st = VideoRenderStatus(
                status="rendering",
                job_id=job_id,
                resolution=resolution,
                fps=fps,
                encoder=encoder,
                engine="remotion_cli",
                progress=round(pct, 3),
                message=message,
            )
            ws.save_render_status(st)
            if job_id:
                self.db.update_job(job_id, status="running", stage="video_render", progress=pct, message=message)
            self.event_bus.publish(project_id, "video_render", st.model_dump())

        emit_progress(0.05, f"Starting {resolution} @ {fps}fps video render")
        try:
            result = await asyncio.to_thread(
                self.video_renderer.render,
                project_id=project_id,
                ir=ir,
                draft=draft,
                workspace=ws,
                audio_filename=project.audio_filename,
                progress_cb=emit_progress,
            )
            result.job_id = job_id
            ws.save_render_status(result)
            if job_id:
                self.db.update_job(job_id, status="completed", stage="video_render", progress=1.0, message=result.message)
            self.event_bus.publish(project_id, "video_render", result.model_dump())
            gc.collect()
            return result
        except Exception as exc:
            failed = VideoRenderStatus(
                status="failed",
                job_id=job_id,
                resolution=resolution,
                fps=fps,
                encoder=encoder,
                engine="remotion_cli",
                progress=0.0,
                message="Video render failed",
                error=str(exc),
            )
            ws.save_render_status(failed)
            if job_id:
                self.db.update_job(job_id, status="failed", stage="video_render", message=str(exc))
            self.event_bus.publish(project_id, "video_render", failed.model_dump())
            raise
