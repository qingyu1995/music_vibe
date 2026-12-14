"""End-to-end tests for FastAPI endpoints, SQLite persistence, overrides, Q&A, and .mvibe.zip bundles."""

from __future__ import annotations

import io
import wave
from pathlib import Path

from fastapi.testclient import TestClient

from music_vibe.api.app import create_app
from music_vibe.config import Settings


def _make_wav_bytes(duration_sec: float = 1.0, sample_rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * int(duration_sec * sample_rate))
    return buf.getvalue()


def test_full_phase1_project_lifecycle_and_bundle_roundtrip(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", ai_mode="antigravity")
    app = create_app(settings)

    with TestClient(app) as client:
        # 1. Health & profiles
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["deployment_mode"] == "laptop_lightweight"
        assert "modern_pop" in health.json()["registered_profiles"]
        assert "jazz" in health.json()["registered_profiles"]

        profiles = client.get("/api/profiles").json()
        assert len(profiles) >= 2

        # 2. Upload audio (without auto-running async worker, then run deterministically)
        wav = _make_wav_bytes()
        resp = client.post(
            "/api/projects",
            files={"file": ("summer_hook.wav", wav, "audio/wav")},
            data={"title": "Summer Hook", "genre_profile": "modern_pop", "auto_analyze": "false"},
        )
        assert resp.status_code == 201
        project = resp.json()
        pid = project["id"]
        assert project["title"] == "Summer Hook"
        assert project["genre_profile"] == "modern_pop"

        # 3. Trigger analysis synchronously via orchestrator inside TestClient loop
        import asyncio

        asyncio.run(app.state.orchestrator.run_analysis(pid))

        # 4. Verify Canonical IR, vocal performance, recognized progressions, essay, and 4K draft
        analysis = client.get(f"/api/projects/{pid}/analysis").json()
        assert analysis["metadata"]["has_vocals"] is True
        assert analysis["vocal_analysis"]["present"] is True
        assert len(analysis["progressions"]) >= 1

        essay = client.get(f"/api/projects/{pid}/essay").json()
        assert "Vocal Performance Analysis" in essay["markdown"]

        draft = client.get(f"/api/projects/{pid}/video/draft").json()
        assert draft["video_config"]["resolution"] == "3840x2160"
        assert len(draft["scenes"]) >= 2

        # 5. Ask a Draft Q&A "What-If" question
        qa_resp = client.post(
            f"/api/projects/{pid}/video/draft/qa",
            json={
                "anchor_measure": 4,
                "question": "Why use Cadd9 instead of C major here?",
                "alternative_chord": "C",
            },
        )
        assert qa_resp.status_code == 200
        qa = qa_resp.json()
        assert qa["anchor_measure"] == 4
        assert "Alternative (B): C" == qa["alternative"]["label"]

        updated_draft = client.get(f"/api/projects/{pid}/video/draft").json()
        assert len(updated_draft["qa_comparisons"]) == 1

        # 6. Apply non-destructive overrides (skips MIR)
        override_resp = client.patch(
            f"/api/projects/{pid}/overrides",
            json={"global_key": {"tonic": "A", "mode": "major"}, "bpm_global": 122.0},
        )
        assert override_resp.status_code == 200
        assert override_resp.json()["metadata"]["global_key"]["tonic"] == "A"

        # 7. Export portable .mvibe.zip bundle and re-import as a new project
        bundle_resp = client.get(f"/api/projects/{pid}/bundle?include_audio=true")
        assert bundle_resp.status_code == 200
        assert bundle_resp.headers["content-type"] == "application/zip"

        import_resp = client.post(
            "/api/projects/import",
            files={"file": ("summer_hook.mvibe.zip", bundle_resp.content, "application/zip")},
        )
        assert import_resp.status_code == 201
        imported = import_resp.json()
        assert imported["id"] != pid
        assert imported["status"] == "draft_ready"
        assert {"mir", "theory", "essay", "storyboard"}.issubset(set(imported["completed_stages"]))

        imported_draft = client.get(f"/api/projects/{imported['id']}/video/draft").json()
        assert len(imported_draft["qa_comparisons"]) == 1
