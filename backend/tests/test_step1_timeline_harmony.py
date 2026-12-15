"""Step 1 roadmap tests: meter/pickup timeline, beat-level harmony, inversions, local keys."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from music_vibe.bench.annotations import (
    ChordAnnotation,
    evaluate_ir,
    ir_chord_to_harte,
    parse_key_label,
    score_chords,
    symbol_to_harte,
)
from music_vibe.bench.runner import (
    DEFAULT_BENCHMARK_SCENARIOS,
    scenario_reference,
    synthesize_benchmark_track,
)
from music_vibe.mir import LocalPythonMIRRunner
from music_vibe.notation import render_sheet_music
from music_vibe.profiles import create_default_profile_registry
from music_vibe.theory.ir import (
    ChordEvent,
    KeyInfo,
    KeyRegion,
    MeasureInfo,
    MusicalIR,
    OverridesPatch,
    Timeline,
    TrackMetadata,
    apply_overrides,
)
from music_vibe.theory.registry import create_default_analyzer_registry

PROFILES = create_default_profile_registry()
ANALYZERS = create_default_analyzer_registry()
SCENARIOS = {s.id: s for s in DEFAULT_BENCHMARK_SCENARIOS}


def _ir_from_chords(
    chords: list[tuple[str, str, str, str | None]],
    key: KeyInfo,
    *,
    key_regions: list[KeyRegion] | None = None,
) -> MusicalIR:
    harmony = [
        ChordEvent(
            id=f"ch_{i + 1:02d}",
            measure=i + 1,
            start_sec=i * 2.0,
            end_sec=(i + 1) * 2.0,
            symbol=sym,
            root=root,
            quality=quality,
            bass=bass,
        )
        for i, (sym, root, quality, bass) in enumerate(chords)
    ]
    regions = key_regions or []

    def key_at(m: int) -> str:
        for r in regions:
            if r.start_measure <= m <= r.end_measure:
                return r.label
        return key.label

    for c in harmony:
        c.key_context = key_at(c.measure)
    return MusicalIR(
        metadata=TrackMetadata(title="Symbolic", global_key=key),
        timeline=Timeline(
            measures=[
                MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0, key=key_at(i + 1))
                for i in range(len(chords))
            ]
        ),
        harmony=harmony,
        key_regions=regions,
    )


# ---------------------------------------------------------------------------
# Symbolic theory: secondary dominants, inversions, modulation
# ---------------------------------------------------------------------------


def test_secondary_dominants_and_figured_bass_inversions() -> None:
    ir = _ir_from_chords(
        [
            ("C", "C", "maj", None),
            ("A7", "A", "dom7", None),
            ("Dm", "D", "min", None),
            ("G7/B", "G", "dom7", "B"),
            ("C/E", "C", "maj", "E"),
            ("D7", "D", "dom7", None),
            ("G", "G", "maj", None),
            ("C", "C", "maj", None),
        ],
        KeyInfo(tonic="C", mode="major"),
    )
    ANALYZERS.run_all(ir, PROFILES.get("modern_pop"))
    romans = [c.roman_numeral for c in ir.harmony]
    assert romans == ["I", "V7/ii", "ii", "V⁶₅", "I⁶", "V7/V", "V", "I"]
    assert ir.harmony[1].secondary_target == "ii"
    assert ir.harmony[5].secondary_target == "V"
    assert ir.harmony[3].inversion == 1
    types = [f.type for f in ir.theory_findings]
    assert types.count("secondary_dominant") == 2
    assert "authentic_cadence" in types


def test_local_key_regions_drive_roman_numerals_and_modulation_finding() -> None:
    regions = [
        KeyRegion(start_measure=1, end_measure=4, start_sec=0.0, end_sec=8.0, tonic="C", mode="major", confidence=0.9),
        KeyRegion(start_measure=5, end_measure=8, start_sec=8.0, end_sec=16.0, tonic="D", mode="major", confidence=0.8),
    ]
    ir = _ir_from_chords(
        [
            ("C", "C", "maj", None),
            ("F", "F", "maj", None),
            ("G7", "G", "dom7", None),
            ("A7", "A", "dom7", None),
            ("D", "D", "maj", None),
            ("G", "G", "maj", None),
            ("A7", "A", "dom7", None),
            ("D", "D", "maj", None),
        ],
        KeyInfo(tonic="C", mode="major"),
        key_regions=regions,
    )
    ANALYZERS.run_all(ir, PROFILES.get("modern_pop"))
    # In the D-major region D is I and A7 is V7 (not V7/ii relative to the global C major)
    assert ir.harmony[4].roman_numeral == "I"
    assert ir.harmony[6].roman_numeral == "V7"
    assert ir.key_for_measure(6).label == "D major"
    assert any(f.type == "modulation" for f in ir.theory_findings)


def test_global_key_override_remaps_inherited_local_keys() -> None:
    regions = [
        KeyRegion(start_measure=1, end_measure=4, start_sec=0.0, end_sec=8.0, tonic="A", mode="minor"),
        KeyRegion(start_measure=5, end_measure=8, start_sec=8.0, end_sec=16.0, tonic="E", mode="minor"),
    ]
    ir = _ir_from_chords(
        [("Am", "A", "min", None)] * 4 + [("Em", "E", "min", None)] * 4,
        KeyInfo(tonic="A", mode="minor"),
        key_regions=regions,
    )
    patched = apply_overrides(ir, OverridesPatch(global_key=KeyInfo(tonic="C", mode="major")))
    assert patched.key_regions[0].label == "C major"
    assert patched.key_regions[1].label == "E minor"  # genuine modulation is kept
    assert patched.timeline.measures[0].key == "C major"
    assert patched.harmony[0].key_context == "C major"
    assert ir.key_regions[0].label == "A minor"  # cached IR untouched


# ---------------------------------------------------------------------------
# Notation: pickup bar + several chords per bar
# ---------------------------------------------------------------------------


def test_notation_renders_pickup_and_multiple_chords_per_bar() -> None:
    measures = [MeasureInfo(number=0, start_sec=0.0, end_sec=0.5, is_pickup=True, key="G major")]
    measures += [
        MeasureInfo(number=i, start_sec=0.5 + (i - 1) * 2.0, end_sec=0.5 + i * 2.0, key="G major")
        for i in range(1, 3)
    ]
    harmony = [
        ChordEvent(id="ch_01", measure=1, beat=1.0, start_sec=0.5, end_sec=1.5, symbol="G", root="G", quality="maj", duration_beats=2.0),
        ChordEvent(id="ch_01_b3", measure=1, beat=3.0, start_sec=1.5, end_sec=2.5, symbol="D/F#", root="D", quality="maj", bass="F#", inversion=1, duration_beats=2.0),
        ChordEvent(id="ch_02", measure=2, beat=1.0, start_sec=2.5, end_sec=4.5, symbol="Em", root="E", quality="min", duration_beats=4.0),
    ]
    ir = MusicalIR(
        metadata=TrackMetadata(title="Pickup", global_key=KeyInfo(tonic="G", mode="major"), time_signature="4/4"),
        timeline=Timeline(measures=measures, beats_per_bar=4, pickup_beats=1),
        harmony=harmony,
    )
    ANALYZERS.run_all(ir, PROFILES.get("modern_pop"))
    assert ir.harmony[1].roman_numeral == "V⁶"

    for fmt in ("western", "jianpu", "guitar_tab", "dual_western_jianpu"):
        result = render_sheet_music(ir, fmt)  # type: ignore[arg-type]
        assert result.svg
    jianpu = render_sheet_music(ir, "jianpu").svg
    assert "D/F#" in jianpu and "Em" in jianpu


# ---------------------------------------------------------------------------
# Annotation conversion & mir_eval scoring
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("symbol", "harte"),
    [
        ("C", "C:maj"),
        ("Am7", "A:min7"),
        ("G/B", "G:maj/3"),
        ("D7/C", "D:7/b7"),
        ("B7#11", "B:7(#11)"),
        ("Bbmaj9", "Bb:maj9"),
        ("F#m7b5", "F#:hdim7"),
        ("Cadd9", "C:maj(9)"),
        ("N", "N"),
        ("E:min", "E:min"),
    ],
)
def test_symbol_to_harte(symbol: str, harte: str) -> None:
    assert symbol_to_harte(symbol) == harte


def test_ir_quality_harte_and_key_parsing() -> None:
    assert ir_chord_to_harte("C", "maj", "E") == "C:maj/3"
    assert ir_chord_to_harte("G", "dom7alt") == "G:7(b9,#9,b13)"
    assert parse_key_label("Eb:min") == "Eb minor"
    assert parse_key_label("F# major") == "F# major"


def test_score_chords_rewards_exact_and_penalizes_wrong_inversion() -> None:
    ref = ChordAnnotation.from_segments([(0.0, 2.0, "C"), (2.0, 4.0, "G/B")])
    exact = ChordAnnotation.from_segments([(0.0, 2.0, "C"), (2.0, 4.0, "G/B")])
    root_pos = ChordAnnotation.from_segments([(0.0, 2.0, "C"), (2.0, 4.0, "G")])
    s_exact = score_chords(ref, exact)
    s_root = score_chords(ref, root_pos)
    assert s_exact["root_overlap"] == pytest.approx(1.0, abs=0.03)
    if "majmin_inv" in s_exact:
        assert s_exact["majmin_inv"] == pytest.approx(1.0)
        assert s_root["majmin"] == pytest.approx(1.0)
        assert s_root["majmin_inv"] == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# Real audio (synthetic but exact ground truth): meter, pickup, beat-level chords, key change
# ---------------------------------------------------------------------------


def _analyze_scenario(scenario_id: str, tmp_path: Path) -> tuple[MusicalIR, dict]:
    sc = SCENARIOS[scenario_id]
    wav = tmp_path / f"{sc.id}.wav"
    synthesize_benchmark_track(sc, wav)
    profile = PROFILES.get(sc.profile_id)
    runner = LocalPythonMIRRunner(stem_backend="lightweight_hpss", transcription_backend="lightweight_f0")
    ir = runner.extract(wav, sc.title, profile, tmp_path / "work")
    ANALYZERS.run_all(ir, profile)
    return ir, evaluate_ir(ir, scenario_reference(sc))


def test_audio_triple_meter_detected(tmp_path: Path) -> None:
    ir, metrics = _analyze_scenario("waltz_three_four", tmp_path)
    assert ir.timeline.beats_per_bar == 3
    assert ir.metadata.time_signature == "3/4"
    assert ir.timeline.meter_confidence is not None
    assert metrics["chord_root_overlap"] >= 0.8


def test_audio_pickup_bar_detected(tmp_path: Path) -> None:
    ir, metrics = _analyze_scenario("ballad_pickup", tmp_path)
    assert ir.timeline.pickup_beats == 1
    assert ir.timeline.measures[0].number == 0 and ir.timeline.measures[0].is_pickup
    assert metrics["chord_root_overlap"] >= 0.8


def test_audio_two_chords_per_bar_and_slash_bass(tmp_path: Path) -> None:
    ir, metrics = _analyze_scenario("pop_two_chords_per_bar", tmp_path)
    mid_bar = [c for c in ir.harmonic_events() if c.beat > 1.0]
    assert len(mid_bar) >= 4, "expected beat-level chord changes inside bars"
    assert any(c.inversion == 1 for c in ir.harmony), "expected an inverted (slash) chord"
    assert all(c.confidence is not None for c in ir.harmonic_events())
    assert metrics["chord_root_overlap"] >= 0.75


def test_audio_modulation_key_regions(tmp_path: Path) -> None:
    ir, metrics = _analyze_scenario("modulation_secondary_dominants", tmp_path)
    labels = [r.label for r in ir.key_regions]
    assert "C major" in labels and "D major" in labels
    assert metrics["key_region_accuracy"] >= 0.7
    assert any(f.type == "modulation" for f in ir.theory_findings)
    assert any(c.secondary_target for c in ir.harmonic_events())
    assert np.isfinite(metrics["chord_root_overlap"])
