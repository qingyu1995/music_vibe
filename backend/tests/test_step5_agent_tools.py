"""Tests for Step 5: broader overrides, composition/arrangement rubric, rich A/B what-ifs, and MCP tools."""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from music_vibe.api.app import create_app
from music_vibe.config import Settings
from music_vibe.essay import (
    build_essay_rubric,
    build_verified_fact_pack,
    render_grounded_template_essay,
    validate_and_hydrate_essay,
)
from music_vibe.llm.base import GroundedTemplateProvider
from music_vibe.mcp.server import MusicVibeMCPServer
from music_vibe.profiles import default_profile_registry
from music_vibe.storyboard.schema import QAComparisonOption, QAComparisonSegment
from music_vibe.synth import (
    build_styled_voicing,
    build_walking_bass_line,
    synthesize_qa_comparison_audio,
)
from music_vibe.theory import (
    ChordAddOverride,
    ChordOverride,
    KeyRegionOverride,
    OverridesPatch,
    SectionAddOverride,
    SectionOverride,
    apply_overrides,
    default_analyzer_registry,
    merge_overrides,
)
from music_vibe.theory.ir import (
    ArrangementAnalysis,
    BeatEvent,
    ChordEvent,
    InstrumentLayerSummary,
    KeyInfo,
    MeasureInfo,
    MusicalIR,
    NoteEvent,
    SectionArrangement,
    SectionInfo,
    Timeline,
    TrackMetadata,
    TrackNotes,
)


def _make_rich_ir(num_bars: int = 8) -> MusicalIR:
    bpm = 120.0
    beat_sec = 0.5
    bar_sec = 2.0
    beats = [
        BeatEvent(
            index=i,
            time_sec=round(i * beat_sec, 3),
            measure=(i // 4) + 1,
            beat_in_measure=(i % 4) + 1,
            is_downbeat=(i % 4 == 0),
        )
        for i in range(num_bars * 4)
    ]
    measures = [
        MeasureInfo(
            number=m,
            start_sec=round((m - 1) * bar_sec, 3),
            end_sec=round(m * bar_sec, 3),
            time_signature="4/4",
            key="C major",
        )
        for m in range(1, num_bars + 1)
    ]
    chord_specs = [
        ("C", "C", "maj"),
        ("G", "G", "maj"),
        ("Am", "A", "min"),
        ("F", "F", "maj"),
        ("D", "D", "maj"),
        ("A7", "A", "dom7"),
        ("Bm", "B", "min"),
        ("G", "G", "maj"),
    ]
    harmony = [
        ChordEvent(
            id=f"ch_{idx + 1}",
            measure=idx + 1,
            beat=1.0,
            duration_beats=4.0,
            start_sec=round(idx * bar_sec, 3),
            end_sec=round((idx + 1) * bar_sec, 3),
            symbol=sym,
            root=root,
            quality=qual,
            key_context="C major",
            confidence=0.8,
        )
        for idx, (sym, root, qual) in enumerate(chord_specs[:num_bars])
    ]
    melody_notes = [
        NoteEvent(
            id=f"m_{i}",
            midi=midi,
            pitch_name=name,
            measure=bar,
            beat=beat,
            duration_beats=1.0,
            start_sec=round((bar - 1) * bar_sec + (beat - 1.0) * beat_sec, 3),
            end_sec=round((bar - 1) * bar_sec + beat * beat_sec, 3),
        )
        for i, (bar, beat, midi, name) in enumerate(
            [
                (1, 1.0, 64, "E4"),
                (1, 2.0, 65, "F4"),
                (1, 3.0, 67, "G4"),
                (2, 1.0, 67, "G4"),
                (2, 2.0, 69, "A4"),
                (2, 3.0, 71, "B4"),
                (5, 1.0, 66, "F#4"),
                (5, 2.0, 67, "G4"),
                (5, 3.0, 69, "A4"),
            ]
        )
    ]
    bass_notes = [
        NoteEvent(
            id=f"b_{bar}",
            midi=48 if bar <= 4 else 50,
            pitch_name="C3" if bar <= 4 else "D3",
            measure=bar,
            beat=1.0,
            duration_beats=4.0,
            start_sec=round((bar - 1) * bar_sec, 3),
            end_sec=round(bar * bar_sec, 3),
        )
        for bar in range(1, num_bars + 1)
    ]
    sections = [
        SectionInfo(
            id="sec_1",
            label="Verse 1",
            start_measure=1,
            end_measure=4,
            start_sec=0.0,
            end_sec=8.0,
            recommended_visual_focus="melody_contour",
        ),
        SectionInfo(
            id="sec_2",
            label="Chorus 1",
            start_measure=5,
            end_measure=8,
            start_sec=8.0,
            end_sec=16.0,
            recommended_visual_focus="instrument_spotlight",
        ),
    ]
    arrangement = ArrangementAnalysis(
        source="symbolic_tracks",
        detected_roles=["melody", "bass", "piano"],
        energy_arc=[0.42, 0.88],
        sections=[
            SectionArrangement(
                section_id="sec_1",
                section_label="Verse 1",
                measure_range=(1, 4),
                time_range=(0.0, 8.0),
                active_layers=["melody", "bass"],
                entered_layers=["melody", "bass"],
                exited_layers=[],
                density_score=0.42,
                texture="sparse",
                layers=[
                    InstrumentLayerSummary(role="melody", instrument="Lead", source="symbolic", active=True, pattern_role="lead"),
                    InstrumentLayerSummary(role="bass", instrument="Bass", source="symbolic", active=True, pattern_role="bass"),
                ],
            ),
            SectionArrangement(
                section_id="sec_2",
                section_label="Chorus 1",
                measure_range=(5, 8),
                time_range=(8.0, 16.0),
                active_layers=["melody", "bass", "piano"],
                entered_layers=["piano"],
                exited_layers=[],
                density_score=0.88,
                texture="climax",
                layers=[
                    InstrumentLayerSummary(role="melody", instrument="Lead", source="symbolic", active=True, pattern_role="lead"),
                    InstrumentLayerSummary(role="bass", instrument="Bass", source="symbolic", active=True, pattern_role="bass"),
                    InstrumentLayerSummary(role="piano", instrument="Piano", source="symbolic", active=True, pattern_role="comping"),
                ],
            ),
        ],
    )
    return MusicalIR(
        metadata=TrackMetadata(
            title="Step 5 Test Song",
            duration_sec=num_bars * bar_sec,
            genre_profile="modern_pop",
            bpm_global=bpm,
            time_signature="4/4",
            global_key=KeyInfo(tonic="C", mode="major", confidence=0.82),
        ),
        timeline=Timeline(beats=beats, measures=measures, beats_per_bar=4, pickup_beats=0),
        sections=sections,
        tracks=[
            TrackNotes(id="tr_mel", role="melody", instrument="Lead", notes=melody_notes),
            TrackNotes(id="tr_bass", role="bass", instrument="Electric Bass", notes=bass_notes),
        ],
        harmony=harmony,
        arrangement=arrangement,
    )


def test_expanded_overrides_meter_key_regions_chord_split_sections_and_merge() -> None:
    ir = _make_rich_ir(8)
    profile = default_profile_registry.get("modern_pop")

    # 1. Incremental patch A: key regions (m.1-4 C major, m.5-8 D major) + mid-bar chord split + section shift
    patch_a = OverridesPatch(
        key_regions=[
            KeyRegionOverride(start_measure=1, end_measure=4, tonic="C", mode="major"),
            KeyRegionOverride(start_measure=5, end_measure=8, tonic="D", mode="major"),
        ],
        chords=[ChordOverride(chord_id="ch_2", symbol="G/B")],
        add_chords=[ChordAddOverride(measure=1, beat=3.0, symbol="Em7", split_existing=True)],
        sections=[
            SectionOverride(section_id="sec_1", end_measure=4, form_letter="A"),
            SectionOverride(section_id="sec_2", label="Chorus Lift", start_measure=5, end_measure=8, form_letter="B"),
        ],
        add_sections=[SectionAddOverride(label="Tag", start_measure=8, end_measure=8, form_letter="C")],
    )
    # 2. Incremental patch B merged on top: delete ch_8 & keep patch_a intact
    patch_b = OverridesPatch(chords=[ChordOverride(chord_id="ch_8", delete=True)])
    merged = merge_overrides(patch_a, patch_b)
    assert merged.key_regions is not None and len(merged.key_regions) == 2
    assert len(merged.add_chords) == 1
    assert len(merged.chords) == 2

    patched = apply_overrides(ir, merged)
    default_analyzer_registry.run_all(patched, profile)

    # Mid-bar split in bar 1: C now beats 1..3 (duration 2.0), Em7 at beat 3 (duration 2.0)
    bar1_chords = [c for c in patched.harmony if c.measure == 1]
    assert [c.symbol for c in bar1_chords] == ["C", "Em7"]
    assert bar1_chords[0].duration_beats == 2.0
    assert bar1_chords[1].beat == 3.0
    assert bar1_chords[1].duration_beats == 2.0

    # Inversion override on ch_2 -> G/B -> V6
    ch2 = next(c for c in patched.harmony if c.id == "ch_2")
    assert ch2.bass == "B"
    assert ch2.inversion == 1

    # Key region override makes m.5 D chord I in D major, and A7 V7 in D major
    ch5 = next(c for c in patched.harmony if c.id == "ch_5")
    ch6 = next(c for c in patched.harmony if c.id == "ch_6")
    assert ch5.key_context == "D major"
    assert ch5.roman_numeral == "I"
    assert ch6.roman_numeral == "V7"

    # Deleted chord is gone, added section present
    assert all(c.id != "ch_8" for c in patched.harmony)
    assert any(s.label == "Tag" and s.start_measure == 8 for s in patched.sections)

    # 3. Time signature + pickup re-gridding override
    ts_patch = OverridesPatch(time_signature="3/4", pickup_beats=1)
    ts_ir = apply_overrides(ir, ts_patch)
    assert ts_ir.metadata.time_signature == "3/4"
    assert ts_ir.timeline.beats_per_bar == 3
    assert ts_ir.timeline.pickup_beats == 1
    assert ts_ir.timeline.measures[0].number == 0
    assert ts_ir.timeline.measures[0].is_pickup is True


def test_composition_arrangement_rubric_and_grounded_essay_en_and_zh() -> None:
    ir = _make_rich_ir(8)
    profile = default_profile_registry.get("modern_pop")
    default_analyzer_registry.run_all(ir, profile)

    fact_pack = build_verified_fact_pack(ir, profile)
    assert "arrangement" in fact_pack and fact_pack["arrangement"] is not None
    assert "key_regions" in fact_pack
    assert "motifs" in fact_pack

    rubric_en = build_essay_rubric(ir, profile, depth="advanced", language="en", style="composition_arrangement")
    assert rubric_en["style"] == "composition_arrangement"
    assert any("Arrangement" in s for s in rubric_en["required_sections"])
    assert any("Reusable Composition" in s for s in rubric_en["required_sections"])

    rubric_zh = build_essay_rubric(ir, profile, depth="advanced", language="zh", style="composition_arrangement")
    assert rubric_zh["style"] == "composition_arrangement"
    assert any("编曲配器" in s for s in rubric_zh["required_sections"])
    assert any("可复用" in s for s in rubric_zh["required_sections"])

    essay_en = render_grounded_template_essay(ir, profile, depth="advanced", language="en", style="composition_arrangement")
    hydrated_en = validate_and_hydrate_essay(essay_en, ir, project_id="p_test", max_excerpts=0)
    assert hydrated_en.validation.invalid_count == 0
    assert "## 4. Arrangement, Instrumentation & Texture" in essay_en

    essay_zh = render_grounded_template_essay(ir, profile, depth="advanced", language="zh", style="composition_arrangement")
    hydrated_zh = validate_and_hydrate_essay(essay_zh, ir, project_id="p_test", language="zh", max_excerpts=0)
    assert hydrated_zh.validation.invalid_count == 0
    assert "## 4. 编曲配器、织体与能量演进" in essay_zh


def test_rich_ab_what_if_voicing_bass_rhythm_and_reorchestration(tmp_path: Path) -> None:
    ir = _make_rich_ir(4)
    profile = default_profile_registry.get("jazz")
    default_analyzer_registry.run_all(ir, profile)

    # Styled voicings produce distinct MIDI pitch collections
    _, _, bass_close, upper_close = build_styled_voicing("Cmaj7", "close")
    _, _, _, upper_open = build_styled_voicing("Cmaj7", "open_spread")
    _, _, _, upper_shell = build_styled_voicing("Cmaj7", "shell")
    _, _, _, upper_quartal = build_styled_voicing("Cmaj7", "quartal")
    _, _, bass_ped, _ = build_styled_voicing("G7", "close", pedal_bass="C")
    assert upper_open != upper_close
    assert len(upper_shell) < len(upper_close)
    assert upper_quartal != upper_close
    assert bass_ped == bass_close  # pedal C matches C bass

    walk = build_walking_bass_line(48, 53, beats=4)
    assert len(walk) == 4 and walk[0] == 48 and abs(walk[-1] - 53) == 1

    # Natural-language what-if inference in GroundedTemplateProvider
    provider = GroundedTemplateProvider()
    qa_bass = asyncio.run(
        provider.answer_draft_qa(
            ir,
            anchor_measure=1,
            question="What if the bass played a walking bass line here?",
            language="en",
        )
    )
    assert qa_bass.what_if_type == "bass_line"
    assert qa_bass.alternative.bass_pattern == "walking"
    assert qa_bass.alternative.chord_symbol == qa_bass.original.chord_symbol

    # Synthesize A vs B and confirm the two WAV clips are distinct audio waveforms
    qa_synth = synthesize_qa_comparison_audio(ir, qa_bass, tmp_path / "qa_audio")
    wav_a_path = tmp_path / (qa_synth.original.audio_clip_path or "")
    wav_b_path = tmp_path / (qa_synth.alternative.audio_clip_path or "")
    assert wav_a_path.exists() and wav_b_path.exists()
    sig_a, _ = sf.read(str(wav_a_path))
    sig_b, _ = sf.read(str(wav_b_path))
    assert sig_a.shape == sig_b.shape
    assert float(np.max(np.abs(sig_a - sig_b))) > 0.05

    # Re-orchestration what-if (bass_and_melody) also renders distinctly
    qa_orch = QAComparisonSegment(
        id="qa_orch",
        anchor_measure=1,
        trigger_sec=0.0,
        what_if_type="re_orchestration",
        question="What if we drop chords and keep bass + melody?",
        explanation="Strips comping to spotlight counterpoint.",
        original=QAComparisonOption(label="Original (A): C", chord_symbol="C"),
        alternative=QAComparisonOption(
            label="Alternative (B): C (bass_and_melody)",
            chord_symbol="C",
            arrangement_mode="bass_and_melody",
            bass_pattern="whole_note",
        ),
    )
    qa_orch = synthesize_qa_comparison_audio(ir, qa_orch, tmp_path / "qa_audio")
    sig_oa, _ = sf.read(str(tmp_path / (qa_orch.original.audio_clip_path or "")))
    sig_ob, _ = sf.read(str(tmp_path / (qa_orch.alternative.audio_clip_path or "")))
    assert float(np.max(np.abs(sig_oa - sig_ob))) > 0.05


def test_mcp_step5_query_arrangement_excerpt_overrides_and_whatif(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", ai_mode="antigravity")
    app = create_app(settings)

    # Seed project with audio + pre-built rich IR so every Step 5 MCP tool is exercised deterministically
    sr = 22050
    t = np.linspace(0.0, 16.0, sr * 16, endpoint=False)
    sig = (0.25 * np.sin(2 * np.pi * 261.63 * t) + 0.15 * np.sin(2 * np.pi * 329.63 * t)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, sig, sr, format="WAV", subtype="PCM_16")

    ws = app.state.orchestrator.workspace_for("proj_step5")
    ws.save_audio("demo.wav", buf.getvalue())
    app.state.db.create_project(
        project_id="proj_step5",
        title="Step 5 Demo",
        audio_filename="demo.wav",
        genre_profile="modern_pop",
        ai_mode="antigravity",
    )

    ir = _make_rich_ir(8)
    profile = default_profile_registry.get("modern_pop")
    ws.save_raw_ir(ir)
    default_analyzer_registry.run_all(ir, profile)
    ws.save_analysis(ir)

    # Also drop a mock Demucs stem to verify available_stems + stem slicing
    stems_dir = ws.mir_dir / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    sf.write(str(stems_dir / "bass.wav"), (0.2 * np.sin(2 * np.pi * 65.41 * t)).astype(np.float32), sr, subtype="PCM_16")

    mcp = MusicVibeMCPServer(settings)

    # 1. tools/list exposes all 10 tools
    list_resp = mcp.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    assert list_resp is not None
    names = {tool["name"] for tool in list_resp["result"]["tools"]}
    assert {
        "list_projects",
        "get_analysis_ir",
        "get_essay_rubric",
        "save_essay",
        "save_storyboard",
        "add_qa_comparison",
        "query_notes",
        "get_arrangement_section",
        "export_audio_excerpt",
        "apply_overrides",
    }.issubset(names)

    # 2. get_essay_rubric with style='composition_arrangement'
    rubric_res = mcp.call_tool(
        "get_essay_rubric",
        {"project_id": "proj_step5", "depth": "advanced", "style": "composition_arrangement", "language": "en"},
    )
    assert rubric_res["rubric"]["style"] == "composition_arrangement"
    assert rubric_res["fact_pack"]["arrangement"]["source"] == "symbolic_tracks"

    # 3. query_notes filtered by bar range & role
    q_res = mcp.call_tool(
        "query_notes",
        {"project_id": "proj_step5", "start_measure": 1, "end_measure": 2, "track_role": "melody"},
    )
    assert q_res["measure_range"] == [1, 2]
    assert len(q_res["harmony"]) == 2
    assert len(q_res["tracks"]) == 1
    assert q_res["tracks"][0]["role"] == "melody"
    assert q_res["tracks"][0]["note_count"] == 6
    assert "passing_tone" in q_res["tracks"][0]["chord_relation_counts"] or "chord_tone" in q_res["tracks"][0]["chord_relation_counts"]

    # 4. get_arrangement_section
    arr_res = mcp.call_tool("get_arrangement_section", {"project_id": "proj_step5", "measure": 6})
    assert arr_res["source"] == "symbolic_tracks"
    assert "bass" in arr_res["available_stems"]
    assert len(arr_res["sections"]) == 1
    assert arr_res["sections"][0]["label"] == "Chorus 1"
    assert arr_res["sections"][0]["arrangement"]["entered_layers"] == ["piano"]

    # 5. export_audio_excerpt (mix + isolated stem + symbolic fallback)
    ex_mix = mcp.call_tool("export_audio_excerpt", {"project_id": "proj_step5", "start_measure": 1, "end_measure": 2, "stem": "mix"})
    assert ex_mix["source"] == "audio_mix"
    assert Path(ex_mix["file_path"]).exists()
    assert ex_mix["rms_db"] > -60.0 and ex_mix["spectral_centroid_hz"] > 100.0

    ex_bass = mcp.call_tool("export_audio_excerpt", {"project_id": "proj_step5", "start_measure": 1, "end_measure": 2, "stem": "bass"})
    assert ex_bass["source"] == "audio_stem"
    assert ex_bass["spectral_centroid_hz"] < ex_mix["spectral_centroid_hz"]

    ex_synth = mcp.call_tool("export_audio_excerpt", {"project_id": "proj_step5", "start_measure": 1, "end_measure": 2, "stem": "piano"})
    assert ex_synth["source"] == "synthesized_ir"
    assert Path(ex_synth["file_path"]).exists()

    # 6. apply_overrides via MCP (incremental merge + immediate theory re-run)
    ovr_res = mcp.call_tool(
        "apply_overrides",
        {
            "project_id": "proj_step5",
            "overrides": {
                "key_regions": [
                    {"start_measure": 1, "end_measure": 4, "tonic": "C", "mode": "major"},
                    {"start_measure": 5, "end_measure": 8, "tonic": "D", "mode": "major"},
                ],
                "add_chords": [{"measure": 1, "beat": 3.0, "symbol": "Em7", "split_existing": True}],
            },
            "merge": True,
        },
    )
    assert ovr_res["applied"] is True
    assert ovr_res["key_regions_count"] == 2
    assert ovr_res["chords_count"] == 9
    reloaded = ws.load_analysis()
    assert reloaded is not None
    assert next(c for c in reloaded.harmony if c.id == "ch_5").roman_numeral == "I"

    # 7. add_qa_comparison without alternative_chord (bass_line what-if)
    qa_resp = mcp.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "add_qa_comparison",
                "arguments": {
                    "project_id": "proj_step5",
                    "anchor_measure": 1,
                    "question": "What if the bass played whole notes with open spread voicing?",
                    "explanation": "Whole-note bass + open spread creates ballad space.",
                    "voicing_style": "open_spread",
                    "bass_pattern": "whole_note",
                    "rhythm_style": "sustained_pad",
                },
            },
        }
    )
    assert qa_resp is not None and qa_resp["result"]["isError"] is False
    qa_payload = json.loads(qa_resp["result"]["content"][0]["text"])
    qa_obj = qa_payload["qa_comparison"]
    assert qa_obj["what_if_type"] == "bass_line"
    assert qa_obj["alternative"]["voicing_style"] == "open_spread"
    assert qa_obj["alternative"]["bass_pattern"] == "whole_note"
    assert qa_obj["original"]["audio_clip_path"] is not None
    assert qa_obj["alternative"]["audio_clip_path"] is not None
