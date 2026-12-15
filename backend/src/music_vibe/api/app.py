"""FastAPI application with REST + SSE endpoints for Music Vibe Phase 1."""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from music_vibe import __version__

logger = logging.getLogger("music_vibe.startup")


def _startup_log(message: str) -> None:
    """Emit immediate startup progress when launched via `music-vibe start`."""
    logger.info(message)
    if os.environ.get("MUSIC_VIBE_CLI_START") == "1":
        sys.stdout.write(f"[music-vibe] {message}\n")
        sys.stdout.flush()


_startup_log("Loading MIR, sheet music notation, essay, and theory modules...")

from music_vibe.config import Settings, get_settings
from music_vibe.core import (
    Database,
    EventBus,
    PipelineOrchestrator,
    ProjectRecord,
    export_bundle_bytes,
    import_bundle_bytes,
)
from music_vibe.essay import (
    HydratedEssay,
    export_essay_markdown,
    export_essay_print_html,
    validate_and_hydrate_essay,
)
from music_vibe.llm import create_llm_provider
from music_vibe.llm.vocal_critic import create_vocal_critic
from music_vibe.mir import (
    SYMBOLIC_EXTENSIONS,
    LocalPythonMIRRunner,
    is_basic_pitch_available,
    is_demucs_available,
    is_muscriptor_available,
    is_symbolic_file,
)
from music_vibe.notation import (
    SheetMusicResult,
    export_midi_bytes,
    export_musicxml_bytes,
    render_printable_html,
    render_sheet_music,
)
from music_vibe.profiles import default_profile_registry
from music_vibe.storyboard import (
    QAComparisonSegment,
    StoryboardDraft,
    StoryboardValidationReport,
    VideoRenderStatus,
    build_initial_storyboard,
    validate_storyboard,
)
from music_vibe.synth import synthesize_qa_comparison_audio
from music_vibe.theory import MusicalIR, OverridesPatch, default_analyzer_registry, merge_overrides
from music_vibe.theory.ir import NotationFormat
from music_vibe.video import VideoRenderRunner, detect_best_h264_encoder


def _normalize_lang(language: str | None, default: str = "en") -> str:
    raw = (language or default or "en").strip().lower()
    return "zh" if raw.startswith("zh") else "en"


def _build_content_disposition(title: str, suffix: str, fallback_stem: str) -> str:
    """Build a latin-1 safe RFC 5987 Content-Disposition attachment header for Unicode filenames."""
    unicode_slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in title).strip("_-") or fallback_stem
    ascii_raw = "".join(
        ch if (ch.isascii() and ch.isalnum()) or ch in "-_" else "_" for ch in unicode_slug
    ).strip("_-")
    ascii_slug = ascii_raw if any(ch.isascii() and ch.isalnum() for ch in ascii_raw) else fallback_stem
    ascii_filename = f"{ascii_slug}{suffix}"
    utf8_filename = f"{unicode_slug}{suffix}"
    if utf8_filename == ascii_filename:
        return f'attachment; filename="{ascii_filename}"'
    encoded = quote(utf8_filename, safe="")
    return f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{encoded}"


class AnalyzeRequest(BaseModel):
    force_stages: list[str] = Field(default_factory=list)


class RegenerateEssayRequest(BaseModel):
    depth: str = "intermediate"
    custom_focus: str | None = None
    ai_mode: str | None = None
    excerpt_format: NotationFormat = "jianpu"
    language: Literal["en", "zh"] | None = None
    style: Literal["listening", "composition_arrangement"] = "listening"


class DraftQARequest(BaseModel):
    anchor_measure: int = Field(ge=1)
    question: str = Field(min_length=2)
    alternative_chord: str | None = None
    language: Literal["en", "zh"] | None = None
    what_if_type: Literal["chord_swap", "voicing", "bass_line", "rhythm", "re_orchestration"] | None = None
    voicing_style: Literal["default", "close", "open_spread", "shell", "quartal", "power", "arpeggio"] | None = None
    bass_pattern: Literal[
        "default", "whole_note", "half_note", "walking", "octave_pulse", "pedal", "syncopated", "none"
    ] | None = None
    rhythm_style: Literal[
        "default", "sustained_pad", "pop_syncopated", "jazz_swing", "arpeggio_8th", "bossa", "staccato_chop"
    ] | None = None
    arrangement_mode: Literal[
        "default", "full", "no_melody", "bass_and_melody", "chords_only", "octave_up", "octave_down"
    ] | None = None
    pedal_bass: str | None = None


class AutoStoryboardRequest(BaseModel):
    reset_qa: bool = False
    language: Literal["en", "zh"] | None = None


class VideoRenderRequest(BaseModel):
    resolution: str | None = None
    fps: int | None = None


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    _startup_log(f"Preparing data workspace and SQLite database at {cfg.db_path}...")
    cfg.ensure_dirs()

    db = Database(cfg.db_path)
    event_bus = EventBus()
    llm_provider = create_llm_provider(cfg)
    vocal_critic = create_vocal_critic(cfg)
    mir_runner = LocalPythonMIRRunner(
        stem_backend=cfg.stem_backend,
        transcription_backend=cfg.transcription_backend,
        muscriptor_model_size=cfg.muscriptor_model_size,
    )
    _startup_log(
        f"Initialized engines: AI={llm_provider.provider_name}, MIR={mir_runner.name}, "
        f"VocalCritic={vocal_critic.name}, Profiles={len(default_profile_registry.list_profiles())}"
    )
    video_renderer = VideoRenderRunner(api_base_url=f"http://{cfg.host}:{cfg.port}")
    orchestrator = PipelineOrchestrator(
        db=db,
        projects_dir=cfg.projects_dir,
        event_bus=event_bus,
        llm_provider=llm_provider,
        mir_runner=mir_runner,
        vocal_critic=vocal_critic,
        video_renderer=video_renderer,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        _startup_log("Starting embedded sequential background worker...")
        orchestrator.start_worker()
        _startup_log(f"Backend server ready at http://{cfg.host}:{cfg.port}")
        try:
            yield
        finally:
            await orchestrator.stop_worker()

    app = FastAPI(
        title="Music Vibe API",
        version=__version__,
        description="Laptop-first automatic music theory & vocal performance analysis backend.",
        lifespan=lifespan,
    )
    app.state.orchestrator = orchestrator

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.frontend_url, "http://127.0.0.1:3000", "http://localhost:3000"],
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose internals on app.state for clean testing and introspection
    app.state.settings = cfg
    app.state.db = db
    app.state.event_bus = event_bus
    app.state.orchestrator = orchestrator

    @app.get("/api/health")
    async def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "deployment_mode": "laptop_lightweight",
            "ai_mode": cfg.ai_mode,
            "default_language": cfg.language,
            "supported_languages": ["en", "zh"],
            "active_llm_provider": llm_provider.provider_name,
            "mir_runner": mir_runner.name,
            "vocal_critic_backend": vocal_critic.name,
            "optional_ml_available": {
                "demucs": is_demucs_available(),
                "muscriptor": is_muscriptor_available(),
                "basic_pitch": is_basic_pitch_available(),
            },
            "supported_symbolic_formats": sorted(SYMBOLIC_EXTENSIONS),
            "max_concurrent_jobs": cfg.max_concurrent_jobs,
            "registered_profiles": [p.id for p in default_profile_registry.list_profiles()],
            "registered_analyzers": default_analyzer_registry.list_passes(),
        }

    @app.get("/api/profiles")
    async def list_profiles() -> list[dict]:
        return [asdict(p) for p in default_profile_registry.list_profiles()]

    @app.get("/api/projects", response_model=list[ProjectRecord])
    async def list_projects() -> list[ProjectRecord]:
        return db.list_projects()

    @app.post("/api/projects", response_model=ProjectRecord, status_code=201)
    async def create_project(
        file: Annotated[UploadFile | None, File()] = None,
        score_file: Annotated[UploadFile | None, File()] = None,
        audio_file: Annotated[UploadFile | None, File()] = None,
        title: Annotated[str | None, Form()] = None,
        genre_profile: Annotated[str, Form()] = "modern_pop",
        ai_mode: Annotated[str | None, Form()] = None,
        language: Annotated[str | None, Form()] = None,
        auto_analyze: Annotated[bool, Form()] = True,
    ) -> ProjectRecord:
        if not default_profile_registry.has(genre_profile):
            raise HTTPException(status_code=400, detail=f"Unknown genre profile: {genre_profile}")

        if file is None and score_file is None and audio_file is None:
            raise HTTPException(
                status_code=400,
                detail="Upload at least one audio file or symbolic score file (MusicXML/MXL/MIDI).",
            )

        project_id = f"proj_{uuid.uuid4().hex[:10]}"
        resolved_lang = _normalize_lang(language, cfg.language)

        ws = orchestrator.workspace_for(project_id)
        saved_audio_name: str | None = None
        saved_score_name: str | None = None
        fallback_stem: str | None = None

        if file is not None:
            primary_name = Path(file.filename or "audio.wav").name
            primary_bytes = await file.read()
            if not primary_bytes:
                raise HTTPException(status_code=400, detail="Uploaded file is empty.")
            fallback_stem = Path(primary_name).stem
            if is_symbolic_file(primary_name):
                ws.save_score(primary_name, primary_bytes)
                saved_score_name = primary_name
            else:
                ws.save_audio(primary_name, primary_bytes)
                saved_audio_name = primary_name

        if score_file is not None:
            score_name = Path(score_file.filename or "score.musicxml").name
            if not is_symbolic_file(score_name):
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported symbolic score format '{Path(score_name).suffix}'. "
                    f"Supported: {', '.join(sorted(SYMBOLIC_EXTENSIONS))}",
                )
            score_bytes = await score_file.read()
            if not score_bytes:
                raise HTTPException(status_code=400, detail="Uploaded score_file is empty.")
            ws.save_score(score_name, score_bytes)
            saved_score_name = score_name
            fallback_stem = fallback_stem or Path(score_name).stem

        if audio_file is not None:
            audio_name = Path(audio_file.filename or "audio.wav").name
            if is_symbolic_file(audio_name):
                raise HTTPException(
                    status_code=400,
                    detail=f"'{audio_name}' is a symbolic score file; upload it as score_file instead of audio_file.",
                )
            audio_bytes = await audio_file.read()
            if not audio_bytes:
                raise HTTPException(status_code=400, detail="Uploaded audio_file is empty.")
            ws.save_audio(audio_name, audio_bytes)
            saved_audio_name = audio_name
            fallback_stem = Path(audio_name).stem

        project_title = (title or fallback_stem or "").strip() or "Untitled Track"

        record = db.create_project(
            project_id=project_id,
            title=project_title,
            audio_filename=saved_audio_name,
            score_filename=saved_score_name,
            genre_profile=genre_profile,
            ai_mode=ai_mode or cfg.ai_mode,
            language=resolved_lang,
        )

        if auto_analyze:
            await orchestrator.enqueue_analysis(project_id)
            updated = db.get_project(project_id)
            if updated:
                return updated
        return record

    @app.post("/api/projects/{project_id}/score", response_model=ProjectRecord)
    async def attach_project_score(
        project_id: str,
        file: Annotated[UploadFile, File(...)],
        reanalyze: Annotated[bool, Form()] = True,
    ) -> ProjectRecord:
        """Attach or replace a MusicXML/MXL/MIDI score on an existing project (e.g. MuScriptor export)."""
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        score_name = Path(file.filename or "score.musicxml").name
        if not is_symbolic_file(score_name):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported symbolic score format '{Path(score_name).suffix}'. "
                f"Supported: {', '.join(sorted(SYMBOLIC_EXTENSIONS))}",
            )
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded symbolic score file is empty.")

        ws = orchestrator.workspace_for(project_id)
        ws.save_score(score_name, content)
        ws.clear_notation_cache()
        updated = db.update_project(project_id, score_filename=score_name)
        assert updated is not None
        if reanalyze:
            await orchestrator.enqueue_analysis(project_id, force_stages=("mir", "theory", "essay", "storyboard"))
            refreshed = db.get_project(project_id)
            if refreshed is not None:
                return refreshed
        return updated

    @app.post("/api/projects/import", response_model=ProjectRecord, status_code=201)
    async def import_project_bundle(file: Annotated[UploadFile, File(...)]) -> ProjectRecord:
        raw = await file.read()
        if not raw:
            raise HTTPException(status_code=400, detail="Uploaded .mvibe.zip bundle is empty.")

        project_id = f"proj_{uuid.uuid4().hex[:10]}"
        ws = orchestrator.workspace_for(project_id)
        try:
            manifest = import_bundle_bytes(raw, ws)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid .mvibe.zip bundle: {exc}") from exc

        profile_id = manifest.genre_profile if default_profile_registry.has(manifest.genre_profile) else "modern_pop"
        cached = ws.detected_cached_stages()
        status = "draft_ready" if "storyboard" in cached else ("analyzing" if cached else "created")

        return db.create_project(
            project_id=project_id,
            title=manifest.title,
            audio_filename=manifest.audio_filename,
            score_filename=manifest.score_filename,
            genre_profile=profile_id,
            ai_mode=manifest.ai_mode,
            language=_normalize_lang(manifest.language, cfg.language),
            status=status,
            completed_stages=cached,
        )

    @app.get("/api/projects/{project_id}", response_model=ProjectRecord)
    async def get_project(project_id: str) -> ProjectRecord:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return record

    @app.get("/api/projects/{project_id}/bundle")
    async def download_project_bundle(
        project_id: str,
        include_audio: bool = Query(default=True),
    ) -> Response:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        data = export_bundle_bytes(record, ws, include_audio=include_audio)
        disposition = _build_content_disposition(record.title, ".mvibe.zip", project_id)
        return Response(
            content=data,
            media_type="application/zip",
            headers={"Content-Disposition": disposition},
        )

    @app.post("/api/projects/{project_id}/analyze")
    async def trigger_analysis(project_id: str, body: AnalyzeRequest | None = None) -> dict:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        force_stages = body.force_stages if body else []
        job_id = await orchestrator.enqueue_analysis(project_id, force_stages=force_stages)
        return {"project_id": project_id, "job_id": job_id, "status": "queued"}

    @app.get("/api/projects/{project_id}/events")
    async def stream_project_events(project_id: str) -> StreamingResponse:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")

        async def event_generator() -> AsyncIterator[str]:
            # Emit immediate snapshot so late-joining UI tabs sync immediately
            snapshot = {
                "event": "snapshot",
                "status": record.status,
                "stage": record.current_stage,
                "progress": record.progress,
                "completed_stages": record.completed_stages,
            }
            yield f"data: {json.dumps(snapshot)}\n\n"
            if record.status in {"draft_ready", "completed", "failed"}:
                return

            async for evt in event_bus.subscribe(project_id):
                yield f"data: {json.dumps(evt)}\n\n"
                if evt.get("status") in {"draft_ready", "completed", "failed"}:
                    break

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    @app.get("/api/projects/{project_id}/analysis", response_model=MusicalIR)
    async def get_analysis(project_id: str) -> MusicalIR:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ir = orchestrator.workspace_for(project_id).load_analysis()
        if ir is None:
            raise HTTPException(status_code=404, detail="Analysis not ready yet")
        return ir

    @app.patch("/api/projects/{project_id}/overrides", response_model=MusicalIR)
    async def patch_overrides(
        project_id: str,
        patch: OverridesPatch,
        merge: bool = Query(default=False),
    ) -> MusicalIR:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if patch.genre_profile and not default_profile_registry.has(patch.genre_profile):
            raise HTTPException(status_code=400, detail=f"Unknown genre profile: {patch.genre_profile}")
        ws = orchestrator.workspace_for(project_id)
        effective = merge_overrides(ws.load_overrides(), patch) if merge else patch
        ws.save_overrides(effective)
        ws.clear_notation_cache()
        if effective.genre_profile:
            db.update_project(project_id, genre_profile=effective.genre_profile)
        return await orchestrator.rederive_after_overrides(project_id)

    @app.get("/api/projects/{project_id}/audio")
    async def stream_project_audio(project_id: str) -> FileResponse:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        normalized = ws.mir_dir / "normalized_stereo.wav"
        source = ws.get_audio_path(record.audio_filename)
        target = source if source is not None else (normalized if normalized.exists() else None)
        if target is None:
            raise HTTPException(status_code=404, detail="No audio file stored for this project")
        media_map = {
            ".wav": "audio/wav",
            ".mp3": "audio/mpeg",
            ".flac": "audio/flac",
            ".m4a": "audio/mp4",
            ".ogg": "audio/ogg",
        }
        return FileResponse(
            path=str(target),
            media_type=media_map.get(target.suffix.lower(), "application/octet-stream"),
            filename=target.name,
        )

    @app.get("/api/projects/{project_id}/sheet-music", response_model=SheetMusicResult)
    async def get_sheet_music(
        project_id: str,
        notation_format: Annotated[NotationFormat, Query(alias="format")] = "dual_western_jianpu",
    ) -> SheetMusicResult:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        ir = ws.load_analysis()
        if ir is None:
            raise HTTPException(status_code=404, detail="Analysis not ready yet")

        ws.notation_dir.mkdir(parents=True, exist_ok=True)
        cache_path = ws.notation_dir / f"{notation_format}.json"
        if cache_path.exists():
            return SheetMusicResult.model_validate_json(cache_path.read_text(encoding="utf-8"))

        result = render_sheet_music(ir, notation_format)
        cache_path.write_text(result.model_dump_json(), encoding="utf-8")
        return result

    @app.get("/api/projects/{project_id}/sheet-music/export")
    async def export_sheet_music(
        project_id: str,
        export_type: Annotated[str, Query()] = "svg",
        notation_format: Annotated[NotationFormat, Query(alias="format")] = "dual_western_jianpu",
        language: Annotated[str | None, Query()] = None,
    ) -> Response:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        ir = ws.load_analysis()
        if ir is None:
            raise HTTPException(status_code=404, detail="Analysis not ready yet")

        if export_type == "musicxml":
            data = export_musicxml_bytes(ir)
            return Response(
                content=data,
                media_type="application/vnd.recordare.musicxml+xml",
                headers={
                    "Content-Disposition": _build_content_disposition(record.title, ".musicxml", project_id)
                },
            )
        if export_type == "midi":
            data = export_midi_bytes(ir)
            return Response(
                content=data,
                media_type="audio/midi",
                headers={
                    "Content-Disposition": _build_content_disposition(record.title, ".mid", project_id)
                },
            )

        result = render_sheet_music(ir, notation_format)
        if export_type == "print_html":
            resolved_lang = _normalize_lang(language, record.language)
            return HTMLResponse(content=render_printable_html(ir, result, language=resolved_lang))
        if export_type == "svg":
            return Response(
                content=result.svg.encode("utf-8"),
                media_type="image/svg+xml",
                headers={
                    "Content-Disposition": _build_content_disposition(
                        record.title, f"_{notation_format}.svg", project_id
                    )
                },
            )
        raise HTTPException(status_code=400, detail=f"Unsupported export_type: {export_type}")

    @app.get("/api/projects/{project_id}/essay", response_model=HydratedEssay)
    async def get_essay(
        project_id: str,
        excerpt_format: Annotated[NotationFormat, Query()] = "jianpu",
    ) -> HydratedEssay:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        markdown = ws.load_essay()
        ir = ws.load_analysis()
        if markdown is None or ir is None:
            raise HTTPException(status_code=404, detail="Essay not ready yet")
        meta = ws.load_essay_meta()
        return validate_and_hydrate_essay(
            markdown,
            ir,
            project_id=project_id,
            depth=meta.get("depth", "intermediate"),
            provider=meta.get("provider", "antigravity"),
            language=meta.get("language", record.language),
            excerpt_format=excerpt_format,
        )

    @app.post("/api/projects/{project_id}/essay/regenerate", response_model=HydratedEssay)
    async def regenerate_essay(project_id: str, req: RegenerateEssayRequest) -> HydratedEssay:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        ir = ws.load_analysis()
        if ir is None:
            raise HTTPException(status_code=400, detail="Run analysis before regenerating essay")
        profile = default_profile_registry.get(record.genre_profile)
        provider = create_llm_provider(cfg, override_mode=req.ai_mode or record.ai_mode)
        resolved_lang = _normalize_lang(req.language, record.language)
        markdown = await provider.generate_essay(
            ir,
            profile,
            depth=req.depth,
            custom_focus=req.custom_focus,
            language=resolved_lang,
            style=req.style,
        )
        ws.save_essay(markdown, depth=req.depth, provider=provider.provider_name, language=resolved_lang)
        if req.language and resolved_lang != record.language:
            db.update_project(project_id, language=resolved_lang)
        return validate_and_hydrate_essay(
            markdown,
            ir,
            project_id=project_id,
            depth=req.depth,
            provider=provider.provider_name,
            language=resolved_lang,
            excerpt_format=req.excerpt_format,
        )

    @app.get("/api/projects/{project_id}/essay/export")
    async def export_essay(
        project_id: str,
        export_type: Annotated[str, Query()] = "markdown",
        excerpt_format: Annotated[NotationFormat, Query()] = "jianpu",
        language: Annotated[str | None, Query()] = None,
    ) -> Response:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        markdown = ws.load_essay()
        ir = ws.load_analysis()
        if markdown is None or ir is None:
            raise HTTPException(status_code=404, detail="Essay not ready yet")
        meta = ws.load_essay_meta()
        resolved_lang = _normalize_lang(language, meta.get("language", record.language))
        hydrated = validate_and_hydrate_essay(
            markdown,
            ir,
            project_id=project_id,
            depth=meta.get("depth", "intermediate"),
            provider=meta.get("provider", "antigravity"),
            language=meta.get("language", record.language),
            excerpt_format=excerpt_format,
        )
        if export_type == "markdown":
            return Response(
                content=export_essay_markdown(hydrated),
                media_type="text/markdown; charset=utf-8",
                headers={
                    "Content-Disposition": _build_content_disposition(record.title, "_analysis.md", project_id)
                },
            )
        if export_type == "print_html":
            return HTMLResponse(content=export_essay_print_html(ir, hydrated, language=resolved_lang))
        raise HTTPException(status_code=400, detail=f"Unsupported export_type: {export_type}")

    @app.get("/api/projects/{project_id}/video/draft", response_model=StoryboardDraft)
    async def get_video_draft(project_id: str) -> StoryboardDraft:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        draft = orchestrator.workspace_for(project_id).load_storyboard()
        if draft is None:
            raise HTTPException(status_code=404, detail="Video draft not ready yet")
        return draft

    @app.get("/api/projects/{project_id}/video/draft/validation", response_model=StoryboardValidationReport)
    async def get_video_draft_validation(project_id: str) -> StoryboardValidationReport:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        ir = ws.load_analysis()
        draft = ws.load_storyboard()
        if ir is None or draft is None:
            raise HTTPException(status_code=404, detail="Analysis and video draft must exist first")
        return validate_storyboard(draft, ir)

    @app.post("/api/projects/{project_id}/video/draft/auto", response_model=StoryboardDraft)
    async def regenerate_video_draft(
        project_id: str,
        req: AutoStoryboardRequest | None = None,
    ) -> StoryboardDraft:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        ir = ws.load_analysis()
        if ir is None:
            raise HTTPException(status_code=400, detail="Run analysis before building video storyboard")
        existing = ws.load_storyboard()
        profile = default_profile_registry.get(record.genre_profile)
        resolved_lang = _normalize_lang(
            req.language if req else None,
            existing.video_config.language if existing else record.language,
        )
        fresh = build_initial_storyboard(ir, profile, language=resolved_lang)
        if existing is not None:
            fresh.video_config = existing.video_config.model_copy(update={"language": resolved_lang})
            if not (req and req.reset_qa):
                fresh.qa_comparisons = existing.qa_comparisons
        ws.save_storyboard(fresh)
        return fresh

    @app.put("/api/projects/{project_id}/video/draft", response_model=StoryboardDraft)
    async def save_video_draft(project_id: str, draft: StoryboardDraft) -> StoryboardDraft:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        ws.save_storyboard(draft)
        return draft

    @app.post("/api/projects/{project_id}/video/draft/qa", response_model=QAComparisonSegment)
    async def ask_draft_qa(project_id: str, req: DraftQARequest) -> QAComparisonSegment:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        ir = ws.load_analysis()
        draft = ws.load_storyboard()
        if ir is None or draft is None:
            raise HTTPException(status_code=400, detail="Analysis and video draft must exist first")

        provider = create_llm_provider(cfg, override_mode=record.ai_mode)
        resolved_lang = _normalize_lang(req.language, draft.video_config.language or record.language)
        qa_segment = await provider.answer_draft_qa(
            ir,
            anchor_measure=req.anchor_measure,
            question=req.question,
            alternative_chord=req.alternative_chord,
            language=resolved_lang,
            what_if_type=req.what_if_type,
            voicing_style=req.voicing_style,
            bass_pattern=req.bass_pattern,
            rhythm_style=req.rhythm_style,
            arrangement_mode=req.arrangement_mode,
            pedal_bass=req.pedal_bass,
        )
        qa_segment = synthesize_qa_comparison_audio(ir, qa_segment, ws.qa_audio_dir)
        draft.qa_comparisons.append(qa_segment)
        ws.save_storyboard(draft)
        return qa_segment

    @app.delete("/api/projects/{project_id}/video/draft/qa/{qa_id}", response_model=StoryboardDraft)
    async def delete_draft_qa(project_id: str, qa_id: str) -> StoryboardDraft:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        draft = ws.load_storyboard()
        if draft is None:
            raise HTTPException(status_code=404, detail="Video draft not found")
        draft.qa_comparisons = [q for q in draft.qa_comparisons if q.id != qa_id]
        ws.save_storyboard(draft)
        for variant in ("a", "b"):
            clip = ws.qa_audio_path(qa_id, variant)
            if clip is not None:
                clip.unlink(missing_ok=True)
        return draft

    @app.get("/api/projects/{project_id}/video/qa-audio/{qa_id}/{variant}")
    async def get_qa_audio(project_id: str, qa_id: str, variant: str) -> FileResponse:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        clip = ws.qa_audio_path(qa_id, variant)
        if clip is None:
            raise HTTPException(status_code=404, detail="Q&A comparison audio clip not found")
        return FileResponse(path=clip, media_type="audio/wav", filename=clip.name)

    @app.post("/api/projects/{project_id}/video/render", response_model=VideoRenderStatus)
    async def trigger_video_render(
        project_id: str,
        req: VideoRenderRequest | None = None,
    ) -> VideoRenderStatus:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        draft = ws.load_storyboard()
        if draft is None or ws.load_analysis() is None:
            raise HTTPException(status_code=400, detail="Analysis and video draft must exist before rendering")
        if req is not None:
            if req.resolution in ("3840x2160", "1920x1080"):
                draft.video_config.resolution = req.resolution  # type: ignore[assignment]
            if req.fps in (30, 60):
                draft.video_config.fps = req.fps  # type: ignore[assignment]
            ws.save_storyboard(draft)
        return await orchestrator.enqueue_video_render(project_id)

    @app.get("/api/projects/{project_id}/video/render/status", response_model=VideoRenderStatus)
    async def get_video_render_status(project_id: str) -> VideoRenderStatus:
        if db.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        saved = ws.load_render_status()
        if saved is not None:
            return VideoRenderStatus.model_validate(saved)
        draft = ws.load_storyboard()
        _, encoder = detect_best_h264_encoder()
        return VideoRenderStatus(
            status="idle",
            resolution=draft.video_config.resolution if draft else "3840x2160",
            fps=draft.video_config.fps if draft else 30,
            encoder=encoder,
            message="Draft ready — approve to render MP4",
        )

    @app.get("/api/projects/{project_id}/video/download")
    async def download_rendered_video(project_id: str) -> FileResponse:
        record = db.get_project(project_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Project not found")
        ws = orchestrator.workspace_for(project_id)
        mp4_path = ws.video_output_path()
        if not mp4_path.exists():
            raise HTTPException(status_code=404, detail="Rendered MP4 not found. Trigger video render first.")
        slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in record.title).strip("_-") or project_id
        return FileResponse(path=mp4_path, media_type="video/mp4", filename=f"{slug}_analysis_4k.mp4")

    return app


app = create_app()
