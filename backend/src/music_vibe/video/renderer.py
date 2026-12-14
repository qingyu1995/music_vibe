"""Laptop-safe 4K UHD Remotion & hardware-accelerated FFmpeg video render runner."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from music_vibe.core.storage import ProjectWorkspace
from music_vibe.notation import render_sheet_music
from music_vibe.storyboard.generator import compute_effective_duration
from music_vibe.storyboard.schema import StoryboardDraft, VideoRenderStatus
from music_vibe.theory.ir import MusicalIR, NotationFormat

ProgressCallback = Callable[[float, str], None]

_HW_ENCODERS: tuple[str, ...] = (
    "h264_videotoolbox",
    "h264_nvenc",
    "h264_vaapi",
    "libx264",
)

_REMOTION_PCT_RE = re.compile(r"(\d{1,3})%")


def detect_best_h264_encoder() -> tuple[str | None, str]:
    """Return `(ffmpeg_path, best_h264_encoder)` preferring laptop hardware acceleration."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None, "libx264"
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        encoders_out = res.stdout or ""
        for enc in _HW_ENCODERS:
            if enc in encoders_out:
                return ffmpeg_bin, enc
    except (OSError, subprocess.SubprocessError):
        pass
    return ffmpeg_bin, "libx264"


def parse_resolution(resolution: Literal["3840x2160", "1920x1080"]) -> tuple[int, int]:
    if resolution == "1920x1080":
        return 1920, 1080
    return 3840, 2160


def find_frontend_dir() -> Path | None:
    """Locate the sibling frontend/ workspace containing the Remotion entry point."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "frontend"
        if (candidate / "package.json").exists():
            return candidate
    return None


def build_remotion_props(
    *,
    project_id: str,
    ir: MusicalIR,
    draft: StoryboardDraft,
    workspace: ProjectWorkspace,
    api_base_url: str = "http://127.0.0.1:8000",
    audio_filename: str | None = None,
) -> dict[str, Any]:
    """Assemble self-contained JSON props for the 4K MusicVibe Remotion composition."""
    needed_formats: set[NotationFormat] = {draft.video_config.default_notation_mode}
    for scene in draft.scenes:
        needed_formats.add(scene.notation_mode)

    sheets: dict[str, dict[str, Any]] = {}
    for fmt in sorted(needed_formats):
        rendered = render_sheet_music(ir, fmt)
        sheets[fmt] = rendered.model_dump()

    base = api_base_url.rstrip("/")
    audio_url = f"{base}/api/projects/{project_id}/audio" if audio_filename else None

    qa_audio_urls: dict[str, dict[str, str]] = {}
    for qa in draft.qa_comparisons:
        entry: dict[str, str] = {}
        if workspace.qa_audio_path(qa.id, "a") is not None:
            entry["a"] = f"{base}/api/projects/{project_id}/video/qa-audio/{qa.id}/a"
        if workspace.qa_audio_path(qa.id, "b") is not None:
            entry["b"] = f"{base}/api/projects/{project_id}/video/qa-audio/{qa.id}/b"
        if entry:
            qa_audio_urls[qa.id] = entry

    return {
        "projectId": project_id,
        "analysis": ir.model_dump(),
        "draft": draft.model_dump(),
        "sheets": sheets,
        "audioUrl": audio_url,
        "qaAudioUrls": qa_audio_urls,
        "effectiveDurationSec": compute_effective_duration(draft, ir.metadata.duration_sec),
    }


class VideoRenderRunner:
    """Renders the 4K/1080p play-through MP4 sequentially via Remotion CLI or FFmpeg fallback."""

    def __init__(self, *, frontend_dir: Path | None = None, api_base_url: str = "http://127.0.0.1:8000") -> None:
        self.frontend_dir = frontend_dir or find_frontend_dir()
        self.api_base_url = api_base_url

    def render(
        self,
        *,
        project_id: str,
        ir: MusicalIR,
        draft: StoryboardDraft,
        workspace: ProjectWorkspace,
        audio_filename: str | None = None,
        progress_cb: ProgressCallback | None = None,
    ) -> VideoRenderStatus:
        workspace.video_dir.mkdir(parents=True, exist_ok=True)
        resolution = draft.video_config.resolution
        fps = draft.video_config.fps
        width, height = parse_resolution(resolution)
        duration_sec = compute_effective_duration(draft, ir.metadata.duration_sec)
        ffmpeg_bin, encoder = detect_best_h264_encoder()
        output_mp4 = workspace.video_output_path()

        if progress_cb:
            progress_cb(0.08, f"Preparing {resolution} @ {fps}fps composition props")

        props = build_remotion_props(
            project_id=project_id,
            ir=ir,
            draft=draft,
            workspace=workspace,
            api_base_url=self.api_base_url,
            audio_filename=audio_filename,
        )
        props_path = workspace.video_dir / "render_props.json"
        props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")

        # 1) Primary path: Remotion CLI vector 4K render (when frontend + remotion CLI exist)
        remotion_entry = (self.frontend_dir / "src" / "remotion" / "index.ts") if self.frontend_dir else None
        remotion_bin = (
            self.frontend_dir / "node_modules" / ".bin" / "remotion"
            if self.frontend_dir
            else None
        )
        if (
            self.frontend_dir
            and remotion_entry
            and remotion_entry.exists()
            and remotion_bin
            and remotion_bin.exists()
        ):
            if progress_cb:
                progress_cb(0.15, f"Launching Remotion 4K renderer ({resolution}, concurrency=2)")
            ok, err_msg = self._run_remotion_cli(
                remotion_bin=remotion_bin,
                frontend_dir=self.frontend_dir,
                props_path=props_path,
                output_mp4=output_mp4,
                width=width,
                height=height,
                fps=fps,
                progress_cb=progress_cb,
            )
            if ok and output_mp4.exists():
                return VideoRenderStatus(
                    status="completed",
                    resolution=resolution,
                    fps=fps,
                    encoder=encoder,
                    engine="remotion_cli",
                    progress=1.0,
                    message=f"Rendered {resolution} MP4 via Remotion ({encoder})",
                    output_filename=output_mp4.name,
                    file_size_bytes=output_mp4.stat().st_size,
                    duration_sec=duration_sec,
                )
            # Fall through to FFmpeg studio fallback if headless browser isn't available
            remotion_note = err_msg
        else:
            remotion_note = "Remotion CLI not installed in frontend/node_modules"

        # 2) Secondary path: Hardware-accelerated FFmpeg audio + warm studio canvas MP4
        audio_path = workspace.get_audio_path(audio_filename)
        if ffmpeg_bin and audio_path and audio_path.exists():
            if progress_cb:
                progress_cb(0.45, f"Encoding {resolution} studio MP4 via FFmpeg ({encoder})")
            ok, ff_err = self._run_ffmpeg_fallback(
                ffmpeg_bin=ffmpeg_bin,
                encoder=encoder,
                audio_path=audio_path,
                output_mp4=output_mp4,
                width=width,
                height=height,
                fps=fps,
                duration_sec=duration_sec,
            )
            if ok and output_mp4.exists():
                return VideoRenderStatus(
                    status="completed",
                    resolution=resolution,
                    fps=fps,
                    encoder=encoder,
                    engine="ffmpeg_studio_fallback",
                    progress=1.0,
                    message=f"Rendered {resolution} MP4 via FFmpeg ({encoder})",
                    output_filename=output_mp4.name,
                    file_size_bytes=output_mp4.stat().st_size,
                    duration_sec=duration_sec,
                )
            raise RuntimeError(f"Video render failed. Remotion: {remotion_note}; FFmpeg: {ff_err}")

        raise RuntimeError(
            f"Cannot render MP4 on this machine yet ({remotion_note}; ffmpeg not found on PATH). "
            f"Render props saved to {props_path.name} — install FFmpeg or run `pnpm --dir frontend exec remotion render` locally."
        )

    def _run_remotion_cli(
        self,
        *,
        remotion_bin: Path,
        frontend_dir: Path,
        props_path: Path,
        output_mp4: Path,
        width: int,
        height: int,
        fps: int,
        progress_cb: ProgressCallback | None,
    ) -> tuple[bool, str]:
        cmd = [
            str(remotion_bin),
            "render",
            "src/remotion/index.ts",
            "MusicVibe4K",
            str(output_mp4),
            f"--props={props_path}",
            f"--width={width}",
            f"--height={height}",
            f"--fps={fps}",
            "--codec=h264",
            "--concurrency=2",
            "--log=info",
        ]
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(frontend_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            tail_lines: list[str] = []
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if line:
                    tail_lines.append(line)
                    if len(tail_lines) > 12:
                        tail_lines.pop(0)
                    match = _REMOTION_PCT_RE.search(line)
                    if match and progress_cb:
                        pct = min(98, max(0, int(match.group(1))))
                        progress_cb(0.18 + (pct / 100.0) * 0.80, f"Remotion rendering frames ({pct}%)")
            ret = proc.wait(timeout=1800)
            if ret == 0 and output_mp4.exists() and output_mp4.stat().st_size > 0:
                return True, ""
            return False, " | ".join(tail_lines[-3:]) or f"exit code {ret}"
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)

    def _run_ffmpeg_fallback(
        self,
        *,
        ffmpeg_bin: str,
        encoder: str,
        audio_path: Path,
        output_mp4: Path,
        width: int,
        height: int,
        fps: int,
        duration_sec: float,
    ) -> tuple[bool, str]:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=#FAF7F2:s={width}x{height}:r={fps}:d={duration_sec:.2f}",
            "-i",
            str(audio_path),
            "-c:v",
            encoder,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(output_mp4),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
            if res.returncode == 0 and output_mp4.exists():
                return True, ""
            return False, (res.stderr or "").strip()[-240:]
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)
