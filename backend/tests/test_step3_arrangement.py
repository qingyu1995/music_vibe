"""Step 3 roadmap tests: stem & symbolic arrangement extraction, ArrangementPass, and fact pack."""

from __future__ import annotations

import json
from pathlib import Path

import music21
import numpy as np
import soundfile as sf

from music_vibe.llm.base import build_fact_pack
from music_vibe.mir import (
    extract_arrangement_from_stems,
    extract_symbolic_ir,
    merge_hybrid_arrangement,
)
from music_vibe.mir.stems import StemBundle
from music_vibe.profiles import create_default_profile_registry
from music_vibe.theory.ir import MeasureInfo, SectionInfo
from music_vibe.theory.registry import create_default_analyzer_registry

PROFILES = create_default_profile_registry()
ANALYZERS = create_default_analyzer_registry()


def _build_dynamic_arrangement_score() -> music21.stream.Score:
    """Build a 12-bar 4-part score with clear Intro -> Chorus (entry+comping shift) -> Bridge (breakdown)."""
    score = music21.stream.Score()
    vocal = music21.stream.Part(id="Vocal")
    vocal.partName = "Voice"
    vocal.insert(0, music21.instrument.Vocalist())

    piano = music21.stream.Part(id="Piano")
    piano.partName = "Acoustic Piano"
    piano.insert(0, music21.instrument.Piano())

    bass = music21.stream.Part(id="Bass")
    bass.partName = "Electric Bass"
    bass.insert(0, music21.instrument.ElectricBass())

    drums = music21.stream.Part(id="Drums")
    drums.partName = "Drum Kit"
    drums.insert(0, music21.instrument.Percussion())

    prog = [("C", ["C4", "E4", "G4"], "C2", "G4"), ("G", ["B3", "D4", "G4"], "G2", "B4"),
            ("Am", ["C4", "E4", "A4"], "A2", "C5"), ("F", ["C4", "F4", "A4"], "F2", "A4")]
    marks = {1: "Intro", 5: "Chorus", 9: "Bridge"}

    for bar_i in range(12):
        m_num = bar_i + 1
        sym, tri, bass_note, mel_note = prog[bar_i % 4]
        mv = music21.stream.Measure(number=m_num)
        mp = music21.stream.Measure(number=m_num)
        mb = music21.stream.Measure(number=m_num)
        md = music21.stream.Measure(number=m_num)

        if bar_i == 0:
            for m in (mv, mp, mb, md):
                m.insert(0, music21.meter.TimeSignature("4/4"))
            mv.insert(0, music21.tempo.MetronomeMark(number=120))
            mv.insert(0, music21.key.Key("C"))
        if m_num in marks:
            mv.insert(0, music21.expressions.RehearsalMark(marks[m_num]))

        mp.insert(0, music21.harmony.ChordSymbol(sym))

        if bar_i < 4:
            # Intro: sparse sustained piano pads only
            mp.append(music21.chord.Chord(tri, quarterLength=4.0))
            mv.append(music21.note.Rest(quarterLength=4.0))
            mb.append(music21.note.Rest(quarterLength=4.0))
            md.append(music21.note.Rest(quarterLength=4.0))
        elif bar_i < 8:
            # Chorus: full band enters; piano shifts to quarter-note block comping, walking bass, drums
            for beat in range(4):
                mp.insert(float(beat), music21.chord.Chord(tri, quarterLength=1.0))
                mb.insert(float(beat), music21.note.Note(bass_note, quarterLength=1.0))
                hit = music21.note.Unpitched()
                hit.quarterLength = 1.0
                md.insert(float(beat), hit)
            mv.insert(0.0, music21.note.Note(mel_note, quarterLength=2.0))
            mv.insert(2.0, music21.note.Note(mel_note, quarterLength=2.0))
        else:
            # Bridge breakdown: drums and bass drop out; sparse vocal + sustained piano pad
            mp.append(music21.chord.Chord(tri, quarterLength=4.0))
            mv.append(music21.note.Note(mel_note, quarterLength=4.0))
            mb.append(music21.note.Rest(quarterLength=4.0))
            md.append(music21.note.Rest(quarterLength=4.0))

        vocal.append(mv)
        piano.append(mp)
        bass.append(mb)
        drums.append(md)

    for p in (vocal, piano, bass, drums):
        score.insert(0, p)
    return score


def _write_tone_stem(
    path: Path,
    sr: int,
    total_sec: float,
    active_windows: list[tuple[float, float, float]],
    *,
    percussive: bool = False,
) -> None:
    """Write a stem WAV that is active only inside `(start_sec, end_sec, freq_hz)` windows."""
    n = round(total_sec * sr)
    y = np.zeros(n, dtype=np.float32)
    for s_sec, e_sec, freq in active_windows:
        s_i = max(0, int(s_sec * sr))
        e_i = min(n, int(e_sec * sr))
        if e_i <= s_i:
            continue
        t = np.arange(e_i - s_i, dtype=np.float64) / sr
        if percussive:
            # Crisp impulses every 0.5s
            sig = np.zeros_like(t)
            for beat_t in np.arange(0.0, (e_sec - s_sec), 0.5):
                b0 = int(beat_t * sr)
                bl = min(int(0.08 * sr), len(sig) - b0)
                if bl > 0:
                    bt = np.arange(bl) / sr
                    sig[b0 : b0 + bl] += 0.55 * np.sin(2 * np.pi * freq * bt) * np.exp(-32.0 * bt)
            y[s_i:e_i] += sig.astype(np.float32)
        else:
            sig = 0.35 * np.sin(2 * np.pi * freq * t) + 0.12 * np.sin(2 * np.pi * 2 * freq * t)
            y[s_i:e_i] += sig.astype(np.float32)
    sf.write(str(path), y, sr, subtype="PCM_16")


def test_symbolic_arrangement_entries_breakdown_comping_shift_and_fact_pack(tmp_path: Path) -> None:
    score = _build_dynamic_arrangement_score()
    xml_path = tmp_path / "dynamic_arr.musicxml"
    score.write("musicxml", fp=str(xml_path))

    profile = PROFILES.get("modern_pop")
    ir = extract_symbolic_ir(xml_path, "Dynamic Arrangement", profile, tmp_path / "work")
    ANALYZERS.run_all(ir, profile)

    arr = ir.arrangement
    assert arr.source == "symbolic_tracks"
    assert set(arr.detected_roles) == {"vocal", "piano", "bass", "drums"}
    assert len(arr.sections) == 3

    intro, chorus, bridge = arr.sections
    assert intro.section_label == "Intro"
    assert intro.active_layers == ["piano"]
    assert intro.texture == "sparse"

    assert chorus.section_label == "Chorus"
    assert {"vocal", "bass", "drums"} <= set(chorus.entered_layers)
    assert chorus.texture == "climax"
    assert chorus.density_score > intro.density_score

    assert bridge.section_label == "Bridge"
    assert {"bass", "drums"} <= set(bridge.exited_layers)
    assert bridge.texture == "breakdown"

    arr_findings = [f for f in ir.theory_findings if f.category == "arrangement"]
    types = {f.type for f in arr_findings}
    assert "instrument_entry" in types
    assert "texture_breakdown" in types
    assert "arrangement_climax" in types
    assert "comping_pattern_shift" in types
    assert "register_stratification" in types
    assert all(f.recommended_visual_focus == "instrument_spotlight" for f in arr_findings)

    # Idempotency: running analyzers again must not duplicate arrangement findings
    count_before = len(arr_findings)
    ANALYZERS.run_all(ir, profile)
    assert len([f for f in ir.theory_findings if f.category == "arrangement"]) == count_before

    # LLM fact pack exposes compact arrangement summary
    pack = json.loads(build_fact_pack(ir, profile))
    assert pack["arrangement"]["source"] == "symbolic_tracks"
    assert len(pack["arrangement"]["sections"]) == 3
    assert "drums" in pack["arrangement"]["sections"][1]["entered_layers"]


def test_six_stem_demucs_style_arrangement_and_hybrid_merge(tmp_path: Path) -> None:
    sr = 22050
    total_sec = 18.0
    stems_dir = tmp_path / "stems"
    stems_dir.mkdir()

    # Verse (0-6s): vocals + piano; Chorus (6-12s): +drums +bass +guitar; Breakdown (12-18s): piano + vocals only
    stem_files = {
        "vocals": stems_dir / "vocals.wav",
        "drums": stems_dir / "drums.wav",
        "bass": stems_dir / "bass.wav",
        "guitar": stems_dir / "guitar.wav",
        "piano": stems_dir / "piano.wav",
        "other": stems_dir / "other.wav",
    }
    _write_tone_stem(stem_files["vocals"], sr, total_sec, [(0.0, 18.0, 523.25)])
    _write_tone_stem(stem_files["piano"], sr, total_sec, [(0.0, 18.0, 392.0)])
    _write_tone_stem(stem_files["drums"], sr, total_sec, [(6.0, 12.0, 110.0)], percussive=True)
    _write_tone_stem(stem_files["bass"], sr, total_sec, [(6.0, 12.0, 82.4)])
    _write_tone_stem(stem_files["guitar"], sr, total_sec, [(6.0, 12.0, 659.25)])
    _write_tone_stem(stem_files["other"], sr, total_sec, [])  # silent stem should be ignored

    bundle = StemBundle(
        backend_used="demucs:htdemucs_6s",
        vocals_path=stem_files["vocals"],
        harmony_path=stem_files["other"],
        bass_path=stem_files["bass"],
        drums_path=stem_files["drums"],
        has_vocals=True,
        vocal_presence_score=0.9,
        has_guitar=True,
        stem_paths=stem_files,
    )
    measures = [MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0) for i in range(9)]
    sections = [
        SectionInfo(id="sec_1", label="Verse", start_measure=1, end_measure=3, start_sec=0.0, end_sec=6.0),
        SectionInfo(id="sec_2", label="Chorus", start_measure=4, end_measure=6, start_sec=6.0, end_sec=12.0),
        SectionInfo(id="sec_3", label="Breakdown", start_measure=7, end_measure=9, start_sec=12.0, end_sec=18.0),
    ]

    stem_arr = extract_arrangement_from_stems(bundle, sections, measures, sr=sr, has_vocals=True)
    assert stem_arr.source == "audio_stems"
    assert set(stem_arr.detected_roles) == {"vocals", "piano", "drums", "bass", "guitar"}

    verse, chorus, breakdown = stem_arr.sections
    assert set(verse.active_layers) == {"vocals", "piano"}
    assert {"drums", "bass", "guitar"} <= set(chorus.entered_layers)
    assert chorus.texture == "climax"
    assert {"drums", "bass", "guitar"} <= set(breakdown.exited_layers)
    assert breakdown.texture == "breakdown"

    # Instrumental gating: has_vocals=False omits vocals stem from arrangement
    inst_arr = extract_arrangement_from_stems(bundle, sections, measures, sr=sr, has_vocals=False)
    assert "vocals" not in inst_arr.detected_roles

    # Hybrid merge preserves symbolic registers and adds stem loudness & spectral centroid
    score = _build_dynamic_arrangement_score()
    xml_path = tmp_path / "dyn.musicxml"
    score.write("musicxml", fp=str(xml_path))
    sym_ir = extract_symbolic_ir(xml_path, "Hybrid Test", PROFILES.get("modern_pop"), tmp_path / "sym_w")
    merged = merge_hybrid_arrangement(sym_ir.arrangement, stem_arr)
    assert merged.source == "hybrid"
    piano_overall = next(ly for ly in merged.layers_overall if ly.role == "piano")
    assert piano_overall.register_low is not None
    assert piano_overall.energy_db is not None
    assert piano_overall.spectral_centroid_hz is not None


def test_audio_mir_runner_populates_arrangement_and_findings(tmp_path: Path) -> None:
    from music_vibe.bench.runner import GENRE_BENCHMARK_SCENARIOS, synthesize_benchmark_track
    from music_vibe.mir import LocalPythonMIRRunner

    sc = GENRE_BENCHMARK_SCENARIOS[0]
    wav_path = tmp_path / "pop.wav"
    synthesize_benchmark_track(sc, wav_path)

    profile = PROFILES.get(sc.profile_id)
    runner = LocalPythonMIRRunner(stem_backend="lightweight_hpss", transcription_backend="lightweight_f0")
    ir = runner.extract(wav_path, sc.title, profile, tmp_path / "work")
    ANALYZERS.run_all(ir, profile)

    assert ir.arrangement.source == "audio_stems"
    assert len(ir.arrangement.sections) == len(ir.sections)
    assert len(ir.arrangement.energy_arc) == len(ir.sections)
    assert any(f.category == "arrangement" for f in ir.theory_findings)

