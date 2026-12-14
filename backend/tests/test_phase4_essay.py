"""Phase 4 tests: Pop/Jazz/Vocal rubrics, citation validator, SVG score excerpts, Markdown/PDF export, API & MCP."""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from music_vibe.api.app import create_app
from music_vibe.config import Settings
from music_vibe.essay import (
    build_essay_prompt,
    build_essay_rubric,
    export_essay_markdown,
    export_essay_print_html,
    render_grounded_template_essay,
    validate_and_hydrate_essay,
)
from music_vibe.mcp.server import MusicVibeMCPServer
from music_vibe.profiles import create_default_profile_registry
from music_vibe.theory.ir import (
    ChordEvent,
    KeyInfo,
    MeasureInfo,
    MusicalIR,
    ProgressionInfo,
    SectionInfo,
    TheoryFinding,
    Timeline,
    TrackMetadata,
    VocalAnalysis,
    VocalEvent,
    VocalRange,
    VocalSummary,
)


def _sample_pop_vocal_ir() -> MusicalIR:
    measures = [MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0, key="G major") for i in range(4)]
    harmony = [
        ChordEvent(id="ch_01", measure=1, start_sec=0.0, end_sec=2.0, symbol="G", root="G", quality="maj", roman_numeral="I", progression_id="p1", recommended_scale="G Ionian"),
        ChordEvent(id="ch_02", measure=2, start_sec=2.0, end_sec=4.0, symbol="D", root="D", quality="maj", roman_numeral="V", progression_id="p1", recommended_scale="D Mixolydian"),
        ChordEvent(id="ch_03", measure=3, start_sec=4.0, end_sec=6.0, symbol="Em7", root="E", quality="min7", roman_numeral="vi7", progression_id="p1", recommended_scale="E Aeolian"),
        ChordEvent(id="ch_04", measure=4, start_sec=6.0, end_sec=8.0, symbol="Cm", root="C", quality="min", roman_numeral="iv", progression_id="p1", recommended_scale="C Dorian"),
    ]
    return MusicalIR(
        metadata=TrackMetadata(
            title="Bittersweet Hook",
            duration_sec=8.0,
            genre_profile="modern_pop",
            has_vocals=True,
            has_guitar=True,
            bpm_global=120.0,
            global_key=KeyInfo(tonic="G", mode="major"),
        ),
        timeline=Timeline(measures=measures),
        sections=[SectionInfo(id="s1", label="Chorus 1", start_measure=1, end_measure=4, start_sec=0.0, end_sec=8.0, recommended_visual_focus="vocal_performance")],
        progressions=[ProgressionInfo(id="p1", label="Pop Borrowed Minor-Plagal Turn", measure_range=(1, 4), roman_sequence=["I", "V", "vi7", "iv"], chord_ids=["ch_01", "ch_02", "ch_03", "ch_04"])],
        harmony=harmony,
        vocal_analysis=VocalAnalysis(
            present=True,
            range=VocalRange(low="G3", high="E5", tessitura="D4–B4"),
            overall_summary=VocalSummary(pitch_accuracy_score=0.95, vibrato_avg_rate_hz=5.5, dynamic_range_db=14.0),
            events=[VocalEvent(id="v1", measure_range=(3, 4), time_range=(4.0, 8.0), technique="sustained_vibrato", critique="Controlled 5.5 Hz vibrato over the borrowed Cm cadence.")],
        ),
        theory_findings=[
            TheoryFinding(
                id="f1",
                category="harmony",
                type="modal_interchange",
                importance=0.92,
                measure_range=(4, 4),
                time_range=(6.0, 8.0),
                summary="Borrowed minor subdominant Cm (iv) adds bittersweet pull.",
            )
        ],
    )


def test_rubrics_citation_validator_and_svg_excerpts() -> None:
    ir = _sample_pop_vocal_ir()
    profiles = create_default_profile_registry()
    pop = profiles.get("modern_pop")

    # 1. Pop + Vocal rubric includes Vocal Performance section; instrumental omits it
    rubric_vocal = build_essay_rubric(ir, pop, depth="advanced", custom_focus="modal borrowing")
    assert any("Vocal Performance" in s for s in rubric_vocal["required_sections"])
    prompt = build_essay_prompt(ir, pop, depth="advanced", custom_focus="modal borrowing")
    assert "[[m.1]]" in prompt
    assert "modal borrowing" in prompt

    ir_inst = ir.model_copy(deep=True)
    ir_inst.vocal_analysis.present = False
    rubric_inst = build_essay_rubric(ir_inst, profiles.get("jazz"), depth="intermediate")
    assert not any("Vocal Performance" in s for s in rubric_inst["required_sections"])

    # 2. Grounded essay rendering + citation hydration + SVG excerpts
    md = render_grounded_template_essay(ir, pop, depth="advanced")
    hydrated = validate_and_hydrate_essay(md, ir, project_id="proj_1", depth="advanced", excerpt_format="jianpu")
    assert hydrated.validation.total_citations >= 3
    assert hydrated.validation.invalid_count == 0
    assert hydrated.validation.grounded_ratio == 1.0
    assert len(hydrated.excerpts) >= 1
    assert "<svg" in hydrated.excerpts[0].svg

    # 3. Hallucination detection catches out-of-range measure [[m.99]]
    hallucinated_md = "## 1. Test\nValid bar [[m.4]] and invented bar [[m.99]].\n"
    checked = validate_and_hydrate_essay(hallucinated_md, ir, project_id="proj_1", excerpt_format="western")
    assert checked.validation.valid_count == 1
    assert checked.validation.invalid_count == 1
    assert len(checked.validation.warnings) == 1
    assert "99" in checked.validation.warnings[0]

    # 4. Exporters (standalone Markdown with resolved timestamps + Print HTML with SVG excerpts)
    md_bytes = export_essay_markdown(hydrated)
    assert b"verified_citations:" in md_bytes
    assert b"[m.4" in md_bytes

    html = export_essay_print_html(ir, hydrated)
    assert "window.print()" in html
    assert "<svg" in html
    assert "Vocal Range" in html


def test_essay_api_and_mcp_rubric_validation(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", ai_mode="antigravity")
    app = create_app(settings)

    sr = 22050
    t = np.linspace(0.0, 4.0, sr * 4, endpoint=False)
    sig = (0.3 * np.sin(2 * np.pi * 196.0 * t) + 0.3 * np.sin(2 * np.pi * 246.94 * t)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, sig, sr, format="WAV", subtype="PCM_16")

    with TestClient(app) as client:
        resp = client.post(
            "/api/projects",
            files={"file": ("essay_demo.wav", buf.getvalue(), "audio/wav")},
            data={"title": "Essay Demo", "genre_profile": "modern_pop", "auto_analyze": "false"},
        )
        assert resp.status_code == 201
        pid = resp.json()["id"]
        asyncio.run(app.state.orchestrator.run_analysis(pid))

        # GET /essay returns HydratedEssay with citations & excerpts
        get_resp = client.get(f"/api/projects/{pid}/essay?excerpt_format=guitar_tab")
        assert get_resp.status_code == 200
        hydrated = get_resp.json()
        assert len(hydrated["sections"]) >= 4
        assert hydrated["validation"]["invalid_count"] == 0
        assert len(hydrated["excerpts"]) >= 1
        assert hydrated["excerpts"][0]["notation_format"] == "guitar_tab"

        # POST /essay/regenerate adapts depth & custom focus
        regen = client.post(
            f"/api/projects/{pid}/essay/regenerate",
            json={"depth": "advanced", "custom_focus": "vocal dynamics", "excerpt_format": "western"},
        )
        assert regen.status_code == 200
        regen_data = regen.json()
        assert regen_data["depth"] == "advanced"
        assert "vocal dynamics" in regen_data["markdown"]

        # GET /essay/export (Markdown & Print HTML)
        md_dl = client.get(f"/api/projects/{pid}/essay/export?export_type=markdown")
        assert md_dl.status_code == 200
        assert "text/markdown" in md_dl.headers["content-type"]

        pdf_html = client.get(f"/api/projects/{pid}/essay/export?export_type=print_html&excerpt_format=jianpu")
        assert pdf_html.status_code == 200
        assert "window.print()" in pdf_html.text

        # MCP get_essay_rubric + save_essay citation validation
        mcp = MusicVibeMCPServer(settings)
        rubric_resp = mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "get_essay_rubric", "arguments": {"project_id": pid, "depth": "advanced"}},
            }
        )
        assert rubric_resp is not None and rubric_resp["result"]["isError"] is False
        rubric_payload = json.loads(rubric_resp["result"]["content"][0]["text"])
        assert "rubric" in rubric_payload and "fact_pack" in rubric_payload

        save_resp = mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "save_essay",
                    "arguments": {"project_id": pid, "markdown": "## 1. Notes\nBar [[m.1]] good, bar [[m.999]] bad."},
                },
            }
        )
        assert save_resp is not None and save_resp["result"]["isError"] is False
        save_payload = json.loads(save_resp["result"]["content"][0]["text"])
        assert save_payload["validation"]["valid_count"] == 1
        assert save_payload["validation"]["invalid_count"] == 1
