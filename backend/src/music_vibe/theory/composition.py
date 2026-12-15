"""Composition-level analysis passes: repetition-based form/phrase structure and motif detection."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Literal

import numpy as np

from music_vibe.theory.analyzers import QUALITY_INTERVALS, _base_roman, _key_of
from music_vibe.theory.ir import (
    ChordEvent,
    MotifInfo,
    MotifOccurrence,
    MusicalIR,
    NoteEvent,
    SectionInfo,
    TheoryFinding,
)
from music_vibe.theory.music_utils import TONIC_TO_PC
from music_vibe.theory.registry import PassResult

if TYPE_CHECKING:
    from music_vibe.profiles.base import GenreProfile

# ---------------------------------------------------------------------------
# Helpers for Form & Phrase Structure
# ---------------------------------------------------------------------------


def _section_harmony(ir: MusicalIR, start_m: int, end_m: int) -> list[ChordEvent]:
    return [c for c in ir.harmonic_events() if start_m <= c.measure <= end_m]


def _lead_notes_in_span(ir: MusicalIR, start_m: int, end_m: int) -> list[NoteEvent]:
    lead = next((t for t in ir.tracks if t.role != "drums" and t.notes), None)
    if lead is None:
        return []
    ordered = sorted(
        (n for n in lead.notes if start_m <= n.measure <= end_m),
        key=lambda n: (n.start_sec, -n.midi),
    )
    # Collapse polyphonic attacks to top voice
    top: list[NoteEvent] = []
    for n in ordered:
        if not top or abs(n.start_sec - top[-1].start_sec) > 0.03:
            top.append(n)
    return top


def _span_pc_vector(chords: list[ChordEvent], notes: list[NoteEvent]) -> np.ndarray:
    vec = np.zeros(12, dtype=np.float64)
    for c in chords:
        r_pc = TONIC_TO_PC.get(c.root, 0)
        w = c.duration_beats or 2.0
        for iv in QUALITY_INTERVALS.get(c.quality, (0, 4, 7)):
            vec[(r_pc + iv) % 12] += w
    for n in notes:
        vec[n.midi % 12] += 0.5 * max(0.25, n.duration_beats)
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 1e-8 else vec


def _seq_sim(a: list[str], b: list[str]) -> float:
    if not a or not b:
        return 0.0
    return float(SequenceMatcher(None, a, b).ratio())


def _contour_sim(notes_a: list[NoteEvent], notes_b: list[NoteEvent]) -> float:
    if len(notes_a) < 2 or len(notes_b) < 2:
        return 0.0
    sa = [int(np.sign(notes_a[i + 1].midi - notes_a[i].midi)) for i in range(len(notes_a) - 1)]
    sb = [int(np.sign(notes_b[i + 1].midi - notes_b[i].midi)) for i in range(len(notes_b) - 1)]
    return float(SequenceMatcher(None, sa, sb).ratio())


def _classify_cadence(
    chords: list[ChordEvent],
    lead_notes: list[NoteEvent],
    ir: MusicalIR,
) -> str | None:
    if not chords:
        return None
    last = chords[-1]
    prev = chords[-2] if len(chords) >= 2 else None
    last_base = _base_roman(last.roman_numeral or last.symbol)
    prev_base = _base_roman(prev.roman_numeral or prev.symbol) if prev else ""

    dom_bases = {"V", "vii", "bII"}
    tonic_bases = {"I", "i"}
    subdom_bases = {"IV", "iv"}
    submed_bases = {"vi", "VI", "bVI"}

    if prev is not None and prev_base in dom_bases and last_base in tonic_bases:
        # Authentic cadence: PAC if root-position tonic AND final melody note lands on tonic
        tonic_pc, _, _ = _key_of(last, ir)
        mel_on_tonic = bool(lead_notes) and (lead_notes[-1].midi % 12 == tonic_pc)
        if (last.inversion in (0, None)) and mel_on_tonic:
            return "PAC"
        return "IAC"
    if prev is not None and prev_base in dom_bases and last_base in submed_bases:
        return "DC"
    if prev is not None and prev_base in subdom_bases and last_base in tonic_bases:
        return "PC"
    if last_base in dom_bases:
        return "HC"
    return None


def _analyze_phrase_structure(sec: SectionInfo, ir: MusicalIR) -> tuple[str | None, str | None]:
    """Infer phrase structure (period / sentence / repeated phrase) and closing cadence for a section."""
    sec_chords = _section_harmony(ir, sec.start_measure, sec.end_measure)
    sec_notes = _lead_notes_in_span(ir, sec.start_measure, sec.end_measure)
    end_cad = _classify_cadence(sec_chords, sec_notes, ir)

    n_bars = max(1, sec.end_measure - sec.start_measure + 1)
    if sec.start_measure == 0 and n_bars > 1:
        # Exclude anacrusis bar 0 from phrase bar count
        eff_start = 1
        n_bars = sec.end_measure
    else:
        eff_start = sec.start_measure

    if n_bars < 4:
        return f"{n_bars}-bar phrase", end_cad

    if 6 <= n_bars <= 10:
        half = n_bars // 2
        mid_m = eff_start + half - 1
        h1_chords = _section_harmony(ir, eff_start, mid_m)
        h2_chords = _section_harmony(ir, mid_m + 1, sec.end_measure)
        h1_notes = _lead_notes_in_span(ir, eff_start, mid_m)
        h2_notes = _lead_notes_in_span(ir, mid_m + 1, sec.end_measure)
        mid_cad = _classify_cadence(h1_chords, h1_notes, ir)

        # Opening 2 bars of half 1 vs opening 2 bars of half 2
        q1_end = eff_start + max(1, half // 2) - 1
        q3_start = mid_m + 1
        q3_end = q3_start + max(1, half // 2) - 1
        open1_romans = [_base_roman(c.roman_numeral or c.symbol) for c in _section_harmony(ir, eff_start, q1_end)]
        open2_romans = [_base_roman(c.roman_numeral or c.symbol) for c in _section_harmony(ir, q3_start, q3_end)]
        open1_notes = _lead_notes_in_span(ir, eff_start, q1_end)
        open2_notes = _lead_notes_in_span(ir, q3_start, q3_end)

        open_mel = _contour_sim(open1_notes, open2_notes)
        open_har = _seq_sim(open1_romans, open2_romans)
        open_sim = (0.55 * open_mel + 0.45 * open_har) if (open1_notes and open2_notes) else open_har

        # Sentence check: 2+2 presentation + 4 continuation (bars 1-2 ~ bars 3-4, bars 5-8 contrasts)
        q2_start = q1_end + 1
        q2_romans = [_base_roman(c.roman_numeral or c.symbol) for c in _section_harmony(ir, q2_start, mid_m)]
        q2_notes = _lead_notes_in_span(ir, q2_start, mid_m)
        pres_mel = _contour_sim(open1_notes, q2_notes)
        pres_har = _seq_sim(open1_romans, q2_romans)
        pres_sim = (0.6 * pres_mel + 0.4 * pres_har) if (open1_notes and q2_notes) else pres_har

        h1_romans = [_base_roman(c.roman_numeral or c.symbol) for c in h1_chords]
        h2_romans = [_base_roman(c.roman_numeral or c.symbol) for c in h2_chords]
        halves_sim = _seq_sim(h1_romans, h2_romans)

        # Period: antecedent ends HC, consequent ends PAC/IAC
        if mid_cad == "HC" and end_cad in {"PAC", "IAC"}:
            if open_sim >= 0.60:
                return f"{half}+{n_bars - half} (parallel period)", end_cad
            return f"{half}+{n_bars - half} (contrasting period)", end_cad

        # Sentence: 2+2 basic idea + repetition, followed by 4-bar continuation
        if n_bars == 8 and pres_sim >= 0.65 and halves_sim < 0.72:
            return "2+2+4 (sentence)", end_cad

        if halves_sim >= 0.85 and (not h1_notes or not h2_notes or _contour_sim(h1_notes, h2_notes) >= 0.65):
            return f"{half}+{n_bars - half} (repeated phrase)", end_cad

        return f"{half}+{n_bars - half} phrase", end_cad

    return f"{n_bars}-bar phrase", end_cad


def _canonical_form_name(base_letters: list[str]) -> str:
    joined = "".join(base_letters)
    if joined == "AABA":
        return "32-bar / AABA Song Form"
    if joined in {"ABAB", "ABABCB", "ABABCBB"}:
        return f"Verse–Chorus Form ({joined})"
    if joined == "ABA":
        return "Ternary Form (ABA)"
    if joined == "ABAC":
        return "ABAC Form"
    if joined == "AB":
        return "Binary Form (AB)"
    if len(base_letters) >= 2 and len(set(base_letters)) == 1:
        return f"Strophic / Repeating Form ({joined})"
    return f"Sectional Form ({'–'.join(base_letters)})"


class FormPhrasePass:
    """Assigns repetition-based form letters (A/A'/B/C), closing cadences, and phrase structure."""

    id = "form_phrase"
    depends_on: tuple[str, ...] = ("functional_harmony",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return len(ir.sections) >= 1 and len(ir.harmonic_events()) >= 2

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        arr_by_sec = {s.section_id: s for s in ir.arrangement.sections}

        # Build per-section fingerprints
        fingerprints: list[tuple[SectionInfo, list[str], np.ndarray, list[NoteEvent], str, float | None]] = []
        for sec in ir.sections:
            chords = _section_harmony(ir, sec.start_measure, sec.end_measure)
            notes = _lead_notes_in_span(ir, sec.start_measure, sec.end_measure)
            romans = [_base_roman(c.roman_numeral or c.symbol) for c in chords]
            pc_vec = _span_pc_vector(chords, notes)
            local_key = chords[0].key_context if chords else ir.metadata.global_key.label
            density = arr_by_sec[sec.id].density_score if sec.id in arr_by_sec else None
            fingerprints.append((sec, romans, pc_vec, notes, local_key, density))

        # Repetition-based clustering into A, A', B, C...
        prototypes: list[tuple[str, int]] = []  # (base_letter, fingerprint_index)
        variant_counts: dict[str, int] = {}
        base_letters: list[str] = []
        full_letters: list[str] = []

        for idx, (sec, romans, pc_vec, notes, local_key, density) in enumerate(fingerprints):
            best_letter: str | None = None
            best_proto_idx = -1
            best_sim = 0.0

            for letter, p_idx in prototypes:
                p_sec, p_romans, p_vec, p_notes, _, _ = fingerprints[p_idx]
                r_sim = _seq_sim(romans, p_romans)
                c_sim = float(np.dot(pc_vec, p_vec)) if (np.any(pc_vec) and np.any(p_vec)) else 0.0
                m_sim = _contour_sim(notes, p_notes) if (len(notes) >= 3 and len(p_notes) >= 3) else None

                # If local keys differ (transposed repeat!), rely on local-key Roman numerals + melody contour
                if romans and p_romans:
                    sim = (0.55 * r_sim + 0.25 * m_sim + 0.20 * c_sim) if m_sim is not None else (0.72 * r_sim + 0.28 * c_sim)
                else:
                    sim = c_sim

                # Mild penalty if section lengths differ drastically (> 2x)
                len_a = max(1, sec.end_measure - sec.start_measure + 1)
                len_b = max(1, p_sec.end_measure - p_sec.start_measure + 1)
                if max(len_a, len_b) > 2 * min(len_a, len_b):
                    sim *= 0.75

                if sim > best_sim:
                    best_sim = sim
                    best_letter = letter
                    best_proto_idx = p_idx

            if best_letter is not None and best_sim >= 0.70:
                p_sec, _, _, _, p_key, p_density = fingerprints[best_proto_idx]
                is_varied = (
                    best_sim < 0.92
                    or local_key != p_key
                    or (density is not None and p_density is not None and abs(density - p_density) >= 0.15)
                )
                if is_varied:
                    variant_counts[best_letter] = variant_counts.get(best_letter, 0) + 1
                    letter_str = best_letter + ("'" * variant_counts[best_letter])
                else:
                    letter_str = best_letter
                sec.form_letter = letter_str
                sec.repeats_section_id = p_sec.id
                base_letters.append(best_letter)
                full_letters.append(letter_str)
            else:
                new_letter = chr(ord("A") + len(prototypes))
                prototypes.append((new_letter, idx))
                sec.form_letter = new_letter
                sec.repeats_section_id = None
                base_letters.append(new_letter)
                full_letters.append(new_letter)

            # Phrase structure & closing cadence
            phrase_str, cadence = _analyze_phrase_structure(sec, ir)
            sec.phrase_structure = phrase_str
            sec.cadence_type = cadence

        # Emit idempotent form & phrase findings
        existing_ids = {f.id for f in ir.theory_findings}
        added = 0

        def add_finding(finding: TheoryFinding) -> None:
            nonlocal added
            if finding.id not in existing_ids:
                ir.theory_findings.append(finding)
                existing_ids.add(finding.id)
                added += 1

        if len(ir.sections) >= 2:
            form_name = _canonical_form_name(base_letters)
            sec_map = [
                f"{s.form_letter} ({s.label}, m.{s.start_measure}–{s.end_measure}"
                + (f", {s.cadence_type}" if s.cadence_type else "")
                + ")"
                for s in ir.sections
            ]
            add_finding(
                TheoryFinding(
                    id="find_form_architecture",
                    category="form",
                    type="form_architecture",
                    importance=0.88,
                    measure_range=(ir.sections[0].start_measure, ir.sections[-1].end_measure),
                    time_range=(ir.sections[0].start_sec, ir.sections[-1].end_sec),
                    recommended_visual_focus="chord_voicing",
                    summary=f"{form_name}: {' → '.join(full_letters)} ({'; '.join(sec_map[:5])}).",
                    evidence={
                        "form_letters": full_letters,
                        "base_form": "".join(base_letters),
                        "sections": [
                            {
                                "id": s.id,
                                "label": s.label,
                                "form_letter": s.form_letter,
                                "phrase_structure": s.phrase_structure,
                                "cadence_type": s.cadence_type,
                                "repeats_section_id": s.repeats_section_id,
                            }
                            for s in ir.sections
                        ],
                    },
                )
            )

        for sec in ir.sections:
            if sec.phrase_structure and any(
                k in sec.phrase_structure for k in ("period", "sentence")
            ):
                add_finding(
                    TheoryFinding(
                        id=f"find_phrase_{sec.id}",
                        category="form",
                        type="phrase_structure",
                        importance=0.80,
                        measure_range=(sec.start_measure, sec.end_measure),
                        time_range=(sec.start_sec, sec.end_sec),
                        recommended_visual_focus="melody_contour",
                        summary=(
                            f"{sec.label} ({sec.form_letter}) forms a {sec.phrase_structure}"
                            + (f" closing with a {sec.cadence_type} cadence." if sec.cadence_type else ".")
                        ),
                        evidence={
                            "section_id": sec.id,
                            "form_letter": sec.form_letter,
                            "phrase_structure": sec.phrase_structure,
                            "cadence_type": sec.cadence_type,
                        },
                    )
                )

        return PassResult(
            pass_id=self.id,
            findings_added=added,
            notes=[f"Form={'-'.join(full_letters)}"],
        )


# ---------------------------------------------------------------------------
# Melodic Motif & Sequence Detection
# ---------------------------------------------------------------------------


def _rhythm_ratios(notes: list[NoteEvent]) -> list[float]:
    if len(notes) < 2:
        return []
    iois = [
        max(0.05, notes[i + 1].start_sec - notes[i].start_sec)
        for i in range(len(notes) - 1)
    ]
    base = float(np.median(iois)) or 0.5
    return [round(x / base, 2) for x in iois]


def _rhythm_compatible(ra: list[float], rb: list[float], max_ratio: float = 1.55) -> bool:
    if len(ra) != len(rb):
        return False
    for a, b in zip(ra, rb, strict=True):
        hi = max(a, b, 1e-4)
        lo = max(min(a, b), 1e-4)
        if (hi / lo) > max_ratio:
            return False
    return True


def _match_motif_cells(
    iv_a: list[int],
    r_a: list[float],
    iv_b: list[int],
    r_b: list[float],
    transpose: int,
    bar_gap: int,
) -> Literal["exact", "transposed", "sequence", "inversion", "rhythmic_variation"] | None:
    rhythm_ok = _rhythm_compatible(r_a, r_b, max_ratio=1.55)

    # 1) Exact semitone interval match
    if iv_a == iv_b:
        if not rhythm_ok:
            return "rhythmic_variation" if transpose == 0 else None
        if transpose == 0:
            return "exact"
        return "sequence" if bar_gap <= 2 else "transposed"

    if not rhythm_ok:
        return None

    # 2) Diatonic / contour-preserving transposition (each interval same direction, within +/-1 semitone)
    if transpose != 0 and all(
        int(np.sign(a)) == int(np.sign(b)) and abs(a - b) <= 1
        for a, b in zip(iv_a, iv_b, strict=True)
    ):
        return "sequence" if bar_gap <= 2 else "transposed"

    # 3) Melodic inversion (exact opposite interval directions)
    if any(x != 0 for x in iv_a) and all(a == -b for a, b in zip(iv_a, iv_b, strict=True)):
        return "inversion"

    return None


class MotifPass:
    """Detects recurring melodic motifs, diatonic sequences, transpositions, and inversions."""

    id = "motif_detection"
    depends_on: tuple[str, ...] = ("melodic_contour",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        lead = next((t for t in ir.tracks if t.role != "drums" and t.notes), None)
        return lead is not None and len(lead.notes) >= 6

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        lead_track = next((t for t in ir.tracks if t.role != "drums" and t.notes), None)
        if lead_track is None:
            return PassResult(pass_id=self.id, skipped=True, reason="No pitched lead track")

        # Collapse simultaneous notes to monophonic top line
        ordered = sorted(lead_track.notes, key=lambda n: (n.start_sec, -n.midi))
        mel: list[NoteEvent] = []
        for n in ordered:
            if not mel or abs(n.start_sec - mel[-1].start_sec) > 0.03:
                mel.append(n)
        if len(mel) < 6:
            return PassResult(pass_id=self.id, skipped=True, reason="Too few melodic onsets")

        candidates: list[tuple[float, int, list[int], list[float], list[str], list[tuple[int, MotifOccurrence]]]] = []

        for length in (5, 4, 3):
            if len(mel) < length * 2:
                continue
            seen_starts: set[int] = set()
            for i in range(len(mel) - length + 1):
                if i in seen_starts:
                    continue
                win_a = mel[i : i + length]
                iv_a = [win_a[k + 1].midi - win_a[k].midi for k in range(length - 1)]
                # Skip trivial monotone cells (all 0 intervals) or huge rest gaps inside cell
                if all(d == 0 for d in iv_a):
                    continue
                if any(win_a[k + 1].start_sec - win_a[k].end_sec > 3.0 for k in range(length - 1)):
                    continue
                r_a = _rhythm_ratios(win_a)

                matches: list[tuple[int, MotifOccurrence]] = [
                    (
                        i,
                        MotifOccurrence(
                            measure_range=(win_a[0].measure, win_a[-1].measure),
                            start_sec=win_a[0].start_sec,
                            end_sec=win_a[-1].end_sec,
                            variation="exact",
                            transpose_semitones=0,
                        ),
                    )
                ]
                last_end_idx = i + length - 1
                last_end_measure = win_a[-1].measure

                j = i + length
                while j <= len(mel) - length:
                    win_b = mel[j : j + length]
                    if any(win_b[k + 1].start_sec - win_b[k].end_sec > 3.0 for k in range(length - 1)):
                        j += 1
                        continue
                    iv_b = [win_b[k + 1].midi - win_b[k].midi for k in range(length - 1)]
                    r_b = _rhythm_ratios(win_b)
                    transpose = win_b[0].midi - win_a[0].midi
                    bar_gap = max(0, win_b[0].measure - last_end_measure)
                    var = _match_motif_cells(iv_a, r_a, iv_b, r_b, transpose, bar_gap)
                    if var is not None and j > last_end_idx:
                        matches.append(
                            (
                                j,
                                MotifOccurrence(
                                    measure_range=(win_b[0].measure, win_b[-1].measure),
                                    start_sec=win_b[0].start_sec,
                                    end_sec=win_b[-1].end_sec,
                                    variation=var,
                                    transpose_semitones=transpose,
                                ),
                            )
                        )
                        last_end_idx = j + length - 1
                        last_end_measure = win_b[-1].measure
                        j += length
                    else:
                        j += 1

                if len(matches) >= 2:
                    # Prefer longer motifs with more distinct occurrences and melodic variety
                    unique_ivs = len(set(iv_a))
                    score = len(iv_a) * len(matches) + 0.5 * unique_ivs
                    candidates.append(
                        (score, length, iv_a, r_a, [n.pitch_name for n in win_a], matches)
                    )
                    for idx_m, _ in matches:
                        seen_starts.add(idx_m)

        # Greedily select up to 4 non-overlapping / non-subsumed motifs
        candidates.sort(key=lambda item: (-item[0], -item[1]))
        covered_indices: set[int] = set()
        motifs: list[MotifInfo] = []

        for _, length, iv_a, r_a, pitch_names, matches in candidates:
            if len(motifs) >= 4:
                break
            occ_indices = {idx for m_start, _ in matches for idx in range(m_start, m_start + length)}
            overlap_frac = len(occ_indices & covered_indices) / max(1, len(occ_indices))
            if overlap_frac > 0.5:
                continue
            covered_indices |= occ_indices
            m_id = f"motif_{len(motifs) + 1}"
            iv_str = ", ".join(f"{d:+d}" for d in iv_a)
            motifs.append(
                MotifInfo(
                    id=m_id,
                    label=f"Motif M{len(motifs) + 1} ({len(pitch_names)} notes: {iv_str})",
                    intervals=iv_a,
                    rhythm_ratios=r_a,
                    pitch_names=pitch_names,
                    occurrences=[occ for _, occ in matches],
                )
            )

        ir.motifs = motifs
        # Remove previous motif findings before adding fresh ones (idempotent)
        ir.theory_findings = [
            f for f in ir.theory_findings if f.type not in {"melodic_motif", "melodic_sequence"}
        ]

        added = 0
        for motif in motifs[:2]:
            variations = sorted({o.variation for o in motif.occurrences[1:]})
            bars_str = ", ".join(
                f"m.{o.measure_range[0]}" if o.measure_range[0] == o.measure_range[1] else f"m.{o.measure_range[0]}–{o.measure_range[1]}"
                for o in motif.occurrences[:4]
            )
            has_seq = "sequence" in variations
            f_type = "melodic_sequence" if has_seq else "melodic_motif"
            ir.theory_findings.append(
                TheoryFinding(
                    id=f"find_{motif.id}",
                    category="melody",
                    type=f_type,
                    importance=0.84 if has_seq else 0.78,
                    measure_range=(
                        motif.occurrences[0].measure_range[0],
                        motif.occurrences[-1].measure_range[1],
                    ),
                    time_range=(motif.occurrences[0].start_sec, motif.occurrences[-1].end_sec),
                    recommended_visual_focus="melody_contour",
                    summary=(
                        f"Recurring {motif.label} ({'–'.join(motif.pitch_names)}) appears "
                        f"{len(motif.occurrences)}× ({bars_str})"
                        + (f" with {', '.join(v.replace('_', ' ') for v in variations)}." if variations else ".")
                    ),
                    evidence={
                        "motif_id": motif.id,
                        "intervals": motif.intervals,
                        "pitch_names": motif.pitch_names,
                        "occurrence_count": len(motif.occurrences),
                        "variations": variations,
                    },
                )
            )
            added += 1

        return PassResult(
            pass_id=self.id,
            findings_added=added,
            notes=[f"Detected {len(motifs)} recurring melodic motif(s)"],
        )
