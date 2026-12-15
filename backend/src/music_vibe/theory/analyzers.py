"""Composable Pop & Jazz symbolic music theory analyzer passes."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from music_vibe.theory.ir import (
    ChordEvent,
    KeyInfo,
    MusicalIR,
    ProgressionInfo,
    TheoryFinding,
)
from music_vibe.theory.music_utils import PC_FLATS, PC_SHARPS, TONIC_TO_PC, midi_to_jianpu
from music_vibe.theory.registry import PassResult

if TYPE_CHECKING:
    from music_vibe.profiles.base import GenreProfile

MAJOR_NUMERALS: dict[int, str] = {
    0: "I",
    1: "bII",
    2: "II",
    3: "bIII",
    4: "III",
    5: "IV",
    6: "#IV",
    7: "V",
    8: "bVI",
    9: "VI",
    10: "bVII",
    11: "VII",
}

MINOR_NUMERALS: dict[int, str] = {
    0: "I",
    1: "bII",
    2: "II",
    3: "III",
    4: "#III",
    5: "IV",
    6: "#IV",
    7: "V",
    8: "VI",
    9: "#VI",
    10: "VII",
    11: "#VII",
}

CHORD_SYMBOL_RE = re.compile(r"^([A-G][#b]?)(.*?)(?:/([A-G][#b]?))?$")


def parse_chord_symbol(symbol: str) -> tuple[str, str, str | None]:
    """Parse a chord symbol like 'B7#11/D#' into (root, quality_key, bass)."""
    match = CHORD_SYMBOL_RE.match(symbol.strip())
    if not match:
        return "C", "maj", None
    root, suffix, bass = match.group(1), match.group(2) or "", match.group(3)
    s = suffix.strip()
    if s in {"", "maj", "M"}:
        qual = "maj"
    elif s in {"m", "min", "-"}:
        qual = "min"
    elif s in {"maj7", "Δ7", "M7"}:
        qual = "maj7"
    elif s in {"maj9", "Δ9", "M9"}:
        qual = "maj9"
    elif s in {"m7", "min7", "-7"}:
        qual = "min7"
    elif s in {"m9", "min9", "-9"}:
        qual = "min9"
    elif s in {"7", "dom7"}:
        qual = "dom7"
    elif s in {"13", "dom13"}:
        qual = "dom13"
    elif "#11" in s or "b5" in s and "m" not in s:
        qual = "dom7#11"
    elif "alt" in s:
        qual = "dom7alt"
    elif s in {"m7b5", "ø7", "ø"}:
        qual = "m7b5"
    elif s in {"dim7", "°7"}:
        qual = "dim7"
    elif s in {"dim", "°"}:
        qual = "dim"
    elif "add9" in s:
        qual = "maj_add9"
    elif "sus4" in s:
        qual = "sus4"
    elif "sus2" in s:
        qual = "sus2"
    elif s.startswith(("m", "-")):
        qual = "min"
    else:
        qual = "maj"
    return root, qual, bass


def _is_minor_quality(quality: str) -> bool:
    return quality in {"min", "min7", "min9", "m7b5", "dim", "dim7"}


def _is_dominant_quality(quality: str) -> bool:
    return quality in {"dom7", "dom13", "dom7#11", "dom7alt"}


def _quality_extension_suffix(quality: str) -> str:
    return {
        "maj": "",
        "min": "",
        "maj7": "maj7",
        "maj9": "maj9",
        "min7": "7",
        "min9": "9",
        "dom7": "7",
        "dom13": "13",
        "dom7#11": "7#11",
        "dom7alt": "7alt",
        "m7b5": "ø7",
        "dim": "°",
        "dim7": "°7",
        "maj_add9": "(add9)",
        "sus4": "sus4",
        "sus2": "sus2",
    }.get(quality, "")


QUALITY_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "maj7": (0, 4, 7, 11),
    "maj9": (0, 2, 4, 7, 11),
    "min7": (0, 3, 7, 10),
    "min9": (0, 2, 3, 7, 10),
    "dom7": (0, 4, 7, 10),
    "dom13": (0, 4, 7, 9, 10),
    "dom7#11": (0, 4, 6, 7, 10),
    "dom7alt": (0, 1, 3, 4, 8, 10),
    "m7b5": (0, 3, 6, 10),
    "dim7": (0, 3, 6, 9),
    "dim": (0, 3, 6),
    "maj_add9": (0, 2, 4, 7),
    "sus4": (0, 5, 7),
    "sus2": (0, 2, 7),
}

SEVENTH_QUALITIES = {"maj7", "maj9", "min7", "min9", "dom7", "dom13", "dom7#11", "dom7alt", "m7b5", "dim7"}

MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
# Natural + harmonic minor (raised 7th) so V and vii° count as diatonic in minor keys
MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10, 11)

TRIAD_FIGURES = {1: "⁶", 2: "⁶₄"}
SEVENTH_FIGURES = {1: "⁶₅", 2: "⁴₃", 3: "⁴₂"}


def inversion_from_bass(root: str, quality: str, bass: str | None) -> int | None:
    """0 = root position, 1/2/3 = 3rd/5th/7th in the bass, None = non-chord-tone (slash) bass."""
    if not bass or bass == root:
        return 0
    iv = (TONIC_TO_PC.get(bass, 0) - TONIC_TO_PC.get(root, 0)) % 12
    if iv not in QUALITY_INTERVALS.get(quality, (0, 4, 7)):
        return None
    if iv in {3, 4}:
        return 1
    if iv in {6, 7, 8}:
        return 2
    if iv in {9, 10, 11}:
        return 3
    return None


def _figure_suffix(quality: str, inversion: int | None) -> tuple[str, bool]:
    """Return (figured-bass suffix, replaces_plain_7) for an inverted chord."""
    if not inversion:
        return "", False
    if quality in SEVENTH_QUALITIES:
        return SEVENTH_FIGURES.get(inversion, ""), True
    return TRIAD_FIGURES.get(inversion, ""), False


def _roman_numeral_for_chord(chord: ChordEvent, tonic_pc: int, is_minor_key: bool) -> str:
    root_pc = TONIC_TO_PC.get(chord.root, 0)
    interval = (root_pc - tonic_pc) % 12
    base = (MINOR_NUMERALS if is_minor_key else MAJOR_NUMERALS)[interval]
    if _is_minor_quality(chord.quality):
        # Lowercase only the Roman letters, preserve leading flat/sharp accidental
        prefix = base[0] if base[0] in {"b", "#"} else ""
        letters = base[len(prefix) :].lower()
        base = f"{prefix}{letters}"
    ext = _quality_extension_suffix(chord.quality)
    figure, replaces_7 = _figure_suffix(chord.quality, chord.inversion)
    if replaces_7 and ext == "7":
        ext = ""
    return f"{base}{ext}{figure}"


def _key_of(chord: ChordEvent, ir: MusicalIR) -> tuple[int, bool, KeyInfo]:
    """Local key of a chord (its key_context region label), falling back to the global key."""
    key = ir.metadata.global_key
    if chord.key_context and " " in chord.key_context:
        tonic, mode = chord.key_context.split(" ", 1)
        if tonic in TONIC_TO_PC:
            key = KeyInfo(tonic=tonic, mode=mode)
    is_minor = key.mode.lower() in {"minor", "aeolian", "dorian"}
    return TONIC_TO_PC.get(key.tonic, 0), is_minor, key


def _chord_pcs(chord: ChordEvent) -> set[int]:
    root_pc = TONIC_TO_PC.get(chord.root, 0)
    return {(root_pc + iv) % 12 for iv in QUALITY_INTERVALS.get(chord.quality, (0, 4, 7))}


def _is_diatonic(chord: ChordEvent, tonic_pc: int, is_minor: bool) -> bool:
    scale = {(tonic_pc + iv) % 12 for iv in (MINOR_SCALE if is_minor else MAJOR_SCALE)}
    # Judge on the core chord (triad + 7th); colour extensions don't make a chord chromatic
    root_pc = TONIC_TO_PC.get(chord.root, 0)
    core = {(root_pc + iv) % 12 for iv in QUALITY_INTERVALS.get(chord.quality, (0, 4, 7)) if iv in {0, 3, 4, 6, 7, 8, 9, 10, 11}}
    return core <= scale


def _sync_continuations(ir: MusicalIR) -> None:
    """Bar-line continuation events mirror the analysis of the chord they re-state."""
    source: ChordEvent | None = None
    for c in ir.harmony:
        if not c.is_continuation:
            source = c
            continue
        if source is None:
            continue
        c.roman_numeral = source.roman_numeral
        c.function = source.function
        c.recommended_scale = source.recommended_scale
        c.jazz_tags = list(source.jazz_tags)
        c.secondary_target = source.secondary_target
        c.progression_id = source.progression_id
        c.progression_index = source.progression_index


def _base_roman(roman: str) -> str:
    """Strip extension digits/symbols to get core functional degree (e.g., 'ii9' -> 'ii', 'bII7#11' -> 'bII')."""
    m = re.match(r"^([#b]?[IiVv]+)", roman)
    return m.group(1) if m else roman


def _jazz_chord_scale(chord: ChordEvent, interval: int, is_minor_key: bool) -> str:
    root = chord.root
    q = chord.quality
    if q == "dom7#11":
        return f"{root} Lydian Dominant"
    if q == "dom7alt":
        return f"{root} Altered (Super-Locrian)"
    if q == "m7b5":
        return f"{root} Locrian #2"
    if q == "dim7":
        return f"{root} Whole-Half Diminished"
    if q in {"min7", "min9", "min"}:
        if interval == 2 and not is_minor_key:
            return f"{root} Dorian"
        if interval == 4 and not is_minor_key:
            return f"{root} Phrygian"
        if interval == 9 and not is_minor_key:
            return f"{root} Aeolian"
        return f"{root} Dorian"
    if _is_dominant_quality(q):
        return f"{root} Mixolydian"
    if q in {"maj7", "maj9", "maj", "maj_add9"}:
        if interval == 5 and not is_minor_key:
            return f"{root} Lydian"
        return f"{root} Ionian (Major)"
    return f"{root} Major"


class KeyModePass:
    """Anchors local key context per measure/chord and refreshes movable-do Jianpu degrees."""

    id = "key_mode"
    depends_on: tuple[str, ...] = ()

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return True

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        key = ir.metadata.global_key
        key_label = key.label
        for measure in ir.timeline.measures:
            measure.key = ir.key_for_measure(measure.number).label
        for chord in ir.harmony:
            chord.key_context = ir.key_for_measure(chord.measure).label
            # Sync root/quality/bass/inversion if the user overrode the chord symbol
            parsed_root, parsed_qual, parsed_bass = parse_chord_symbol(chord.symbol)
            chord.root = parsed_root
            chord.quality = parsed_qual
            chord.bass = parsed_bass or parsed_root
            chord.inversion = inversion_from_bass(parsed_root, parsed_qual, parsed_bass)
        for track in ir.tracks:
            for note in track.notes:
                # Jianpu headers are rendered in the global key, so degrees stay global-key relative
                note.jianpu = midi_to_jianpu(note.midi, key)
        notes = [f"Key anchored to {key_label}"]
        if len(ir.key_regions) > 1:
            notes.append("Key regions: " + ", ".join(
                f"m.{r.start_measure}-{r.end_measure} {r.label}" for r in ir.key_regions
            ))
        return PassResult(pass_id=self.id, notes=notes)


class KeyCenterModulationPass:
    """Reports key changes between local key regions, with a pivot chord when one exists."""

    id = "key_center_modulation"
    depends_on: tuple[str, ...] = ("key_mode",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return len(ir.key_regions) > 1

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        ir.theory_findings = [f for f in ir.theory_findings if not f.id.startswith("find_mod_")]
        added = 0
        events = ir.harmonic_events()
        for prev, nxt in zip(ir.key_regions, ir.key_regions[1:], strict=False):
            p_pc = TONIC_TO_PC.get(prev.tonic, 0)
            n_pc = TONIC_TO_PC.get(nxt.tonic, 0)
            shift = (n_pc - p_pc) % 12
            shift_txt = {1: "up a half step", 2: "up a whole step", 11: "down a half step", 10: "down a whole step",
                         5: "to the subdominant", 7: "to the dominant", 3: "up a minor third", 9: "down a minor third",
                         4: "up a major third", 8: "down a major third", 6: "by a tritone", 0: "to the parallel mode"}.get(shift, "")
            # Pivot: last chord before the boundary that is diatonic in both keys
            pivot = None
            before = [c for c in events if c.measure < nxt.start_measure][-2:]
            for c in reversed(before):
                if _is_diatonic(c, p_pc, prev.mode == "minor") and _is_diatonic(c, n_pc, nxt.mode == "minor"):
                    pivot = c
                    break
            summary = f"Key change from {prev.label} to {nxt.label} ({shift_txt}) at m.{nxt.start_measure}"
            if pivot is not None:
                old_rn = _roman_numeral_for_chord(pivot, p_pc, prev.mode == "minor")
                new_rn = _roman_numeral_for_chord(pivot, n_pc, nxt.mode == "minor")
                summary += f", pivoting on {pivot.symbol} ({old_rn} → {new_rn})."
            else:
                summary += " (direct modulation, no common pivot chord)."
            ir.theory_findings.append(
                TheoryFinding(
                    id=f"find_mod_{nxt.start_measure}",
                    category="harmony",
                    type="modulation",
                    importance=0.93,
                    measure_range=(max(prev.end_measure - 1, prev.start_measure), nxt.start_measure),
                    time_range=(
                        next((m.start_sec for m in ir.timeline.measures
                              if m.number == max(prev.end_measure - 1, prev.start_measure)), prev.start_sec),
                        next((m.end_sec for m in ir.timeline.measures if m.number == nxt.start_measure), nxt.end_sec),
                    ),
                    recommended_visual_focus="chord_voicing",
                    summary=summary,
                    evidence={
                        "from_key": prev.label,
                        "to_key": nxt.label,
                        "semitone_shift": shift,
                        "pivot_chord": pivot.symbol if pivot else None,
                        "confidence": nxt.confidence,
                    },
                )
            )
            added += 1
        return PassResult(pass_id=self.id, findings_added=added)


class FunctionalHarmonyPass:
    """Roman numerals (with inversions) in the local key, functions, secondary dominants, cadences."""

    id = "functional_harmony"
    depends_on: tuple[str, ...] = ("key_mode",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return len(ir.harmony) > 0

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        # Clear stale auto-generated findings from prior override runs
        ir.theory_findings = [
            f
            for f in ir.theory_findings
            if not f.id.startswith(
                ("find_cad_", "find_borrow_", "find_jazz_", "find_prog_", "find_mel_", "find_secdom_")
            )
        ]

        events = ir.harmonic_events()
        for chord in events:
            tonic_pc, is_minor, _ = _key_of(chord, ir)
            root_pc = TONIC_TO_PC.get(chord.root, 0)
            interval = (root_pc - tonic_pc) % 12
            chord.roman_numeral = _roman_numeral_for_chord(chord, tonic_pc, is_minor)
            chord.jazz_tags = []
            chord.secondary_target = None

            base = _base_roman(chord.roman_numeral)
            if base in {"I", "i"}:
                chord.function = "tonic"
            elif base in {"vi", "VI", "iii", "III"}:
                chord.function = "tonic_parallel"
            elif base in {"ii", "II", "IV", "iv"}:
                chord.function = "predominant" if base in {"ii", "II"} else "subdominant"
            elif base in {"V", "vii"}:
                chord.function = "dominant"
            elif base == "bII" and _is_dominant_quality(chord.quality):
                chord.function = "tritone_sub"
            else:
                chord.function = "chromatic_color"

            chord.recommended_scale = _jazz_chord_scale(chord, interval, is_minor)

        secdom_added = self._mark_secondary_dominants(ir, events)

        # Cadence detection over chord changes
        cadences_added = 0
        for i in range(len(events) - 1):
            c1, c2 = events[i], events[i + 1]
            if c1.secondary_target:
                continue
            b1, b2 = _base_roman(c1.roman_numeral), _base_roman(c2.roman_numeral)
            cad_type: str | None = None
            summary = ""
            if b1 == "V" and b2 in {"I", "i"}:
                cad_type = "authentic_cadence"
                summary = f"Authentic resolution {c1.symbol} ({c1.roman_numeral}) → {c2.symbol} ({c2.roman_numeral})."
            elif b1 == "V" and b2 in {"vi", "VI"}:
                cad_type = "deceptive_cadence"
                summary = f"Deceptive cadence {c1.symbol} ({c1.roman_numeral}) → {c2.symbol} ({c2.roman_numeral}) extends harmonic tension."
            elif b1 in {"IV", "iv"} and b2 in {"I", "i"} and i >= len(events) - 3:
                cad_type = "plagal_cadence"
                summary = f"Plagal resolution {c1.symbol} ({c1.roman_numeral}) → {c2.symbol} ({c2.roman_numeral})."

            if cad_type and cadences_added < 3:
                ir.theory_findings.append(
                    TheoryFinding(
                        id=f"find_cad_{c1.measure}_{c2.measure}",
                        category="harmony",
                        type=cad_type,
                        importance=0.78,
                        measure_range=(c1.measure, c2.measure),
                        time_range=(c1.start_sec, c2.end_sec),
                        recommended_visual_focus="chord_voicing",
                        summary=summary,
                        evidence={"chords": [c1.symbol, c2.symbol], "roman": [c1.roman_numeral, c2.roman_numeral]},
                    )
                )
                cadences_added += 1

        _sync_continuations(ir)
        return PassResult(pass_id=self.id, findings_added=cadences_added + secdom_added)

    @staticmethod
    def _mark_secondary_dominants(ir: MusicalIR, events: list[ChordEvent]) -> int:
        """Applied chords: chromatic V(7) a 5th above / vii°(7) a half step below a non-tonic diatonic target."""
        added = 0
        for i in range(len(events) - 1):
            cur, nxt = events[i], events[i + 1]
            tonic_pc, is_minor, _ = _key_of(cur, ir)
            r_cur = TONIC_TO_PC.get(cur.root, 0)
            r_nxt = TONIC_TO_PC.get(nxt.root, 0)
            target_iv = (r_nxt - tonic_pc) % 12
            if target_iv == 0 or not _is_diatonic(nxt, tonic_pc, is_minor):
                continue
            is_dom_shape = cur.quality in {"maj", "dom7", "dom13", "dom7#11", "dom7alt", "maj_add9"}
            is_lt_shape = cur.quality in {"dim", "dim7", "m7b5"}
            kind: str | None = None
            if is_dom_shape and (r_cur - r_nxt) % 12 == 7:
                # Chromatic (e.g. D7 in C) or a dominant 7th on a non-V degree (e.g. C7 -> F in C)
                if not _is_diatonic(cur, tonic_pc, is_minor) or (
                    _is_dominant_quality(cur.quality) and (r_cur - tonic_pc) % 12 != 7
                ):
                    kind = "V"
            elif is_lt_shape and (r_nxt - r_cur) % 12 == 1 and not _is_diatonic(cur, tonic_pc, is_minor):
                kind = "vii"
            if kind is None:
                continue

            target_rn = _base_roman(_roman_numeral_for_chord(nxt, tonic_pc, is_minor))
            if kind == "V":
                ext = _quality_extension_suffix(cur.quality) if _is_dominant_quality(cur.quality) else ""
                head = "V"
            else:
                ext = {"dim": "°", "dim7": "°7", "m7b5": "ø7"}[cur.quality]
                head = "vii"
            figure, replaces_7 = _figure_suffix(cur.quality, cur.inversion)
            if replaces_7 and ext.endswith("7"):
                ext = ext[:-1]
            cur.roman_numeral = f"{head}{ext}{figure}/{target_rn}"
            cur.function = "secondary_dominant" if kind == "V" else "secondary_leading_tone"
            cur.secondary_target = target_rn
            if kind == "V":
                cur.recommended_scale = f"{cur.root} Mixolydian b9 b13" if target_rn.islower() else f"{cur.root} Mixolydian"
            if added < 4:
                ir.theory_findings.append(
                    TheoryFinding(
                        id=f"find_secdom_{cur.measure}_{int(cur.beat)}",
                        category="harmony",
                        type="secondary_dominant",
                        importance=0.87,
                        measure_range=(cur.measure, nxt.measure),
                        time_range=(cur.start_sec, nxt.end_sec),
                        recommended_visual_focus="chord_voicing",
                        summary=(
                            f"Applied chord {cur.symbol} ({cur.roman_numeral}) tonicizes {nxt.symbol} "
                            f"({target_rn}) for a brief pull away from {_key_of(cur, ir)[2].label}."
                        ),
                        evidence={
                            "chords": [cur.symbol, nxt.symbol],
                            "roman": [cur.roman_numeral, target_rn],
                            "confidence": cur.confidence,
                        },
                    )
                )
                added += 1
        return added


class ModalInterchangePass:
    """Detects borrowed chords / modal interchange (signature modern Pop color)."""

    id = "modal_interchange"
    depends_on: tuple[str, ...] = ("functional_harmony",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return len(ir.harmony) > 0

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        added = 0

        for chord in ir.harmonic_events():
            if chord.secondary_target:
                continue  # applied chords are tonicizations, not modal borrowing
            _, is_minor, local_key = _key_of(chord, ir)
            is_minor = local_key.mode.lower() in {"minor", "aeolian"}
            base = _base_roman(chord.roman_numeral)
            borrowed_desc: str | None = None

            if not is_minor:
                if base == "iv":
                    borrowed_desc = (
                        f"Borrowed minor subdominant {chord.symbol} ({chord.roman_numeral}) from parallel "
                        f"{local_key.tonic} minor creates nostalgic, bittersweet pull."
                    )
                elif base == "bVI":
                    borrowed_desc = (
                        f"Modal interchange {chord.symbol} ({chord.roman_numeral}) borrowed from parallel minor lifts harmonic drama."
                    )
                elif base == "bVII":
                    borrowed_desc = (
                        f"Mixolydian/parallel-minor borrowed {chord.symbol} ({chord.roman_numeral}) adds rock/pop anthemic lift."
                    )
                elif base == "bIII":
                    borrowed_desc = (
                        f"Chromatic mediant {chord.symbol} ({chord.roman_numeral}) borrowed from parallel minor."
                    )
            else:
                if base == "IV" and not _is_minor_quality(chord.quality):
                    borrowed_desc = (
                        f"Dorian major subdominant {chord.symbol} ({chord.roman_numeral}) brightens the minor key."
                    )

            if borrowed_desc:
                chord.function = "modal_interchange"
                if added < 3:
                    ir.theory_findings.append(
                        TheoryFinding(
                            id=f"find_borrow_{chord.measure}",
                            category="harmony",
                            type="modal_interchange",
                            importance=0.9,
                            measure_range=(chord.measure, chord.measure),
                            time_range=(chord.start_sec, chord.end_sec),
                            recommended_visual_focus="chord_voicing",
                            summary=borrowed_desc,
                            evidence={"chord": chord.symbol, "roman": chord.roman_numeral},
                        )
                    )
                    added += 1

        _sync_continuations(ir)
        return PassResult(pass_id=self.id, findings_added=added)


class JazzHarmonyPass:
    """Detects Jazz ii-V-I chains, tritone substitutions, backdoor dominants, and secondary dominants."""

    id = "jazz_harmony"
    depends_on: tuple[str, ...] = ("functional_harmony",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return len(ir.harmony) >= 2

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        added = 0
        chords = ir.harmonic_events()
        if len(chords) < 2:
            return PassResult(pass_id=self.id, findings_added=0)

        # 1. Detect ii-V-I chains (local or global)
        for i in range(len(chords) - 2):
            c1, c2, c3 = chords[i], chords[i + 1], chords[i + 2]
            r1 = TONIC_TO_PC.get(c1.root, 0)
            r2 = TONIC_TO_PC.get(c2.root, 0)
            r3 = TONIC_TO_PC.get(c3.root, 0)

            # Descending fifth root motion: r1 -> r2 (-5/+7) -> r3 (-5/+7)
            if (r2 - r1) % 12 == 5 and (r3 - r2) % 12 == 5 and _is_minor_quality(c1.quality) and _is_dominant_quality(c2.quality):
                for c in (c1, c2, c3):
                    if "ii-V-I" not in c.jazz_tags:
                        c.jazz_tags.append("ii-V-I")
                if added < 4:
                    target_name = c3.symbol
                    ir.theory_findings.append(
                        TheoryFinding(
                            id=f"find_jazz_251_{c1.measure}",
                            category="harmony",
                            type="jazz_ii_v_i",
                            importance=0.91,
                            measure_range=(c1.measure, c3.measure),
                            time_range=(c1.start_sec, c3.end_sec),
                            recommended_visual_focus="chord_voicing",
                            summary=(
                                f"Classic Jazz ii–V–I progression: {c1.symbol} → {c2.symbol} → {target_name} "
                                f"with smooth 3rd-to-7th guide-tone voice leading."
                            ),
                            evidence={
                                "chords": [c1.symbol, c2.symbol, target_name],
                                "scales": [c1.recommended_scale, c2.recommended_scale, c3.recommended_scale],
                            },
                        )
                    )
                    added += 1

        # 2. Detect Tritone Substitutions (dominant resolving down a semitone OR global bII7 dominant)
        for i in range(len(chords)):
            cur = chords[i]
            nxt = chords[i + 1] if i + 1 < len(chords) else chords[0]
            tonic_pc, _, local_key = _key_of(cur, ir)
            r_cur = TONIC_TO_PC.get(cur.root, 0)
            r_nxt = TONIC_TO_PC.get(nxt.root, 0)
            is_local_sub = _is_dominant_quality(cur.quality) and (r_cur - r_nxt) % 12 == 1
            is_global_bii7 = _is_dominant_quality(cur.quality) and (r_cur - tonic_pc) % 12 == 1
            if is_local_sub or is_global_bii7:
                cur.function = "tritone_sub"
                if "tritone_sub" not in cur.jazz_tags:
                    cur.jazz_tags.append("tritone_sub")
                orig_v_pc = (r_cur + 6) % 12
                use_flats = local_key.tonic in {"F", "Bb", "Eb", "Ab", "Db", "Gb"}
                orig_v = (PC_FLATS if use_flats else PC_SHARPS)[orig_v_pc] + "7"
                target_root = nxt.root if is_local_sub else local_key.tonic
                target_sym = nxt.symbol if is_local_sub else local_key.label
                cur.recommended_scale = f"{cur.root} Lydian Dominant"
                if added < 6:
                    ir.theory_findings.append(
                        TheoryFinding(
                            id=f"find_jazz_tritone_{cur.measure}",
                            category="harmony",
                            type="tritone_substitution",
                            importance=0.95,
                            measure_range=(cur.measure, max(nxt.measure, cur.measure) if is_local_sub else cur.measure),
                            time_range=(cur.start_sec, cur.end_sec),
                            recommended_visual_focus="chord_voicing",
                            summary=(
                                f"Tritone substitution: {cur.symbol} replaces {orig_v}, creating a smooth chromatic bass "
                                f"pull {cur.root} → {target_root} while preserving the shared tritone guide tones."
                            ),
                            evidence={"chord": cur.symbol, "replaces": orig_v, "resolves_to": target_sym},
                        )
                    )
                    added += 1

            # 3. Backdoor dominant (bVII7 -> I)
            elif _is_dominant_quality(cur.quality) and (r_cur - tonic_pc) % 12 == 10 and (r_nxt - tonic_pc) % 12 == 0:
                if "backdoor_dominant" not in cur.jazz_tags:
                    cur.jazz_tags.append("backdoor_dominant")
                if added < 6:
                    ir.theory_findings.append(
                        TheoryFinding(
                            id=f"find_jazz_backdoor_{cur.measure}",
                            category="harmony",
                            type="backdoor_dominant",
                            importance=0.89,
                            measure_range=(cur.measure, max(nxt.measure, cur.measure)),
                            time_range=(cur.start_sec, cur.end_sec),
                            recommended_visual_focus="chord_voicing",
                            summary=f"Backdoor dominant {cur.symbol} (bVII7) resolves upward by whole step to {nxt.symbol}.",
                            evidence={"chords": [cur.symbol, nxt.symbol]},
                        )
                    )
                    added += 1

        _sync_continuations(ir)
        return PassResult(pass_id=self.id, findings_added=added)


class ProgressionPatternPass:
    """Recognizes recurring Pop loops and Jazz turnarounds across chord events."""

    id = "progression_pattern"
    depends_on: tuple[str, ...] = ("functional_harmony",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return len(ir.harmonic_events()) >= 3

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        ir.progressions = []
        added = 0
        events = ir.harmonic_events()

        for start in range(0, len(events), 4):
            chunk = events[start : start + 4]
            if len(chunk) < 2:
                continue
            romans = [c.roman_numeral or c.symbol for c in chunk]
            bases = [_base_roman(r) for r in romans]
            label = self._classify_pattern(bases, chunk, profile.id)
            prog_id = f"prog_{start // 4 + 1}"
            ir.progressions.append(
                ProgressionInfo(
                    id=prog_id,
                    label=label,
                    measure_range=(chunk[0].measure, chunk[-1].measure),
                    roman_sequence=romans,
                    chord_ids=[c.id for c in chunk],
                )
            )
            for idx, chord in enumerate(chunk):
                chord.progression_id = prog_id
                chord.progression_index = idx
            added += 1

        if added > 0:
            first = ir.progressions[0]
            first_chords = [c for c in events if c.progression_id == first.id]
            if first_chords:
                ir.theory_findings.append(
                    TheoryFinding(
                        id=f"find_prog_{first.id}",
                        category="harmony",
                        type="recognized_progression",
                        importance=0.86,
                        measure_range=first.measure_range,
                        time_range=(first_chords[0].start_sec, first_chords[-1].end_sec),
                        recommended_visual_focus="chord_voicing",
                        summary=f"Detected {first.label} ({' → '.join(first.roman_sequence)}).",
                        evidence={"roman_sequence": first.roman_sequence, "chords": [c.symbol for c in first_chords]},
                    )
                )
        _sync_continuations(ir)
        return PassResult(pass_id=self.id, findings_added=added)

    @staticmethod
    def _classify_pattern(bases: list[str], chunk: list[ChordEvent], profile_id: str) -> str:
        joined = "-".join(bases)
        tags = {tag for c in chunk for tag in c.jazz_tags}
        if "tritone_sub" in tags and "ii-V-I" in tags:
            return "Jazz ii–V–I with Tritone Sub"
        if "ii-V-I" in tags or joined.startswith("ii-V-I"):
            return "Jazz ii–V–I Turnaround"
        if bases[:4] == ["I", "vi", "ii", "V"]:
            return "Rhythm Changes Turnaround (I–vi–ii–V)"
        if bases[:4] == ["iii", "vi", "ii", "V"]:
            return "Extended Jazz Turnaround (iii–vi–ii–V)"
        if bases[:4] == ["I", "V", "vi", "IV"]:
            return "Pop Axis Loop (I–V–vi–IV)"
        if bases[:4] == ["vi", "IV", "I", "V"]:
            return "Pop Cycle (vi–IV–I–V)"
        if bases[:4] == ["I", "vi", "IV", "V"]:
            return "Classic 50s Progression (I–vi–IV–V)"
        if bases[:4] == ["IV", "V", "iii", "vi"]:
            return "Royal Road Progression (IV–V–iii–vi)"
        if "iv" in bases and ("IV" in bases or "I" in bases):
            return "Pop Borrowed Minor-Plagal Turn"
        if "bVI" in bases and "bVII" in bases:
            return "Aeolian Cadence (bVI–bVII–I)"
        return "Jazz Harmonic Phrase" if profile_id == "jazz" else "Harmonic Phrase"


class MelodicContourPass:
    """Tags melody notes as chord tones, guide tones, or color tensions and summarizes contour."""

    id = "melodic_contour"
    depends_on: tuple[str, ...] = ("functional_harmony",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return any(len(t.notes) > 0 for t in ir.tracks)

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        changes = sorted(ir.harmony, key=lambda c: c.start_sec)

        def chord_at(note_start: float, measure: int) -> ChordEvent | None:
            active = None
            for c in changes:
                if c.start_sec <= note_start + 1e-3:
                    active = c
                else:
                    break
            if active is None:
                active = next((c for c in changes if c.measure == measure), None)
            return active
        chord_tone_count = 0
        tension_count = 0
        total_notes = 0

        for track in ir.tracks:
            for note in track.notes:
                total_notes += 1
                chord = chord_at(note.start_sec, note.measure)
                if not chord:
                    continue
                root_pc = TONIC_TO_PC.get(chord.root, 0)
                interval = (note.midi - root_pc) % 12
                if interval in {3, 4, 10, 11}:
                    note.chord_relation = "guide_tone"
                    chord_tone_count += 1
                elif interval in {0, 7}:
                    note.chord_relation = "chord_tone"
                    chord_tone_count += 1
                elif interval in {2, 5, 6, 9}:
                    note.chord_relation = "color_tension"
                    tension_count += 1
                else:
                    note.chord_relation = "passing_tone"

        if total_notes >= 4:
            lead = ir.tracks[0].notes
            low_midi = min(n.midi for n in lead)
            high_midi = max(n.midi for n in lead)
            span_semis = high_midi - low_midi
            ct_pct = round(100.0 * chord_tone_count / max(total_notes, 1))
            ir.theory_findings.append(
                TheoryFinding(
                    id="find_mel_contour",
                    category="melody",
                    type="melodic_profile",
                    importance=0.72,
                    measure_range=(lead[0].measure, lead[-1].measure),
                    time_range=(lead[0].start_sec, lead[-1].end_sec),
                    recommended_visual_focus="melody_contour",
                    summary=(
                        f"Lead line spans {span_semis} semitones with {ct_pct}% chord/guide-tone targeting "
                        f"and {tension_count} color-tension accents."
                    ),
                    evidence={
                        "span_semitones": span_semis,
                        "chord_tone_pct": ct_pct,
                        "tension_notes": tension_count,
                    },
                )
            )
            return PassResult(pass_id=self.id, findings_added=1)
        return PassResult(pass_id=self.id, findings_added=0)


class NeoSoulVoicingPass:
    """Detects Neo-Soul / R&B extended 9th/13th voicings, stepwise descents, and gospel passing dominants."""

    id = "neosoul_voicing"
    depends_on: tuple[str, ...] = ("functional_harmony",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return len(ir.harmony) >= 2

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        added = 0
        chords = ir.harmonic_events()
        if len(chords) < 2:
            return PassResult(pass_id=self.id, findings_added=0)

        # 1. Lush extended color-chord density (maj9, min9, dom13, maj7, min7)
        extended = [
            c
            for c in chords
            if c.quality in {"maj9", "min9", "dom13", "maj7", "min7", "dom7#11"}
            or any(tok in c.symbol for tok in ("9", "11", "13", "maj7", "m7"))
        ]
        if len(extended) >= 2:
            pct = round(100.0 * len(extended) / max(len(chords), 1))
            sample_syms = ", ".join(dict.fromkeys(c.symbol for c in extended[:4]))
            ir.theory_findings.append(
                TheoryFinding(
                    id="find_neosoul_extensions",
                    category="harmony",
                    type="neosoul_extended_color",
                    importance=0.88,
                    measure_range=(extended[0].measure, extended[-1].measure),
                    time_range=(extended[0].start_sec, extended[-1].end_sec),
                    recommended_visual_focus="chord_voicing",
                    summary=(
                        f"Lush Neo-Soul harmonic palette ({pct}% extended voicings including {sample_syms}) "
                        f"anchors smooth inner-voice leading."
                    ),
                    evidence={
                        "extended_ratio_pct": pct,
                        "sample_chords": [c.symbol for c in extended[:4]],
                    },
                )
            )
            added += 1

        # 2. Stepwise Neo-Soul descent (e.g., IVmaj7 -> iii7 -> ii7 -> Imaj7 or V -> IV -> iii -> ii)
        for i in range(len(chords) - 2):
            c1, c2, c3 = chords[i], chords[i + 1], chords[i + 2]
            r1 = TONIC_TO_PC.get(c1.root, 0)
            r2 = TONIC_TO_PC.get(c2.root, 0)
            r3 = TONIC_TO_PC.get(c3.root, 0)
            step1 = (r1 - r2) % 12
            step2 = (r2 - r3) % 12
            if step1 in {1, 2} and step2 in {1, 2}:
                ir.theory_findings.append(
                    TheoryFinding(
                        id=f"find_neosoul_walkdown_{c1.measure}",
                        category="harmony",
                        type="neosoul_stepwise_walkdown",
                        importance=0.91,
                        measure_range=(c1.measure, c3.measure),
                        time_range=(c1.start_sec, c3.end_sec),
                        recommended_visual_focus="chord_voicing",
                        summary=(
                            f"Signature Neo-Soul stepwise walk-down: {c1.symbol} → {c2.symbol} → {c3.symbol} "
                            f"glides smoothly through parallel seventh/ninth voicings."
                        ),
                        evidence={"chords": [c1.symbol, c2.symbol, c3.symbol]},
                    )
                )
                added += 1
                break

        return PassResult(pass_id=self.id, findings_added=added)


class ArrangementPass:
    """Analyzes per-section instrumentation, entries/dropouts, energy arc, and register spacing."""

    id = "arrangement"
    depends_on: tuple[str, ...] = ("key_mode",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return bool(ir.arrangement.sections) or (
            any(len(t.notes) > 0 for t in ir.tracks) and bool(ir.sections or ir.timeline.measures)
        )

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        if not ir.arrangement.sections and any(len(t.notes) > 0 for t in ir.tracks):
            from music_vibe.mir.arrangement import extract_arrangement_from_tracks

            ir.arrangement = extract_arrangement_from_tracks(
                ir.tracks, ir.sections, ir.timeline.measures
            )

        arr = ir.arrangement
        if not arr.sections:
            return PassResult(pass_id=self.id, skipped=True, reason="No arrangement sections")

        existing_ids = {f.id for f in ir.theory_findings}
        added = 0

        def add_finding(finding: TheoryFinding) -> None:
            nonlocal added
            if finding.id not in existing_ids:
                ir.theory_findings.append(finding)
                existing_ids.add(finding.id)
                added += 1

        # 1) Section entries, breakdowns, and climax
        for idx, sec in enumerate(arr.sections):
            prev = arr.sections[idx - 1] if idx > 0 else None

            if sec.entered_layers:
                joined = ", ".join(sec.entered_layers)
                delta = round(sec.density_score - (prev.density_score if prev else 0.0), 2)
                add_finding(
                    TheoryFinding(
                        id=f"find_arr_entry_{sec.section_id}",
                        category="arrangement",
                        type="instrument_entry",
                        importance=0.84 if len(sec.entered_layers) >= 2 else 0.76,
                        measure_range=sec.measure_range,
                        time_range=sec.time_range,
                        recommended_visual_focus="instrument_spotlight",
                        summary=(
                            f"{sec.section_label} builds texture as {joined} "
                            f"{'enter' if len(sec.entered_layers) > 1 else 'enters'} "
                            f"(active: {', '.join(sec.active_layers)}; density {sec.density_score:.2f}"
                            + (f", {delta:+.2f}" if prev else "")
                            + ")."
                        ),
                        evidence={
                            "section_label": sec.section_label,
                            "entered_layers": sec.entered_layers,
                            "active_layers": sec.active_layers,
                            "density_score": sec.density_score,
                            "texture": sec.texture,
                        },
                    )
                )

            if sec.texture == "breakdown" or len(sec.exited_layers) >= 2:
                dropped = ", ".join(sec.exited_layers) if sec.exited_layers else "multiple layers"
                remaining = ", ".join(sec.active_layers) if sec.active_layers else "minimal backing"
                add_finding(
                    TheoryFinding(
                        id=f"find_arr_breakdown_{sec.section_id}",
                        category="arrangement",
                        type="texture_breakdown",
                        importance=0.86,
                        measure_range=sec.measure_range,
                        time_range=sec.time_range,
                        recommended_visual_focus="instrument_spotlight",
                        summary=(
                            f"{sec.section_label} creates dynamic contrast by pulling out {dropped}, "
                            f"leaving {remaining} (density {sec.density_score:.2f})."
                        ),
                        evidence={
                            "section_label": sec.section_label,
                            "exited_layers": sec.exited_layers,
                            "active_layers": sec.active_layers,
                            "density_score": sec.density_score,
                        },
                    )
                )

            if sec.texture == "climax":
                add_finding(
                    TheoryFinding(
                        id=f"find_arr_climax_{sec.section_id}",
                        category="arrangement",
                        type="arrangement_climax",
                        importance=0.88,
                        measure_range=sec.measure_range,
                        time_range=sec.time_range,
                        recommended_visual_focus="instrument_spotlight",
                        summary=(
                            f"{sec.section_label} reaches the arrangement peak (density {sec.density_score:.2f}) "
                            f"with full instrumentation: {', '.join(sec.active_layers)}."
                        ),
                        evidence={
                            "section_label": sec.section_label,
                            "active_layers": sec.active_layers,
                            "density_score": sec.density_score,
                            "energy_arc": arr.energy_arc,
                        },
                    )
                )

        # 2) Accompaniment pattern-role shift across sections (e.g. pad_sustained -> block_comping)
        comp_roles = {"piano", "guitar", "harmony", "other", "bass"}
        role_history: dict[str, tuple[str, str]] = {}  # role -> (section_label, pattern_role)
        for sec in arr.sections:
            for ly in sec.layers:
                if not ly.active or ly.role not in comp_roles or not ly.pattern_role:
                    continue
                prev_pat = role_history.get(ly.role)
                if prev_pat and prev_pat[1] != ly.pattern_role:
                    add_finding(
                        TheoryFinding(
                            id=f"find_arr_pattern_{ly.role}_{sec.section_id}",
                            category="arrangement",
                            type="comping_pattern_shift",
                            importance=0.74,
                            measure_range=sec.measure_range,
                            time_range=sec.time_range,
                            recommended_visual_focus="instrument_spotlight",
                            summary=(
                                f"{ly.instrument.replace('_', ' ').title()} shifts accompaniment texture from "
                                f"{prev_pat[1].replace('_', ' ')} ({prev_pat[0]}) to "
                                f"{ly.pattern_role.replace('_', ' ')} in {sec.section_label}."
                            ),
                            evidence={
                                "role": ly.role,
                                "instrument": ly.instrument,
                                "from_pattern": prev_pat[1],
                                "to_pattern": ly.pattern_role,
                                "from_section": prev_pat[0],
                                "to_section": sec.section_label,
                            },
                        )
                    )
                    role_history[ly.role] = (sec.section_label, ly.pattern_role)
                    break
                role_history[ly.role] = (sec.section_label, ly.pattern_role)

        # 3) Register stratification overview when >= 2 pitched layers have pitch ranges or centroids
        pitched_overall = [
            ly
            for ly in arr.layers_overall
            if ly.active and ly.role != "drums" and (ly.register_low or ly.spectral_centroid_hz)
        ]
        if len(pitched_overall) >= 2:
            span_parts: list[str] = []
            for ly in pitched_overall[:4]:
                if ly.register_low and ly.register_high:
                    span_parts.append(f"{ly.role} ({ly.register_low}–{ly.register_high})")
                elif ly.spectral_centroid_hz:
                    span_parts.append(f"{ly.role} (~{round(ly.spectral_centroid_hz)} Hz)")
            if span_parts:
                first_s, last_s = arr.sections[0], arr.sections[-1]
                add_finding(
                    TheoryFinding(
                        id="find_arr_register_spread",
                        category="arrangement",
                        type="register_stratification",
                        importance=0.70,
                        measure_range=(first_s.measure_range[0], last_s.measure_range[1]),
                        time_range=(first_s.time_range[0], last_s.time_range[1]),
                        recommended_visual_focus="instrument_spotlight",
                        summary="Arrangement register layout: " + ", ".join(span_parts) + ".",
                        evidence={
                            "source": arr.source,
                            "layers": [
                                {
                                    "role": ly.role,
                                    "register_low": ly.register_low,
                                    "register_high": ly.register_high,
                                    "spectral_centroid_hz": ly.spectral_centroid_hz,
                                    "pattern_role": ly.pattern_role,
                                }
                                for ly in pitched_overall
                            ],
                        },
                    )
                )

        return PassResult(
            pass_id=self.id,
            findings_added=added,
            notes=[f"Arrangement source={arr.source}, roles={','.join(arr.detected_roles)}"],
        )
