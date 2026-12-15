"""Enriched MusicXML and multi-track MIDI exporter built directly from Canonical IR."""

from __future__ import annotations

import tempfile
from fractions import Fraction
from pathlib import Path

import music21

from music_vibe.notation.bars import (
    bar_first_beat,
    bar_length_beats,
    bar_numbers,
    beats_per_bar,
    chords_by_bar,
    is_pickup_bar,
)
from music_vibe.theory.ir import ChordEvent, MusicalIR, NoteEvent
from music_vibe.theory.music_utils import TONIC_TO_PC

VALID_DURATIONS: tuple[Fraction, ...] = (
    Fraction(1, 4),
    Fraction(1, 2),
    Fraction(3, 4),
    Fraction(1, 1),
    Fraction(3, 2),
    Fraction(2, 1),
    Fraction(3, 1),
    Fraction(4, 1),
)


def _snap_duration(beats: float, remaining: Fraction) -> Fraction:
    capped = min(max(beats, 0.25), float(remaining))
    best = min(VALID_DURATIONS, key=lambda d: abs(float(d) - capped))
    if best > remaining:
        for d in reversed(VALID_DURATIONS):
            if d <= remaining:
                return d
        return remaining
    return best


def _sanitize_chord_for_music21(symbol: str) -> str:
    """Convert Jazz/Pop symbols into music21-safe harmony notation (e.g. Bb -> B-, #11 -> #11)."""
    s = symbol.strip()
    if len(s) >= 2 and s[1] == "b":
        s = s[0] + "-" + s[2:]
    if "/" in s:
        left, right = s.split("/", 1)
        if len(right) >= 2 and right[1] == "b":
            right = right[0] + "-" + right[2:]
        s = f"{left}/{right}"
    s = s.replace("Δ", "maj").replace("ø", "m7b5")
    return s


def _build_chord_symbol(chord: ChordEvent) -> music21.harmony.ChordSymbol | None:
    candidate = _sanitize_chord_for_music21(chord.symbol)
    try:
        return music21.harmony.ChordSymbol(candidate)
    except Exception:  # noqa: BLE001
        fallback = _sanitize_chord_for_music21(chord.root + ("m" if "min" in chord.quality else ""))
        try:
            return music21.harmony.ChordSymbol(fallback)
        except Exception:  # noqa: BLE001
            return None


def build_enriched_score(
    ir: MusicalIR,
    *,
    include_roman: bool = True,
    include_chords_part: bool = False,
) -> music21.stream.Score:
    """Build a measure-aligned music21 Score with chords, rehearsal marks, meter and pickup bars."""
    score = music21.stream.Score()
    score.insert(0, music21.metadata.Metadata(title=ir.metadata.title))

    lead_part = music21.stream.Part(id="Lead")
    lead_part.partName = "Lead"

    chord_map = chords_by_bar(ir)
    section_starts = {s.start_measure: s.label for s in ir.sections}
    bpb = beats_per_bar(ir)
    time_sig = f"{bpb}/4"

    notes_by_bar: dict[int, list[NoteEvent]] = {}
    lead_notes = ir.tracks[0].notes if ir.tracks else []
    for n in lead_notes:
        notes_by_bar.setdefault(n.measure, []).append(n)

    numbers = bar_numbers(ir, extra_max=max((n.measure for n in lead_notes), default=0))

    for b_idx, bar_num in enumerate(numbers):
        m = music21.stream.Measure(number=bar_num)
        bar_len = Fraction(bar_length_beats(ir, bar_num), 1)
        first_beat = bar_first_beat(ir, bar_num)
        if b_idx == 0:
            m.insert(0, music21.clef.TrebleClef())
            try:
                tonic_m21 = ir.metadata.global_key.tonic.replace("b", "-")
                m.insert(0, music21.key.Key(tonic_m21, ir.metadata.global_key.mode))
            except Exception:  # noqa: BLE001
                m.insert(0, music21.key.Key("C", "major"))
            m.insert(0, music21.meter.TimeSignature(time_sig))
            m.insert(0, music21.tempo.MetronomeMark(number=round(ir.metadata.bpm_global)))
        if is_pickup_bar(ir, bar_num):
            m.paddingLeft = float(bpb) - float(bar_len)

        if bar_num in section_starts:
            m.insert(0, music21.expressions.RehearsalMark(section_starts[bar_num]))

        bar_chords = chord_map.get(bar_num, [])
        chord_offsets: list[tuple[Fraction, ChordEvent]] = []
        for chord_ev in bar_chords:
            c_off = Fraction(round(max(0.0, chord_ev.beat - first_beat) * 4), 4)
            if c_off >= bar_len:
                continue
            chord_offsets.append((c_off, chord_ev))
            # Held chords are re-printed once per bar, as on a lead sheet
            cs = _build_chord_symbol(chord_ev)
            if cs is not None:
                m.insert(c_off, cs)

        bar_notes = sorted(notes_by_bar.get(bar_num, []), key=lambda x: x.beat)
        cursor = Fraction(0, 1)
        placed: list[tuple[Fraction, Fraction, music21.note.GeneralNote]] = []

        for ne in bar_notes:
            offset = Fraction(round(max(0.0, ne.beat - first_beat) * 4), 4)
            if offset >= bar_len:
                continue
            if offset > cursor:
                placed.extend(_rest_fill(cursor, offset))
                cursor = offset
            elif offset < cursor:
                offset = cursor
            rem = bar_len - cursor
            if rem <= 0:
                break
            dur = _snap_duration(ne.duration_beats, rem)
            m21_n = music21.note.Note(ne.midi)
            m21_n.quarterLength = dur
            placed.append((cursor, dur, m21_n))
            cursor += dur
        if cursor < bar_len:
            placed.extend(_rest_fill(cursor, bar_len))

        if include_roman:
            # Attach each chord's Roman numeral to the note/rest sounding where that chord starts
            labels: dict[int, list[str]] = {}
            for c_off, chord_ev in chord_offsets:
                if not chord_ev.roman_numeral or chord_ev.is_continuation:
                    continue
                for e_idx, (e_off, e_dur, _) in enumerate(placed):
                    if e_off <= c_off < e_off + e_dur:
                        labels.setdefault(e_idx, []).append(chord_ev.roman_numeral)
                        break
            for e_idx, romans in labels.items():
                placed[e_idx][2].addLyric(" ".join(romans))

        for e_off, _, elem in placed:
            m.insert(e_off, elem)

        lead_part.append(m)

    score.insert(0, lead_part)

    # Optional chord accompaniment track for MIDI playback export
    if include_chords_part and ir.harmony:
        chord_part = music21.stream.Part(id="Harmony")
        chord_part.partName = "Harmony"
        for b_idx, bar_num in enumerate(numbers):
            m = music21.stream.Measure(number=bar_num)
            bar_len = Fraction(bar_length_beats(ir, bar_num), 1)
            first_beat = bar_first_beat(ir, bar_num)
            if b_idx == 0:
                m.insert(0, music21.meter.TimeSignature(time_sig))
            if is_pickup_bar(ir, bar_num):
                m.paddingLeft = float(bpb) - float(bar_len)
            offs = sorted(
                {
                    Fraction(round(max(0.0, c.beat - first_beat) * 4), 4): c
                    for c in chord_map.get(bar_num, [])
                }.items()
            )
            offs = [(o, c) for o, c in offs if o < bar_len]
            if not offs or offs[0][0] > 0:
                r = music21.note.Rest()
                r.quarterLength = offs[0][0] if offs else bar_len
                m.insert(0, r)
            for i, (o, cev) in enumerate(offs):
                nxt = offs[i + 1][0] if i + 1 < len(offs) else bar_len
                pcs = cev.pitch_classes or [cev.root]
                midis = [48 + TONIC_TO_PC.get(pc, 0) for pc in pcs[:4]]
                c_obj = music21.chord.Chord(midis)
                c_obj.quarterLength = nxt - o
                m.insert(o, c_obj)
            chord_part.append(m)
        score.insert(0, chord_part)

    return score


def _rest_fill(start: Fraction, end: Fraction) -> list[tuple[Fraction, Fraction, music21.note.GeneralNote]]:
    out: list[tuple[Fraction, Fraction, music21.note.GeneralNote]] = []
    cursor = start
    while cursor < end:
        rem = end - cursor
        dur = _snap_duration(float(rem), rem)
        r = music21.note.Rest()
        r.quarterLength = dur
        out.append((cursor, dur, r))
        cursor += dur
    return out


def export_musicxml_bytes(ir: MusicalIR, *, include_roman: bool = True) -> bytes:
    score = build_enriched_score(ir, include_roman=include_roman, include_chords_part=False)
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "score.musicxml"
        score.write("musicxml", fp=str(out_path))
        return out_path.read_bytes()


def export_midi_bytes(ir: MusicalIR) -> bytes:
    score = build_enriched_score(ir, include_roman=False, include_chords_part=True)
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "score.mid"
        score.write("midi", fp=str(out_path))
        return out_path.read_bytes()
