"""Phase 5 tests: Local A/B Q&A synth, readability-paced storyboard, MCP Q&A, and 4K render API."""

from __future__ import annotations

import asyncio
import math
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from music_vibe.api.app import create_app
from music_vibe.config import Settings
from music_vibe.core.storage import ProjectWorkspace
from music_vibe.mcp.server import MusicVibeMCPServer
from music_vibe.profiles import default_profile_registry
from music_vibe.storyboard import (
    MAX_CALLOUT_WORDS,
    MIN_CALLOUT_SEC,
    MIN_GAP_SEC,
    CalloutItem,
    StoryboardDraft,
    VideoRenderStatus,
    build_initial_storyboard,
    validate_storyboard,
)
from music_vibe.synth import (
    describe_harmonic_contrast,
    parse_chord_symbol,
    synthesize_chord_comparison_clip,
)
from music_vibe.video import VideoRenderRunner, build_remotion_props, parse_resolution


def _make_demo_wav(path: Path, duration_sec: float = 4.0, sr: int = 22050) -> bytes:
    """Create a short clean tonal WAV file for fast Phase 5 end-to-end API testing."""
    t = np.linspace(0.0, duration_sec, int(sr * duration_sec), endpoint=False)
    # G major -> D major simple harmonic audio
    half = len(t) // 2
    sig = np.zeros_like(t)
    for freq in (196.0, 246.94, 293.66, 392.0):
        sig[:half] += 0.18 * np.sin(2.0 * math.pi * freq * t[:half])
    for freq in (146.83, 185.0, 220.0, 293.66):
        sig[half:] += 0.18 * np.sin(2.0 * math.pi * freq * t[half:])
    sf.write(str(path), sig.astype(np.float32), sr)
    return path.read_bytes()


def test_chord_parser_and_local_ab_audio_synth(tmp_path: Path) -> None:
    root, pcs, voicing = parse_chord_symbol("B7(#11)")
    assert root == "B"
    assert "B" in pcs
    assert "D#" in pcs
    assert "A" in pcs
    assert len(voicing) >= 4

    _, alt_pcs, _ = parse_chord_symbol("F7")
    contrast = describe_harmonic_contrast("B7(#11)", pcs, "F7", alt_pcs)
    assert "B7(#11)" in contrast or "shared guide tones" in contrast

    out_wav = tmp_path / "sample_a.wav"
    wav_path, engine, resolved_pcs = synthesize_chord_comparison_clip(
        "B7(#11)",
        next_chord_symbol="Emaj7",
        bpm=120.0,
        swing_ratio=0.62,
        output_wav=out_wav,
    )
    assert wav_path.exists()
    assert engine in {"fluidsynth", "builtin_epiano"}
    assert resolved_pcs == pcs
    data, sr = sf.read(str(wav_path))
    assert sr == 44100
    assert data.ndim == 2 and data.shape[1] == 2
    assert float(np.max(np.abs(data))) > 0.05


def test_storyboard_readability_budget_and_validator(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    app = create_app(settings)
    wav_bytes = _make_demo_wav(tmp_path / "pop_demo.wav", duration_sec=6.0)

    with TestClient(app) as client:
        res = client.post(
            "/api/projects",
            files={"file": ("pop_demo.wav", wav_bytes, "audio/wav")},
            data={"title": "Pop Readability Check", "genre_profile": "modern_pop", "auto_analyze": "false"},
        )
        assert res.status_code == 201
        pid = res.json()["id"]

        # Run pipeline synchronously via orchestrator for deterministic assertions
        asyncio.run(app.state.orchestrator.run_analysis(pid))
        ws = ProjectWorkspace(settings.projects_dir / pid)
        ir = ws.load_analysis()
        assert ir is not None

        profile = default_profile_registry.get("modern_pop")
        draft = build_initial_storyboard(ir, profile)
        assert draft.video_config.resolution == "3840x2160"
        assert draft.video_config.theme == "midnight_studio"
        assert draft.video_config.qa_placement == "after_music"
        assert draft.video_config.qa_intro_duration_sec > 0
        assert draft.video_config.intro_duration_sec > 0
        assert draft.video_config.outro_duration_sec > 0
        assert draft.video_config.hook_tagline
        assert len(draft.video_config.takeaways) >= 1
        assert len(draft.scenes) >= 1
        assert draft.scenes[0].layout_mode == "piano_roll_spotlight"
        assert all(s.layout_mode in {"piano_roll_spotlight", "arrangement_daw"} for s in draft.scenes)

        # Verify readability constraints on every generated callout
        sorted_callouts = sorted(draft.callouts, key=lambda c: c.start_sec)
        for idx, c in enumerate(sorted_callouts):
            assert len(c.body.split()) <= MAX_CALLOUT_WORDS + 1
            assert (c.end_sec - c.start_sec) >= MIN_CALLOUT_SEC - 1.3
            if idx > 0:
                assert c.start_sec - sorted_callouts[idx - 1].end_sec >= MIN_GAP_SEC - 0.05

        report = validate_storyboard(draft, ir)
        assert report.scene_count == len(draft.scenes)
        expected_min = (
            report.base_duration_sec
            + draft.video_config.intro_duration_sec
            + draft.video_config.outro_duration_sec
        )
        assert report.effective_duration_sec >= expected_min - 0.05

        # Introduce overlapping & overly verbose callouts and confirm validator catches them
        bad_draft = StoryboardDraft.model_validate(draft.model_dump())
        bad_draft.callouts = [
            CalloutItem(
                id="bad_1",
                start_sec=0.5,
                end_sec=2.0,
                anchor_measure=1,
                category="harmony",
                title="Too Short & Verbose",
                body=" ".join(["word"] * 30),
            ),
            CalloutItem(
                id="bad_2",
                start_sec=1.2,
                end_sec=4.0,
                anchor_measure=2,
                category="harmony",
                title="Overlaps Previous",
                body="Overlapping explanation",
            ),
        ]
        bad_report = validate_storyboard(bad_draft, ir)
        assert not bad_report.valid
        assert len(bad_report.warnings) >= 3


class _StubVideoRenderer(VideoRenderRunner):
    """Fast deterministic test renderer writing a tiny synthetic MP4 payload."""

    def render(self, *, project_id, ir, draft, workspace, audio_filename=None, progress_cb=None):
        if progress_cb:
            progress_cb(0.5, "Stub rendering 4K frames")
        props = build_remotion_props(
            project_id=project_id,
            ir=ir,
            draft=draft,
            workspace=workspace,
            audio_filename=audio_filename,
        )
        assert "sheets" in props and len(props["sheets"]) >= 1
        assert props["analysis"]["metadata"]["title"] == ir.metadata.title
        out_mp4 = workspace.video_output_path()
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        # Minimal ftyp MP4 header bytes for download endpoint verification
        out_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")
        return VideoRenderStatus(
            status="completed",
            resolution=draft.video_config.resolution,
            fps=draft.video_config.fps,
            encoder="libx264",
            engine="stub_renderer",
            progress=1.0,
            message=f"Rendered {draft.video_config.resolution} MP4 via stub",
            output_filename=out_mp4.name,
            file_size_bytes=out_mp4.stat().st_size,
            duration_sec=props["effectiveDurationSec"],
        )


def test_phase5_api_qa_audio_and_4k_render_flow(tmp_path: Path) -> None:
    assert parse_resolution("3840x2160") == (3840, 2160)
    assert parse_resolution("1920x1080") == (1920, 1080)

    settings = Settings(data_dir=tmp_path / "data")
    app = create_app(settings)
    app.state.orchestrator.video_renderer = _StubVideoRenderer()
    wav_bytes = _make_demo_wav(tmp_path / "jazz_clip.wav", duration_sec=4.0)

    with TestClient(app) as client:
        res = client.post(
            "/api/projects",
            files={"file": ("jazz_clip.wav", wav_bytes, "audio/wav")},
            data={"title": "Jazz Video Studio Test", "genre_profile": "jazz", "auto_analyze": "false"},
        )
        assert res.status_code == 201
        pid = res.json()["id"]

        asyncio.run(app.state.orchestrator.run_analysis(pid))

        # 1) Storyboard validation & auto-rebuild
        val_res = client.get(f"/api/projects/{pid}/video/draft/validation")
        assert val_res.status_code == 200
        assert val_res.json()["scene_count"] >= 1

        auto_res = client.post(f"/api/projects/{pid}/video/draft/auto", json={"reset_qa": False})
        assert auto_res.status_code == 200
        assert auto_res.json()["video_config"]["resolution"] == "3840x2160"

        # 2) Draft Q&A generates real synthesized A & B audio clips
        qa_res = client.post(
            f"/api/projects/{pid}/video/draft/qa",
            json={
                "anchor_measure": 1,
                "question": "Why does B7(#11) create stronger tension than F7 here?",
                "alternative_chord": "F7",
            },
        )
        assert qa_res.status_code == 200
        qa = qa_res.json()
        qa_id = qa["id"]
        assert qa["original"]["audio_clip_path"] == f"qa_audio/{qa_id}_a.wav"
        assert qa["alternative"]["audio_clip_path"] == f"qa_audio/{qa_id}_b.wav"
        assert len(qa["original"]["pitch_classes"]) >= 3
        assert len(qa["alternative"]["pitch_classes"]) >= 3

        # Stream both A & B WAV clips
        clip_a = client.get(f"/api/projects/{pid}/video/qa-audio/{qa_id}/a")
        clip_b = client.get(f"/api/projects/{pid}/video/qa-audio/{qa_id}/b")
        assert clip_a.status_code == 200 and clip_a.headers["content-type"] == "audio/wav"
        assert clip_b.status_code == 200 and clip_b.headers["content-type"] == "audio/wav"
        assert len(clip_a.content) > 1000 and len(clip_b.content) > 1000

        # Effective duration increased by QA insert duration
        val_after_qa = client.get(f"/api/projects/{pid}/video/draft/validation").json()
        assert val_after_qa["qa_insert_count"] == 1
        assert val_after_qa["effective_duration_sec"] > val_after_qa["base_duration_sec"]

        # 3) Trigger 4K render via orchestrator and download MP4
        render_res = client.post(
            f"/api/projects/{pid}/video/render",
            json={"resolution": "3840x2160", "fps": 30},
        )
        assert render_res.status_code == 200
        assert render_res.json()["status"] in {"queued", "rendering", "completed"}

        # Run render synchronously to verify final status & download without sleep flakiness
        final_status = asyncio.run(app.state.orchestrator.run_video_render(pid, job_id="test_render"))
        assert final_status.status == "completed"
        assert final_status.resolution == "3840x2160"

        status_res = client.get(f"/api/projects/{pid}/video/render/status")
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "completed"

        dl_res = client.get(f"/api/projects/{pid}/video/download")
        assert dl_res.status_code == 200
        assert dl_res.headers["content-type"] == "video/mp4"
        assert b"ftypmp42" in dl_res.content

        # 4) Delete Q&A insert cleans up audio clips
        del_res = client.delete(f"/api/projects/{pid}/video/draft/qa/{qa_id}")
        assert del_res.status_code == 200
        assert len(del_res.json()["qa_comparisons"]) == 0
        assert client.get(f"/api/projects/{pid}/video/qa-audio/{qa_id}/a").status_code == 404

        # 5) MCP add_qa_comparison tool creates synthesized A/B comparison too
        mcp = MusicVibeMCPServer(settings=settings)
        mcp_out = mcp.call_tool(
            "add_qa_comparison",
            {
                "project_id": pid,
                "anchor_measure": 1,
                "question": "What if we used a borrowed iv chord?",
                "explanation": "Minor iv adds bittersweet chromatic voice-leading.",
                "alternative_chord": "Cm",
            },
        )
        assert mcp_out["saved"] is True
        mcp_qa_id = mcp_out["qa_comparison"]["id"]
        assert client.get(f"/api/projects/{pid}/video/qa-audio/{mcp_qa_id}/b").status_code == 200
