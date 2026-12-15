"""Regression tests for Issues #9 (Unicode download headers), #10 (CLI startup logs), and #11 (Chinese support)."""

from __future__ import annotations

import asyncio
import io
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner
from fastapi.testclient import TestClient

from music_vibe.api.app import _build_content_disposition, create_app
from music_vibe.cli import main as cli_main
from music_vibe.config import Settings
from music_vibe.mcp.server import MusicVibeMCPServer
from music_vibe.storyboard.generator import (
    _trim_callout_body,
    count_reading_units,
    validate_storyboard,
)


def _make_wav_bytes(duration_sec: float = 4.0, sample_rate: int = 22050) -> bytes:
    import numpy as np
    import soundfile as sf

    t = np.linspace(0.0, duration_sec, int(duration_sec * sample_rate), endpoint=False)
    pad = (
        0.22 * np.sin(2 * np.pi * 196.0 * t)
        + 0.18 * np.sin(2 * np.pi * 246.94 * t)
        + 0.18 * np.sin(2 * np.pi * 293.66 * t)
    )
    f0 = 493.88 * (2.0 ** ((0.35 * np.sin(2 * np.pi * 5.4 * t)) / 12.0))
    voc = 0.42 * np.sin(2 * np.pi * np.cumsum(f0) / sample_rate)
    sig = np.clip(pad + voc, -0.95, 0.95).astype(np.float32)

    buf = io.BytesIO()
    sf.write(buf, sig, sample_rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def test_content_disposition_helper_handles_ascii_and_unicode() -> None:
    # Pure ASCII preserves clean filename header
    cd_ascii = _build_content_disposition("Summer Hook", ".mvibe.zip", "proj_1")
    assert cd_ascii == 'attachment; filename="Summer_Hook.mvibe.zip"'
    cd_ascii.encode("latin-1")

    # Pure Chinese title produces latin-1 safe header with RFC 5987 UTF-8 filename*
    cd_zh = _build_content_disposition("周杰伦 - 晴天", ".mvibe.zip", "proj_abc")
    cd_zh.encode("latin-1")  # Must never raise UnicodeEncodeError
    assert 'filename="proj_abc.mvibe.zip"' in cd_zh
    assert "filename*=UTF-8''" in cd_zh
    assert "%E6%99%B4%E5%A4%A9" in cd_zh


def test_issue9_and_issue11_unicode_downloads_and_chinese_pipeline(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", ai_mode="antigravity", language="zh")
    app = create_app(settings)

    with TestClient(app) as client:
        # Health advertises Chinese language support
        health = client.get("/api/health").json()
        assert health["default_language"] == "zh"
        assert "zh" in health["supported_languages"]

        # Upload track with Chinese title and Chinese filename
        wav = _make_wav_bytes()
        resp = client.post(
            "/api/projects",
            files={"file": ("晴天_测试.wav", wav, "audio/wav")},
            data={
                "title": "周杰伦 - 晴天",
                "genre_profile": "modern_pop",
                "language": "zh",
                "auto_analyze": "false",
            },
        )
        assert resp.status_code == 201
        project = resp.json()
        pid = project["id"]
        assert project["title"] == "周杰伦 - 晴天"
        assert project["language"] == "zh"

        asyncio.run(app.state.orchestrator.run_analysis(pid))

        # Issue #9: ALL export endpoints must succeed (HTTP 200) without UnicodeEncodeError
        bundle_resp = client.get(f"/api/projects/{pid}/bundle?include_audio=true")
        assert bundle_resp.status_code == 200
        assert bundle_resp.headers["content-type"] == "application/zip"
        assert "filename*=UTF-8''" in bundle_resp.headers["content-disposition"]

        for export_type in ("svg", "musicxml", "midi", "print_html"):
            sm_resp = client.get(
                f"/api/projects/{pid}/sheet-music/export?export_type={export_type}&format=jianpu&language=zh"
            )
            assert sm_resp.status_code == 200
            if export_type == "print_html":
                assert 'lang="zh-CN"' in sm_resp.text
                assert "打印 / 保存 PDF" in sm_resp.text

        md_resp = client.get(f"/api/projects/{pid}/essay/export?export_type=markdown")
        assert md_resp.status_code == 200
        assert "filename*=UTF-8''" in md_resp.headers["content-disposition"]
        assert "乐理与演唱深度分析" in md_resp.text

        html_resp = client.get(f"/api/projects/{pid}/essay/export?export_type=print_html&language=zh")
        assert html_resp.status_code == 200
        assert 'lang="zh-CN"' in html_resp.text
        assert "打印 / 保存 PDF" in html_resp.text

        # Audio streaming with Chinese filename must succeed
        audio_resp = client.get(f"/api/projects/{pid}/audio")
        assert audio_resp.status_code == 200

        # Issue #11: Chinese essay generation & verified citations
        essay = client.get(f"/api/projects/{pid}/essay").json()
        assert essay["language"] == "zh"
        assert "音乐概览" in essay["markdown"]
        assert "人声演唱表现分析" in essay["markdown"]
        assert essay["validation"]["invalid_count"] == 0
        # Ensure all section slugs are unique even with Chinese headings
        slugs = [s["id"] for s in essay["sections"]]
        assert len(slugs) == len(set(slugs))

        # Regenerate essay in English then back to Chinese
        regen_en = client.post(
            f"/api/projects/{pid}/essay/regenerate",
            json={"depth": "accessible", "language": "en"},
        )
        assert regen_en.status_code == 200
        assert regen_en.json()["language"] == "en"
        assert "At-a-Glance Musical Profile" in regen_en.json()["markdown"]

        # Issue #11: Chinese storyboard & Draft Q&A
        draft = client.get(f"/api/projects/{pid}/video/draft").json()
        assert draft["video_config"]["language"] == "zh"

        qa_resp = client.post(
            f"/api/projects/{pid}/video/draft/qa",
            json={
                "anchor_measure": 1,
                "question": "为什么这里用这个和弦而不用 Em？",
                "alternative_chord": "Em",
                "language": "zh",
            },
        )
        assert qa_resp.status_code == 200
        qa = qa_resp.json()
        assert qa["original"]["label"].startswith("原版 (A):")
        assert qa["alternative"]["label"] == "对比方案 (B): Em"
        assert "第 1 小节" in qa["explanation"]

        # Bundle roundtrip preserves Chinese title, audio filename, and language
        import_resp = client.post(
            "/api/projects/import",
            files={"file": ("晴天.mvibe.zip", bundle_resp.content, "application/zip")},
        )
        assert import_resp.status_code == 201
        imported = import_resp.json()
        assert imported["title"] == "周杰伦 - 晴天"
        assert imported["language"] == "zh"

        # MCP server supports Chinese essay rubric
        mcp = MusicVibeMCPServer(settings=settings)
        rubric_out = mcp.call_tool("get_essay_rubric", {"project_id": pid, "language": "zh"})
        assert rubric_out["rubric"]["language"] == "zh"
        assert "1. 音乐概览" in rubric_out["rubric"]["required_sections"]


def test_issue11_cjk_storyboard_readability_budget() -> None:
    short_zh = "小下属和弦为大调主和弦增添柔和忧伤的色彩。"
    assert count_reading_units(short_zh) <= 22

    long_zh = "这是一段非常非常长的中文乐理批注用于测试当字数超过四十四字上限时是否能够被准确截断并且触发可读性检查告警以保证视频观看体验流畅舒适。"
    assert count_reading_units(long_zh) > 22
    trimmed = _trim_callout_body(long_zh)
    assert trimmed.endswith("…")
    assert count_reading_units(trimmed) <= 22

    from music_vibe.storyboard.schema import CalloutItem, StoryboardDraft
    from music_vibe.theory.ir import MusicalIR, TrackMetadata

    ir = MusicalIR(metadata=TrackMetadata(title="测试曲目", duration_sec=20.0))
    dense_draft = StoryboardDraft(
        callouts=[
            CalloutItem(
                id="c1",
                start_sec=1.0,
                end_sec=6.0,
                anchor_measure=1,
                category="harmony",
                title="借用和弦",
                body=long_zh,
                highlight_measures=[1],
            )
        ]
    )
    report = validate_storyboard(dense_draft, ir)
    assert report.valid is False
    assert any("CJK chars" in w for w in report.warnings)


def test_issue10_cli_start_prints_step_by_step_initialization_logs(tmp_path: Path) -> None:
    runner = CliRunner()
    with (
        patch("uvicorn.run") as mock_uvicorn_run,
        patch.dict("os.environ", {"MUSIC_VIBE_DATA_DIR": str(tmp_path / "cli_data")}),
    ):
        result = runner.invoke(cli_main, ["start", "--backend-only", "--port", "8765"])

    assert result.exit_code == 0, result.output
    assert "[1/4] Loading configuration..." in result.output
    assert "[2/4] Web UI skipped (--backend-only)." in result.output
    assert "[3/4] Initializing backend server" in result.output
    assert "[4/4] Launching Uvicorn ASGI server at http://127.0.0.1:8765" in result.output
    mock_uvicorn_run.assert_called_once()
