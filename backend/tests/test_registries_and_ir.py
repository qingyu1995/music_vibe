"""Tests for Canonical IR v1.1, GenreProfileRegistry, AnalyzerRegistry DAG, and overrides."""

from __future__ import annotations

import pytest

from music_vibe.profiles import GenreProfile, create_default_profile_registry
from music_vibe.theory.ir import (
    ChordEvent,
    ChordOverride,
    KeyInfo,
    MusicalIR,
    OverridesPatch,
    SectionInfo,
    SectionOverride,
    TrackMetadata,
    VocalAnalysis,
    apply_overrides,
)
from music_vibe.theory.registry import (
    AnalyzerRegistry,
    PassResult,
    create_default_analyzer_registry,
)


def test_profile_registry_extensibility() -> None:
    reg = create_default_profile_registry()
    assert reg.has("modern_pop")
    assert reg.has("jazz")
    assert reg.has("rnb_neosoul")

    pop = reg.get("modern_pop")
    assert pop.vocal_analysis_mode == "default_on"
    assert "guitar_tab" in pop.supported_notations

    jazz = reg.get("jazz")
    assert jazz.quantize_grid == 3
    assert jazz.swing_expected is True
    assert jazz.vocal_analysis_mode == "conditional"

    # Verify registering a brand-new genre profile works with zero core edits
    chamber = GenreProfile(
        id="classical_chamber",
        display_name="Classical Chamber",
        description="Triadic functional harmony and motivic voice-leading analysis.",
        stem_roles=("piano", "strings"),
        quantize_grid=4,
        swing_expected=False,
        chord_vocabulary="classical_triads",
        vocal_analysis_mode="off",
        default_notation="western",
        supported_notations=("western", "jianpu", "dual_western_jianpu"),
        analyzer_passes=("key_mode", "functional_harmony", "melodic_contour"),
        default_visual_focus="melody_contour",
    )
    reg.register(chamber)
    assert reg.get("classical_chamber").display_name == "Classical Chamber"


def test_analyzer_dag_ordering_and_cycle_detection() -> None:
    class DummyPass:
        def __init__(self, pid: str, deps: tuple[str, ...]) -> None:
            self.id = pid
            self.depends_on = deps

        def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
            return True

        def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
            return PassResult(pass_id=self.id)

    reg = AnalyzerRegistry()
    reg.register(DummyPass("c", ("a", "b")))
    reg.register(DummyPass("b", ("a",)))
    reg.register(DummyPass("a", ()))

    ordered = [p.id for p in reg.resolve_execution_order(["c"])]
    assert ordered == ["a", "b", "c"]

    # Cyclic dependency must raise ValueError
    cyc = AnalyzerRegistry()
    cyc.register(DummyPass("x", ("y",)))
    cyc.register(DummyPass("y", ("x",)))
    with pytest.raises(ValueError, match="Cyclic"):
        cyc.resolve_execution_order(["x"])


def test_vocal_pass_skipped_on_instrumental_jazz_and_active_on_pop() -> None:
    profiles = create_default_profile_registry()
    analyzers = create_default_analyzer_registry()

    jazz_ir = MusicalIR(
        metadata=TrackMetadata(title="Instrumental Jazz", genre_profile="jazz", has_vocals=False),
        vocal_analysis=VocalAnalysis(present=False),
    )
    jazz_results = {r.pass_id: r for r in analyzers.run_all(jazz_ir, profiles.get("jazz"))}
    assert jazz_results["vocal_performance"].skipped is True

    pop_ir = MusicalIR(
        metadata=TrackMetadata(title="Pop Vocal", genre_profile="modern_pop", has_vocals=True),
        vocal_analysis=VocalAnalysis(present=True),
    )
    pop_results = {r.pass_id: r for r in analyzers.run_all(pop_ir, profiles.get("modern_pop"))}
    assert pop_results["vocal_performance"].skipped is False


def test_non_destructive_overrides() -> None:
    ir = MusicalIR(
        metadata=TrackMetadata(title="Test", bpm_global=120.0, global_key=KeyInfo(tonic="C", mode="major")),
        sections=[SectionInfo(id="s1", label="Verse", start_measure=1, end_measure=4, start_sec=0.0, end_sec=8.0)],
        harmony=[
            ChordEvent(
                id="ch_01",
                measure=1,
                start_sec=0.0,
                end_sec=2.0,
                symbol="C",
                root="C",
                quality="maj",
                roman_numeral="I",
            )
        ],
    )
    patch = OverridesPatch(
        global_key=KeyInfo(tonic="D", mode="major"),
        bpm_global=124.0,
        chords=[ChordOverride(chord_id="ch_01", symbol="Dmaj9", roman_numeral="Imaj9")],
        sections=[SectionOverride(section_id="s1", label="Intro Hook", recommended_visual_focus="chord_voicing")],
    )
    patched = apply_overrides(ir, patch)

    assert ir.metadata.global_key.tonic == "C"  # Original untouched
    assert patched.metadata.global_key.tonic == "D"
    assert patched.metadata.bpm_global == 124.0
    assert patched.harmony[0].symbol == "Dmaj9"
    assert patched.sections[0].label == "Intro Hook"
    assert patched.sections[0].recommended_visual_focus == "chord_voicing"
