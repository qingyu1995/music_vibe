"""Step 4 roadmap tests: repetition-based form/phrase structure, motifs, true NCTs, flexible loops."""

from __future__ import annotations

import json

from music_vibe.llm.base import build_fact_pack
from music_vibe.profiles import create_default_profile_registry
from music_vibe.theory.ir import (
    ChordEvent,
    KeyInfo,
    KeyRegion,
    MeasureInfo,
    MusicalIR,
    NoteEvent,
    SectionInfo,
    Timeline,
    TrackMetadata,
    TrackNotes,
)
from music_vibe.theory.music_utils import midi_to_pitch_name
from music_vibe.theory.registry import create_default_analyzer_registry

PROFILES = create_default_profile_registry()
ANALYZERS = create_default_analyzer_registry()


def _mk_chords(specs: list[tuple[str, str, str]], *, key: str = "C major", bar_sec: float = 2.0) -> list[ChordEvent]:
    return [
        ChordEvent(
            id=f"ch_{i + 1:02d}",
            measure=i + 1,
            beat=1.0,
            start_sec=round(i * bar_sec, 3),
            end_sec=round((i + 1) * bar_sec, 3),
            symbol=sym,
            root=root,
            quality=qual,
            key_context=key,
        )
        for i, (sym, root, qual) in enumerate(specs)
    ]


def _mk_notes(midi_seq: list[tuple[int, float, float]], *, bpm: float = 120.0) -> list[NoteEvent]:
    """Build NoteEvents from `(midi, start_beat_zero_based, dur_beats)` tuples in 4/4."""
    b_sec = 60.0 / bpm
    out: list[NoteEvent] = []
    for idx, (midi, sb, dur) in enumerate(midi_seq):
        m = int(sb // 4) + 1
        beat = (sb % 4) + 1.0
        out.append(
            NoteEvent(
                id=f"n_{idx:03d}",
                midi=midi,
                pitch_name=midi_to_pitch_name(midi),
                measure=m,
                beat=round(beat, 2),
                duration_beats=dur,
                start_sec=round(sb * b_sec, 3),
                end_sec=round((sb + dur) * b_sec, 3),
            )
        )
    return out


# ---------------------------------------------------------------------------
# 1. Non-chord-tone types judged against the chord's REAL notes
# ---------------------------------------------------------------------------


def test_melodic_nct_classification_judged_against_real_chord_tones() -> None:
    # Bar 1: C major (C-E-G) — Eb (63) is NOT a chord tone (must NOT be called guide_tone!)
    # Bar 2: G major (G-B-D) — C5 (72) prepared from bar 1 resolving down to B4 (71) is a 4-3 suspension!
    # Also test passing tone (C->D->E), neighbor tone (G->A->G), appoggiatura (C->A->G), anticipation (B->B into G)
    chords = _mk_chords(
        [
            ("C", "C", "maj"),   # m.1: beats 0..4
            ("G", "G", "maj"),   # m.2: beats 4..8
            ("C", "C", "maj"),   # m.3: beats 8..12
            ("C", "C", "maj"),   # m.4: beats 12..16
            ("G", "G", "maj"),   # m.5: beats 16..20
        ]
    )
    notes = _mk_notes(
        [
            # m.1 (C major): C4(60) -> D4(62, passing) -> E4(64, guide) -> C5(72, chord)
            (60, 0.0, 1.0),
            (62, 1.0, 1.0),
            (64, 2.0, 1.0),
            (72, 3.0, 1.0),
            # m.2 (G major): C5(72, suspension!) -> B4(71, guide) -> G4(67, chord) -> G4(67, chord)
            (72, 4.0, 1.0),
            (71, 5.0, 1.0),
            (67, 6.0, 1.0),
            (67, 7.0, 1.0),
            # m.3 (C major): G4(67) -> A4(69, neighbor) -> G4(67) -> Eb4(63, chromatic NCT, NOT guide!)
            (67, 8.0, 1.0),
            (69, 9.0, 1.0),
            (67, 10.0, 1.0),
            (63, 11.0, 1.0),
            # m.4 (C major): C4(60) -> A4(69, appoggiatura: leap +9, step -2 to G) -> G4(67) -> B4(71, anticipation into G!)
            (60, 12.0, 1.0),
            (69, 13.0, 1.0),
            (67, 14.0, 1.0),
            (71, 15.0, 1.0),
            # m.5 (G major): B4(71, guide)
            (71, 16.0, 4.0),
        ]
    )
    ir = MusicalIR(
        metadata=TrackMetadata(title="NCT Test", bpm_global=120.0, global_key=KeyInfo(tonic="C", mode="major")),
        timeline=Timeline(measures=[MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0) for i in range(5)]),
        harmony=chords,
        tracks=[TrackNotes(id="track_1", role="melody", instrument="flute", notes=notes)],
    )
    ANALYZERS.run_all(ir, PROFILES.get("modern_pop"))
    rels = [n.chord_relation for n in ir.tracks[0].notes]

    assert rels[0] == "chord_tone"     # C over C
    assert rels[1] == "passing_tone"   # D between C and E
    assert rels[2] == "guide_tone"     # E (real major 3rd of C)
    assert rels[4] == "suspension"     # C5 held from bar 1 resolving down to B4 over G
    assert rels[5] == "guide_tone"     # B4 (real major 3rd of G)
    assert rels[9] == "neighbor_tone"  # A4 between G4 and G4
    assert rels[11] != "guide_tone"    # Eb over C major is NOT a guide tone!
    assert rels[13] == "appoggiatura"  # leap C4 -> A4 resolving down by step to G4
    assert rels[15] == "anticipation"  # B4 on beat 4 of C anticipating B4 on beat 1 of G

    mel_find = next(f for f in ir.theory_findings if f.id == "find_mel_contour")
    assert mel_find.evidence["nct_counts"]["suspension"] == 1
    assert mel_find.evidence["nct_counts"]["passing_tone"] == 1
    assert mel_find.evidence["nct_counts"]["neighbor_tone"] == 1


# ---------------------------------------------------------------------------
# 2. Repetition-based form labels (AABA, transposed repeats) + parallel period
# ---------------------------------------------------------------------------


def test_form_phrase_pass_detects_aaba_and_parallel_period() -> None:
    # 32-bar AABA song:
    # A1 (m.1-8):  4+4 parallel period — bars 1-4 end on V (HC), bars 5-8 open parallel and end V->I (PAC)
    # A2 (m.9-16): same progression & melody -> repeats A1
    # B  (m.17-24): contrasting bridge (IV-iv-iii-vi-ii-V7-ii-V7)
    # A3 (m.25-32): transposed up a whole step (D major!) -> still recognized as A' via local-key Roman numerals!
    a_bars = [
        ("C", "C", "maj"), ("Am", "A", "min"), ("F", "F", "maj"), ("G", "G", "maj"),
        ("C", "C", "maj"), ("Am", "A", "min"), ("G7", "G", "dom7"), ("C", "C", "maj"),
    ]
    b_bars = [
        ("F", "F", "maj"), ("Fm", "F", "min"), ("Em", "E", "min"), ("Am", "A", "min"),
        ("Dm", "D", "min"), ("G7", "G", "dom7"), ("Dm", "D", "min"), ("G7", "G", "dom7"),
    ]
    a_d_maj = [
        ("D", "D", "maj"), ("Bm", "B", "min"), ("G", "G", "maj"), ("A", "A", "maj"),
        ("D", "D", "maj"), ("Bm", "B", "min"), ("A7", "A", "dom7"), ("D", "D", "maj"),
    ]
    chords = (
        _mk_chords(a_bars, key="C major")
        + [c.model_copy(update={"id": f"ch_{i + 9:02d}", "measure": i + 9, "start_sec": (i + 8) * 2.0, "end_sec": (i + 9) * 2.0}) for i, c in enumerate(_mk_chords(a_bars, key="C major"))]
        + [c.model_copy(update={"id": f"ch_{i + 17:02d}", "measure": i + 17, "start_sec": (i + 16) * 2.0, "end_sec": (i + 17) * 2.0}) for i, c in enumerate(_mk_chords(b_bars, key="C major"))]
        + [c.model_copy(update={"id": f"ch_{i + 25:02d}", "measure": i + 25, "start_sec": (i + 24) * 2.0, "end_sec": (i + 25) * 2.0}) for i, c in enumerate(_mk_chords(a_d_maj, key="D major"))]
    )
    # Melody for A1 ending on tonic C5 (72) for PAC; parallel opening in bars 1-2 & 5-6
    a_mel = [
        (64, 0.0, 2.0), (67, 2.0, 2.0), (69, 4.0, 2.0), (67, 6.0, 2.0),
        (65, 8.0, 4.0), (67, 12.0, 4.0),
        (64, 16.0, 2.0), (67, 18.0, 2.0), (69, 20.0, 2.0), (67, 22.0, 2.0),
        (71, 24.0, 4.0), (72, 28.0, 4.0),
    ]
    all_mel = list(a_mel)
    all_mel += [(m, sb + 32.0, d) for m, sb, d in a_mel]
    all_mel += [(72, 64.0 + i * 4.0, 4.0) for i in range(8)]
    all_mel += [(m + 2, sb + 96.0, d) for m, sb, d in a_mel]

    sections = [
        SectionInfo(id="sec_1", label="Section 1", start_measure=1, end_measure=8, start_sec=0.0, end_sec=16.0),
        SectionInfo(id="sec_2", label="Section 2", start_measure=9, end_measure=16, start_sec=16.0, end_sec=32.0),
        SectionInfo(id="sec_3", label="Section 3", start_measure=17, end_measure=24, start_sec=32.0, end_sec=48.0),
        SectionInfo(id="sec_4", label="Section 4", start_measure=25, end_measure=32, start_sec=48.0, end_sec=64.0),
    ]
    ir = MusicalIR(
        metadata=TrackMetadata(title="AABA Period", bpm_global=120.0, global_key=KeyInfo(tonic="C", mode="major")),
        timeline=Timeline(measures=[MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0) for i in range(32)]),
        sections=sections,
        harmony=chords,
        key_regions=[
            KeyRegion(start_measure=1, end_measure=24, start_sec=0.0, end_sec=48.0, tonic="C", mode="major", confidence=0.95),
            KeyRegion(start_measure=25, end_measure=32, start_sec=48.0, end_sec=64.0, tonic="D", mode="major", confidence=0.92),
        ],
        tracks=[TrackNotes(id="track_1", role="vocal", instrument="voice", notes=_mk_notes(all_mel))],
    )
    ANALYZERS.run_all(ir, PROFILES.get("modern_pop"))

    letters = [s.form_letter for s in ir.sections]
    assert letters[0] == "A"
    assert letters[1].startswith("A") and ir.sections[1].repeats_section_id == "sec_1"
    assert letters[2] == "B" and ir.sections[2].repeats_section_id is None
    assert letters[3].startswith("A'") and ir.sections[3].repeats_section_id == "sec_1"

    assert ir.sections[0].cadence_type == "PAC"
    assert ir.sections[0].phrase_structure == "4+4 (parallel period)"
    assert ir.sections[2].cadence_type == "HC"

    form_find = next(f for f in ir.theory_findings if f.id == "find_form_architecture")
    assert form_find.evidence["base_form"] == "AABA"
    assert any(f.type == "phrase_structure" for f in ir.theory_findings)


# ---------------------------------------------------------------------------
# 3. Motif detection: exact, diatonic sequence, and inversion
# ---------------------------------------------------------------------------


def test_motif_pass_detects_exact_diatonic_sequence_and_inversion() -> None:
    # 4-note rising-and-falling motif:
    # m.1: C4-D4-E4-C4 (+2, +2, -4)
    # m.2: D4-E4-F4-D4 (+2, +1, -3) -> diatonic sequence up a step!
    # m.3: C4-D4-E4-C4 -> exact repeat!
    # m.4: G4-F4-Eb4-G4 (-2, -2, +4) -> melodic inversion!
    notes = _mk_notes(
        [
            (60, 0.0, 1.0), (62, 1.0, 1.0), (64, 2.0, 1.0), (60, 3.0, 1.0),
            (62, 4.0, 1.0), (64, 5.0, 1.0), (65, 6.0, 1.0), (62, 7.0, 1.0),
            (60, 8.0, 1.0), (62, 9.0, 1.0), (64, 10.0, 1.0), (60, 11.0, 1.0),
            (67, 12.0, 1.0), (65, 13.0, 1.0), (63, 14.0, 1.0), (67, 15.0, 1.0),
        ]
    )
    chords = _mk_chords([("C", "C", "maj"), ("Dm", "D", "min"), ("C", "C", "maj"), ("G", "G", "maj")])
    ir = MusicalIR(
        metadata=TrackMetadata(title="Motif Study", bpm_global=120.0, global_key=KeyInfo(tonic="C", mode="major")),
        timeline=Timeline(measures=[MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0) for i in range(4)]),
        harmony=chords,
        tracks=[TrackNotes(id="track_1", role="melody", instrument="violin", notes=notes)],
    )
    ANALYZERS.run_all(ir, PROFILES.get("modern_pop"))

    assert len(ir.motifs) >= 1
    m1 = ir.motifs[0]
    assert m1.intervals == [2, 2, -4]
    assert len(m1.occurrences) == 4
    vars_found = {o.variation for o in m1.occurrences}
    assert "sequence" in vars_found
    assert "inversion" in vars_found
    assert any(f.type == "melodic_sequence" for f in ir.theory_findings)

    # Fact pack includes motifs
    pack = json.loads(build_fact_pack(ir, PROFILES.get("modern_pop")))
    assert len(pack["motifs"]) >= 1


# ---------------------------------------------------------------------------
# 4. Flexible loop detection (2-chord vamp, phase-shifted loop, 8-chord Canon)
# ---------------------------------------------------------------------------


def test_progression_pass_handles_vamps_phase_shift_and_canon() -> None:
    # Case A: 2-chord Dorian vamp (Dm7 -> G) repeated 3x after a 1-chord intro!
    vamp_chords = _mk_chords(
        [
            ("Am", "A", "min"),  # 1-chord intro at index 0 (off-phase!)
            ("Dm", "D", "min"), ("G", "G", "maj"),
            ("Dm", "D", "min"), ("G", "G", "maj"),
            ("Dm", "D", "min"), ("G", "G", "maj"),
        ],
        key="C major",
    )
    ir_vamp = MusicalIR(
        metadata=TrackMetadata(title="Vamp", global_key=KeyInfo(tonic="C", mode="major")),
        timeline=Timeline(measures=[MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0) for i in range(7)]),
        harmony=vamp_chords,
    )
    ANALYZERS.run_all(ir_vamp, PROFILES.get("modern_pop"))
    vamp_progs = [p for p in ir_vamp.progressions if p.loop_count == 3 and p.pattern_length == 2]
    assert len(vamp_progs) == 1
    assert "ii–V" in vamp_progs[0].label or "Vamp" in vamp_progs[0].label

    # Case B: 8-chord Pachelbel Canon progression (not sliced into two 4-chord chunks!)
    canon_chords = _mk_chords(
        [
            ("C", "C", "maj"), ("G", "G", "maj"), ("Am", "A", "min"), ("Em", "E", "min"),
            ("F", "F", "maj"), ("C", "C", "maj"), ("F", "F", "maj"), ("G", "G", "maj"),
        ],
        key="C major",
    )
    ir_canon = MusicalIR(
        metadata=TrackMetadata(title="Canon", global_key=KeyInfo(tonic="C", mode="major")),
        timeline=Timeline(measures=[MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0) for i in range(8)]),
        harmony=canon_chords,
    )
    ANALYZERS.run_all(ir_canon, PROFILES.get("modern_pop"))
    assert len(ir_canon.progressions) == 1
    assert "Canon" in ir_canon.progressions[0].label
    assert ir_canon.progressions[0].pattern_length == 8

    # Case C: 3-chord Aeolian cadence starting at index 1 (off-phase)
    aeo_chords = _mk_chords(
        [("C", "C", "maj"), ("Ab", "Ab", "maj"), ("Bb", "Bb", "maj"), ("C", "C", "maj")],
        key="C major",
    )
    ir_aeo = MusicalIR(
        metadata=TrackMetadata(title="Aeolian", global_key=KeyInfo(tonic="C", mode="major")),
        timeline=Timeline(measures=[MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0) for i in range(4)]),
        harmony=aeo_chords,
    )
    ANALYZERS.run_all(ir_aeo, PROFILES.get("modern_pop"))
    assert any("Aeolian Cadence" in p.label and p.pattern_length == 3 for p in ir_aeo.progressions)
