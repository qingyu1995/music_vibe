"""Shared bar-grid helpers for notation renderers (meter, pickup bar 0, several chords per bar)."""

from __future__ import annotations

from music_vibe.theory.ir import ChordEvent, MusicalIR


def beats_per_bar(ir: MusicalIR) -> int:
    if ir.timeline.measures:
        return max(1, ir.timeline.beats_per_bar)
    try:
        return max(1, int(str(ir.metadata.time_signature).split("/")[0]))
    except (ValueError, IndexError):
        return 4


def bar_numbers(ir: MusicalIR, *, extra_max: int = 0) -> list[int]:
    """Measure numbers to render, in order (includes a pickup bar 0 when present)."""
    numbers = [m.number for m in ir.timeline.measures]
    top = max(
        max(numbers, default=0),
        max((c.measure for c in ir.harmony), default=0),
        extra_max,
        1,
    )
    first = min(numbers, default=1)
    return list(range(first, top + 1))


def is_pickup_bar(ir: MusicalIR, number: int) -> bool:
    return any(m.number == number and m.is_pickup for m in ir.timeline.measures)


def bar_length_beats(ir: MusicalIR, number: int) -> int:
    """Beats in a bar: full meter, or the pickup length for an anacrusis bar."""
    bpb = beats_per_bar(ir)
    if is_pickup_bar(ir, number):
        return max(1, min(bpb, ir.timeline.pickup_beats or bpb))
    return bpb


def bar_first_beat(ir: MusicalIR, number: int) -> float:
    """Metrical beat number of the first beat in the bar (a 1-beat pickup in 4/4 starts on beat 4)."""
    if is_pickup_bar(ir, number):
        return float(beats_per_bar(ir) - bar_length_beats(ir, number) + 1)
    return 1.0


def chords_by_bar(ir: MusicalIR) -> dict[int, list[ChordEvent]]:
    out: dict[int, list[ChordEvent]] = {}
    for c in ir.harmony:
        out.setdefault(c.measure, []).append(c)
    for lst in out.values():
        lst.sort(key=lambda c: c.beat)
    return out


def chord_label(chords: list[ChordEvent]) -> str:
    """Compact per-bar chord label, e.g. 'C  G/B' for two chords in one bar."""
    return "  ".join(c.symbol for c in chords)


def roman_label(chords: list[ChordEvent]) -> str:
    return "  ".join(c.roman_numeral for c in chords if c.roman_numeral)
