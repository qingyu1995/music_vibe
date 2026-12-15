"""First-class symbolic MusicXML / MXL / MIDI ingestion into Canonical Musical IR.

Supports:
* Standalone symbolic scores (`.musicxml`, `.xml`, `.mxl`, `.mid`, `.midi`) — including
  multi-instrument MusicXML/MIDI exported from MuScriptor (https://muscriptor.kyutai.org)
  or notation software (MuseScore, Sibelius, Dorico, DAWs).
* Hybrid symbolic + audio projects, where symbolic notes supply exact timeline, meter,
  polyphonic tracks, harmony, inversions, and local key regions while optional paired
  audio enriches vocal acoustics (vibrato, pitch accuracy, dynamics).
"""

from __future__ import annotations

import gc
import json
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import music21
import numpy as np

from music_vibe.mir.chords import (
    FLAT_KEY_TONICS,
    _inversion_for_bass,
    _refine_key_with_cadences,
    _spell_pc,
    decode_chords_and_keys_from_beat_chroma,
    estimate_global_key_from_chroma,
)
from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.analyzers import QUALITY_INTERVALS, parse_chord_symbol
from music_vibe.theory.ir import (
    BeatEvent,
    ChordEvent,
    FeelInfo,
    KeyInfo,
    KeyRegion,
    MeasureInfo,
    MusicalIR,
    NoteEvent,
    SectionInfo,
    Timeline,
    TrackMetadata,
    TrackNotes,
    VocalAnalysis,
)
from music_vibe.theory.music_utils import (
    TONIC_TO_PC,
    midi_to_guitar_tab,
    midi_to_jianpu,
    midi_to_pitch_name,
)

logger = logging.getLogger(__name__)

SYMBOLIC_EXTENSIONS: frozenset[str] = frozenset({".musicxml", ".xml", ".mxl", ".mid", ".midi"})

TrackRole = Literal["melody", "vocal", "guitar", "piano", "bass", "harmony", "solo", "drums"]
ProgressCallback = Callable[[str, float, str], None]

_ROLE_ORDER: dict[str, int] = {
    "vocal": 0,
    "melody": 1,
    "solo": 2,
    "piano": 3,
    "guitar": 4,
    "harmony": 5,
    "bass": 6,
    "drums": 7,
}

# Harmonic weight by track role when pooling symbolic notes into beat chroma.
# Accompaniment parts drive chord identity; melody/vocal notes get lower weight so
# non-chord passing tones don't corrupt harmony templates.
_HARMONY_ROLE_WEIGHT: dict[str, float] = {
    "piano": 1.25,
    "guitar": 1.20,
    "harmony": 1.20,
    "bass": 1.00,
    "melody": 0.65,
    "vocal": 0.60,
    "solo": 0.65,
    "drums": 0.0,
}


def is_symbolic_file(path: Path | str | None) -> bool:
    """Return True when `path` has a supported MusicXML or MIDI extension."""
    if not path:
        return False
    return Path(path).suffix.lower() in SYMBOLIC_EXTENSIONS


# ---------------------------------------------------------------------------
# Piecewise tempo map (quarterLength -> seconds)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _TempoSegment:
    start_ql: float
    start_sec: float
    bpm: float  # quarter-notes per minute


class _TempoMap:
    """Convert score quarterLength offsets into exact seconds across tempo changes."""

    def __init__(self, marks: list[tuple[float, float]], default_bpm: float = 120.0) -> None:
        cleaned = sorted(
            [(max(0.0, float(ql)), float(bpm)) for ql, bpm in marks if bpm and bpm > 0],
            key=lambda x: x[0],
        )
        # Deduplicate marks at the same offset (keep latest)
        dedup: list[tuple[float, float]] = []
        for ql, bpm in cleaned:
            if dedup and abs(dedup[-1][0] - ql) < 1e-6:
                dedup[-1] = (ql, bpm)
            else:
                dedup.append((ql, bpm))
        if not dedup or dedup[0][0] > 1e-6:
            first_bpm = dedup[0][1] if dedup else default_bpm
            dedup.insert(0, (0.0, first_bpm))

        segs: list[_TempoSegment] = []
        cur_sec = 0.0
        for idx, (ql, bpm) in enumerate(dedup):
            if idx > 0:
                prev = segs[-1]
                cur_sec = prev.start_sec + (ql - prev.start_ql) * (60.0 / prev.bpm)
            segs.append(_TempoSegment(start_ql=ql, start_sec=cur_sec, bpm=bpm))
        self.segments = segs

    @property
    def global_bpm(self) -> float:
        return round(self.segments[0].bpm, 2)

    def ql_to_sec(self, ql: float) -> float:
        ql = max(0.0, float(ql))
        seg = self.segments[0]
        for candidate in self.segments:
            if candidate.start_ql <= ql + 1e-9:
                seg = candidate
            else:
                break
        return seg.start_sec + (ql - seg.start_ql) * (60.0 / seg.bpm)


@dataclass(frozen=True)
class _MeasureSpan:
    number: int
    start_ql: float
    end_ql: float
    time_signature: str
    beats_in_bar: int
    is_pickup: bool


def _extract_tempo_map(score: music21.stream.Score, default_bpm: float = 120.0) -> _TempoMap:
    marks: list[tuple[float, float]] = []
    for mm in score.flatten().getElementsByClass(music21.tempo.MetronomeMark):
        try:
            q_bpm = mm.getQuarterBPM()
        except Exception:  # noqa: BLE001
            q_bpm = mm.number
        if q_bpm and math.isfinite(float(q_bpm)) and 20.0 <= float(q_bpm) <= 360.0:
            marks.append((float(mm.offset), float(q_bpm)))
    return _TempoMap(marks, default_bpm=default_bpm)


def _normalize_score(raw: music21.stream.Stream) -> music21.stream.Score:
    if isinstance(raw, music21.stream.Score) and len(raw.parts) > 0:
        score = raw
    else:
        score = music21.stream.Score()
        part = raw if isinstance(raw, music21.stream.Part) else music21.stream.Part(raw.elements)
        score.insert(0, part)

    # Ensure every part has Measure containers (raw MIDI streams sometimes omit them)
    needs_measures = any(
        len(list(p.getElementsByClass(music21.stream.Measure))) == 0 for p in score.parts
    )
    if needs_measures:
        try:
            made = score.makeMeasures(inPlace=False)
            if isinstance(made, music21.stream.Score) and len(made.parts) > 0:
                score = made
        except Exception as exc:  # noqa: BLE001
            logger.debug("makeMeasures fallback skipped: %s", exc)
    return score


def _build_symbolic_timeline(
    score: music21.stream.Score,
    tempo_map: _TempoMap,
) -> tuple[Timeline, list[_MeasureSpan], str]:
    """Extract exact measure grid, pickup bar, beats, and time signature from a parsed score."""
    ref_part = max(
        score.parts,
        key=lambda p: (
            len(list(p.getElementsByClass(music21.stream.Measure))),
            float(p.highestTime),
        ),
    )
    raw_measures = list(ref_part.getElementsByClass(music21.stream.Measure))
    ts_marks = list(score.flatten().getElementsByClass(music21.meter.TimeSignature))
    has_explicit_ts = len(ts_marks) > 0

    primary_ts = ts_marks[0] if ts_marks else music21.meter.TimeSignature("4/4")
    primary_ts_str = primary_ts.ratioString or "4/4"
    primary_bar_ql = max(1.0, float(primary_ts.barDuration.quarterLength))
    beats_per_bar = max(1, min(12, round(primary_bar_ql)))

    spans: list[_MeasureSpan] = []
    if raw_measures:
        cur_ts = primary_ts
        cur_ts_str = primary_ts_str
        cur_bar_ql = primary_bar_ql
        # Detect pickup on the first measure
        first_m = raw_measures[0]
        first_dur = max(0.0, float(first_m.duration.quarterLength))
        first_pad = float(getattr(first_m, "paddingLeft", 0.0) or 0.0)
        first_is_pickup = (
            len(raw_measures) >= 2
            and (
                first_m.number == 0
                or first_pad > 0.05
                or (0.05 < first_dur < cur_bar_ql - 0.05)
            )
        )
        next_num = 0 if first_is_pickup else 1
        for idx, m in enumerate(raw_measures):
            m_ts = m.timeSignature
            if m_ts is not None:
                cur_ts = m_ts
                cur_ts_str = cur_ts.ratioString or cur_ts_str
                cur_bar_ql = max(1.0, float(cur_ts.barDuration.quarterLength))
            start_ql = float(m.offset)
            dur_ql = float(m.duration.quarterLength)
            if dur_ql <= 1e-6:
                if idx + 1 < len(raw_measures):
                    dur_ql = max(0.25, float(raw_measures[idx + 1].offset) - start_ql)
                else:
                    dur_ql = cur_bar_ql
            is_pickup = idx == 0 and first_is_pickup
            end_ql = start_ql + dur_ql
            b_count = max(1, min(12, round(dur_ql)))
            spans.append(
                _MeasureSpan(
                    number=0 if is_pickup else next_num,
                    start_ql=start_ql,
                    end_ql=end_ql,
                    time_signature=cur_ts_str,
                    beats_in_bar=b_count,
                    is_pickup=is_pickup,
                )
            )
            if not is_pickup:
                next_num += 1
    else:
        total_ql = max(primary_bar_ql, float(score.highestTime))
        n_bars = max(1, math.ceil(total_ql / primary_bar_ql))
        for i in range(n_bars):
            spans.append(
                _MeasureSpan(
                    number=i + 1,
                    start_ql=i * primary_bar_ql,
                    end_ql=(i + 1) * primary_bar_ql,
                    time_signature=primary_ts_str,
                    beats_in_bar=beats_per_bar,
                    is_pickup=False,
                )
            )

    measures: list[MeasureInfo] = []
    beats: list[BeatEvent] = []
    beat_idx = 0
    pickup_beats = spans[0].beats_in_bar if (spans and spans[0].is_pickup) else 0

    for sp in spans:
        m_start_sec = round(tempo_map.ql_to_sec(sp.start_ql), 3)
        m_end_sec = round(tempo_map.ql_to_sec(sp.end_ql), 3)
        measures.append(
            MeasureInfo(
                number=sp.number,
                start_sec=m_start_sec,
                end_sec=max(m_end_sec, round(m_start_sec + 0.05, 3)),
                time_signature=sp.time_signature,
                is_pickup=sp.is_pickup,
            )
        )
        # Pickup beats are counted from the end of the bar (e.g. 1-beat pickup in 4/4 -> beat 4)
        offset_in_bar = max(0, beats_per_bar - sp.beats_in_bar) if sp.is_pickup else 0
        bar_dur = max(0.25, sp.end_ql - sp.start_ql)
        step_ql = bar_dur / sp.beats_in_bar
        for b in range(sp.beats_in_bar):
            b_ql = sp.start_ql + b * step_ql
            beat_num = offset_in_bar + b + 1
            beats.append(
                BeatEvent(
                    index=beat_idx,
                    time_sec=round(tempo_map.ql_to_sec(b_ql), 3),
                    measure=sp.number,
                    beat_in_measure=beat_num,
                    is_downbeat=(not sp.is_pickup and b == 0),
                )
            )
            beat_idx += 1

    timeline = Timeline(
        beats=beats,
        measures=measures,
        beats_per_bar=beats_per_bar,
        pickup_beats=pickup_beats,
        meter_confidence=1.0 if has_explicit_ts else 0.75,
        downbeat_confidence=1.0 if raw_measures else 0.75,
    )
    return timeline, spans, primary_ts_str


# ---------------------------------------------------------------------------
# Multi-instrument polyphonic track parsing (reusable by MuScriptor runner)
# ---------------------------------------------------------------------------


def _infer_track_role(
    part: music21.stream.Part,
    inst_name: str,
    pitches: list[int],
    unpitched_count: int,
) -> TrackRole:
    inst = part.getInstrument(returnDefault=False)
    name_l = f"{inst_name} {part.partName or ''} {part.id or ''}".lower()

    if isinstance(inst, music21.instrument.Percussion) or unpitched_count > len(pitches):
        return "drums"
    if any(k in name_l for k in ("drum", "perc", "kit", "cymbal", "snare", "kick", "hi-hat", "hihat")):
        return "drums"
    if any(k in name_l for k in ("vocal", "voice", "singer", "choir", "soprano", "alto", "tenor", "baritone", "lyric")):
        return "vocal"
    if any(k in name_l for k in ("bass", "contrabass", "double_bass")):
        return "bass"
    if any(k in name_l for k in ("guitar", "ukulele", "banjo", "mandolin")):
        return "guitar"
    if any(k in name_l for k in ("piano", "keyboard", "organ", "clav", "rhodes", "wurlitzer", "harpsichord", "celesta", "epiano")):
        return "piano"
    if any(k in name_l for k in ("sax", "trumpet", "horn", "flute", "violin", "clarinet", "oboe", "trombone", "solo", "lead")):
        return "solo"
    if any(k in name_l for k in ("string", "pad", "synth", "brass", "chord", "accompan")):
        return "harmony"

    # Fallback heuristic from pitch register when MIDI track has no instrument label
    if pitches and float(np.median(pitches)) < 50.0:
        return "bass"
    return "melody"


def _locate_ql(ql: float, spans: list[_MeasureSpan], beats_per_bar: int) -> tuple[int, float]:
    """Map an absolute quarterLength offset to (measure_number, 1-indexed beat_in_measure)."""
    if not spans:
        m = int(ql // beats_per_bar) + 1
        return m, round((ql % beats_per_bar) + 1.0, 2)
    chosen = spans[-1]
    for sp in spans:
        if sp.start_ql - 1e-6 <= ql < sp.end_ql - 1e-6:
            chosen = sp
            break
    else:
        if ql < spans[0].start_ql:
            chosen = spans[0]
    offset_in_bar = max(0, beats_per_bar - chosen.beats_in_bar) if chosen.is_pickup else 0
    beat_pos = offset_in_bar + max(0.0, ql - chosen.start_ql) + 1.0
    return chosen.number, round(beat_pos, 2)


def parse_score_tracks(
    score: music21.stream.Score,
    spans: list[_MeasureSpan],
    tempo_map: _TempoMap,
    key: KeyInfo,
    beats_per_bar: int = 4,
) -> list[TrackNotes]:
    """Extract all polyphonic instrument tracks (expanding Chord objects + exact timestamps)."""
    raw_tracks: list[tuple[int, float, TrackNotes]] = []

    for p_idx, part in enumerate(score.parts):
        inst = part.getInstrument(returnDefault=True)
        raw_name = (
            getattr(inst, "instrumentName", None)
            or part.partName
            or f"part_{p_idx + 1}"
        )
        inst_name = str(raw_name).strip().lower().replace(" ", "_") or f"part_{p_idx + 1}"

        # Pass 1: inspect pitches + unpitched hits to classify track role
        pitches: list[int] = []
        unpitched_count = 0
        # Exclude Harmony/ChordSymbol annotations (in music21, ChordSymbol subclasses Chord!)
        flat_elems = [
            e
            for e in part.flatten().notes
            if not isinstance(e, music21.harmony.Harmony)
        ]
        for elem in flat_elems:
            if isinstance(elem, music21.note.Note):
                pitches.append(int(elem.pitch.midi))
            elif isinstance(elem, music21.chord.Chord):
                pitches.extend(int(p.midi) for p in elem.pitches)
            elif isinstance(elem, (music21.note.Unpitched, music21.percussion.PercussionChord)):
                unpitched_count += 1

        role = _infer_track_role(part, inst_name, pitches, unpitched_count)
        notes: list[NoteEvent] = []
        n_idx = 0

        for elem in flat_elems:
            offset_ql = float(elem.offset)
            dur_ql = max(0.0625, float(elem.quarterLength))
            measure_num, beat_pos = _locate_ql(offset_ql, spans, beats_per_bar)
            start_sec = round(tempo_map.ql_to_sec(offset_ql), 3)
            end_sec = round(max(start_sec + 0.04, tempo_map.ql_to_sec(offset_ql + dur_ql)), 3)
            lyric = getattr(elem, "lyric", None)

            if isinstance(elem, music21.note.Note):
                midi_list = [int(elem.pitch.midi)]
            elif isinstance(elem, music21.chord.Chord):
                midi_list = [int(p.midi) for p in elem.pitches]
            elif isinstance(elem, music21.note.Unpitched):
                stored = getattr(elem, "storedInstrument", None)
                midi_list = [int(getattr(stored, "midiPitch", 38) or 38)]
            elif isinstance(elem, music21.percussion.PercussionChord):
                midi_list = [
                    int(getattr(getattr(n, "storedInstrument", None), "midiPitch", 38) or 38)
                    for n in elem.notes
                ] or [38]
            else:
                continue

            for midi_val in midi_list:
                midi_clamped = max(0, min(127, midi_val))
                notes.append(
                    NoteEvent(
                        id=f"n_{p_idx}_{n_idx:04d}",
                        midi=midi_clamped,
                        pitch_name=midi_to_pitch_name(midi_clamped),
                        jianpu=None if role == "drums" else midi_to_jianpu(midi_clamped, key),
                        guitar_tab=None if role == "drums" else midi_to_guitar_tab(midi_clamped),
                        measure=measure_num,
                        beat=beat_pos,
                        duration_beats=round(dur_ql, 2),
                        start_sec=start_sec,
                        end_sec=end_sec,
                        lyric=str(lyric) if lyric else None,
                    )
                )
                n_idx += 1

        if notes:
            notes.sort(key=lambda n: (n.start_sec, -n.midi))
            avg_pitch = float(np.mean([n.midi for n in notes]))
            track = TrackNotes(
                id=f"track_{p_idx + 1}",
                role=role,
                instrument=inst_name,
                notes=notes,
            )
            raw_tracks.append((_ROLE_ORDER.get(role, 5), -avg_pitch, track))

    raw_tracks.sort(key=lambda item: (item[0], item[1]))
    # Re-assign stable sequential track ids after role ordering so tracks[0] is lead
    ordered: list[TrackNotes] = []
    for idx, (_, _, tr) in enumerate(raw_tracks):
        ordered.append(tr.model_copy(update={"id": f"track_{idx + 1}"}))
    return ordered


# ---------------------------------------------------------------------------
# Symbolic beat-chroma construction & explicit key/chord extraction
# ---------------------------------------------------------------------------


def _build_symbolic_beat_chroma(
    tracks: list[TrackNotes],
    timeline: Timeline,
) -> tuple[np.ndarray, np.ndarray]:
    """Build (n_beats, 12) harmony and bass pitch-class matrices from symbolic NoteEvents."""
    beats = timeline.beats
    n_beats = len(beats)
    if n_beats == 0:
        return np.zeros((0, 12)), np.zeros((0, 12))

    # Beat time boundaries
    measure_end = {m.number: m.end_sec for m in timeline.measures}
    beat_bounds: list[tuple[float, float]] = []
    for idx, b in enumerate(beats):
        if idx + 1 < n_beats and beats[idx + 1].measure == b.measure:
            b_end = beats[idx + 1].time_sec
        else:
            b_end = measure_end.get(
                b.measure,
                beats[idx + 1].time_sec if idx + 1 < n_beats else b.time_sec + 0.5,
            )
        beat_bounds.append((b.time_sec, max(b.time_sec + 0.02, b_end)))

    beat_harm = np.zeros((n_beats, 12), dtype=np.float64)
    beat_bass = np.zeros((n_beats, 12), dtype=np.float64)

    tonal_tracks = [t for t in tracks if t.role != "drums"]
    has_bass_track = any(t.role == "bass" and t.notes for t in tonal_tracks)

    # Pre-collect notes as lightweight tuples for fast beat overlap accumulation
    all_notes: list[tuple[float, float, int, float, bool]] = []
    for tr in tonal_tracks:
        w = _HARMONY_ROLE_WEIGHT.get(tr.role, 1.0)
        is_bass = tr.role == "bass"
        for n in tr.notes:
            all_notes.append((n.start_sec, n.end_sec, n.midi, w, is_bass))

    for b_idx, (t0, t1) in enumerate(beat_bounds):
        sounding: list[tuple[float, int, float, bool]] = []
        for ns, ne, midi, w, is_bass in all_notes:
            if ne <= t0 + 1e-4 or ns >= t1 - 1e-4:
                continue
            ov = min(ne, t1) - max(ns, t0)
            if ov > 1e-4:
                # Slight boost for notes attacking on the beat
                attack_boost = 1.15 if abs(ns - t0) < 0.04 else 1.0
                sounding.append((ov * attack_boost, midi, w, is_bass))
        if not sounding:
            continue

        for dur_w, midi, role_w, _ in sounding:
            beat_harm[b_idx, midi % 12] += dur_w * role_w

        # Bass pitch class: prefer explicit bass track, else lowest sounding pitch(es) <= E4
        bass_candidates = [item for item in sounding if item[3]] if has_bass_track else []
        if not bass_candidates:
            min_midi = min(item[1] for item in sounding)
            if min_midi <= 64:
                bass_candidates = [item for item in sounding if item[1] <= min_midi + 2]
        for dur_w, midi, _, _ in bass_candidates:
            beat_bass[b_idx, midi % 12] += dur_w

        h_max = float(np.max(beat_harm[b_idx]))
        if h_max > 1e-9:
            beat_harm[b_idx] /= h_max
        b_max = float(np.max(beat_bass[b_idx]))
        if b_max > 1e-9:
            beat_bass[b_idx] /= b_max

    return beat_harm, beat_bass


def _normalize_m21_note(name: str) -> str:
    return name.replace("-", "b").replace("♯", "#").replace("♭", "b")


def _extract_explicit_key_info(
    score: music21.stream.Score,
    spans: list[_MeasureSpan],
    measures: list[MeasureInfo],
    beats_per_bar: int,
) -> tuple[KeyInfo | None, list[KeyRegion] | None, int | None]:
    """Extract explicit MusicXML/MIDI Key or KeySignature markings.

    Returns `(explicit_global_key, explicit_key_regions, primary_sharps)`.
    When only a `KeySignature` (number of sharps/flats, ambiguous major vs relative minor)
    is present, `explicit_global_key` is None and `primary_sharps` is returned so key
    estimation can resolve major vs relative minor from the notes/cadences.
    """
    raw_ks = list(score.flatten().getElementsByClass(music21.key.KeySignature))
    if not raw_ks:
        return None, None, None

    primary_sharps = int(raw_ks[0].sharps)
    explicit_keys: list[tuple[int, KeyInfo]] = []
    for elem in raw_ks:
        if isinstance(elem, music21.key.Key):
            tonic = _normalize_m21_note(elem.tonic.name)
            mode = "minor" if (elem.mode or "").lower() == "minor" else "major"
            m_num, _ = _locate_ql(float(elem.offset), spans, beats_per_bar)
            ki = KeyInfo(tonic=tonic, mode=mode, confidence=1.0)
            if explicit_keys and explicit_keys[-1][0] == m_num:
                explicit_keys[-1] = (m_num, ki)
            elif not explicit_keys or explicit_keys[-1][1].label != ki.label:
                explicit_keys.append((m_num, ki))

    if not explicit_keys:
        return None, None, primary_sharps

    if len(explicit_keys) == 1:
        ki = explicit_keys[0][1]
        region = KeyRegion(
            start_measure=measures[0].number,
            end_measure=measures[-1].number,
            start_sec=measures[0].start_sec,
            end_sec=measures[-1].end_sec,
            tonic=ki.tonic,
            mode=ki.mode,
            confidence=1.0,
        )
        return ki, [region], primary_sharps

    # Multiple explicit Key changes -> build explicit KeyRegion spans
    m_map = {m.number: m for m in measures}
    m_nums = [m.number for m in measures]
    regions: list[KeyRegion] = []
    for i, (start_m, ki) in enumerate(explicit_keys):
        lo = measures[0].number if i == 0 else start_m
        if i + 1 < len(explicit_keys):
            nxt_m = explicit_keys[i + 1][0]
            prev_candidates = [n for n in m_nums if n < nxt_m]
            hi = prev_candidates[-1] if prev_candidates else lo
        else:
            hi = measures[-1].number
        if hi < lo:
            continue
        m_lo = m_map.get(lo, measures[0])
        m_hi = m_map.get(hi, measures[-1])
        regions.append(
            KeyRegion(
                start_measure=lo,
                end_measure=hi,
                start_sec=m_lo.start_sec,
                end_sec=m_hi.end_sec,
                tonic=ki.tonic,
                mode=ki.mode,
                confidence=1.0,
            )
        )
    longest = max(regions, key=lambda r: (r.end_sec - r.start_sec, -r.start_sec)) if regions else None
    global_k = (
        KeyInfo(tonic=longest.tonic, mode=longest.mode, confidence=1.0)
        if longest
        else explicit_keys[0][1]
    )
    return global_k, regions or None, primary_sharps


def _extract_explicit_chord_symbols(
    score: music21.stream.Score,
    spans: list[_MeasureSpan],
    measures: list[MeasureInfo],
    tempo_map: _TempoMap,
    beats_per_bar: int,
    use_flats: bool,
) -> list[ChordEvent]:
    """Extract explicit `music21.harmony.ChordSymbol` annotations when present in a score."""
    raw_syms = sorted(
        score.flatten().getElementsByClass(music21.harmony.ChordSymbol),
        key=lambda c: float(c.offset),
    )
    if not raw_syms:
        return []

    # Deduplicate symbols placed at the same offset across staves
    dedup: list[music21.harmony.ChordSymbol] = []
    for cs in raw_syms:
        if dedup and abs(float(dedup[-1].offset) - float(cs.offset)) < 1e-4:
            continue
        dedup.append(cs)

    total_ql = spans[-1].end_ql if spans else float(score.highestTime)
    measure_map = {m.number: m for m in measures}
    chords: list[ChordEvent] = []

    for idx, cs in enumerate(dedup):
        start_ql = float(cs.offset)
        end_ql = float(dedup[idx + 1].offset) if idx + 1 < len(dedup) else total_ql
        end_ql = max(start_ql + 0.5, end_ql)

        fig = (cs.figure or "").strip().replace("-", "b")
        root_name, quality, bass_opt = parse_chord_symbol(fig)
        if not fig or fig in {"N", "NC", "N.C."}:
            continue
        # If music21 parsed a slash bass, preserve it
        if bass_opt is None and cs.bass() is not None and cs.root() is not None:
            r_m21 = _normalize_m21_note(cs.root().name)
            b_m21 = _normalize_m21_note(cs.bass().name)
            if TONIC_TO_PC.get(b_m21) != TONIC_TO_PC.get(r_m21):
                bass_opt = b_m21

        root_pc = TONIC_TO_PC.get(root_name, 0)
        bass_name = bass_opt or root_name
        bass_pc = TONIC_TO_PC.get(bass_name, root_pc)
        intervals = QUALITY_INTERVALS.get(quality, (0, 4, 7))
        inversion = _inversion_for_bass(bass_pc, root_pc, intervals)
        pitch_classes = [_spell_pc((root_pc + iv) % 12, use_flats) for iv in intervals]

        # Split across barlines with is_continuation=True on subsequent bars
        covering = [
            sp for sp in spans if sp.end_ql > start_ql + 1e-4 and sp.start_ql < end_ql - 1e-4
        ]
        if not covering:
            m_num, beat_pos = _locate_ql(start_ql, spans, beats_per_bar)
            cid = f"ch_{m_num:02d}" if beat_pos == 1.0 else f"ch_{m_num:02d}_b{int(beat_pos)}"
            chords.append(
                ChordEvent(
                    id=cid,
                    measure=m_num,
                    beat=beat_pos,
                    start_sec=round(tempo_map.ql_to_sec(start_ql), 3),
                    end_sec=round(tempo_map.ql_to_sec(end_ql), 3),
                    symbol=fig,
                    root=root_name,
                    quality=quality,
                    bass=bass_name,
                    pitch_classes=pitch_classes,
                    duration_beats=round(end_ql - start_ql, 2),
                    inversion=inversion,
                    is_continuation=False,
                    confidence=1.0,
                )
            )
            continue

        for p_idx, sp in enumerate(covering):
            p_start = max(start_ql, sp.start_ql)
            p_end = min(end_ql, sp.end_ql)
            _, beat_pos = _locate_ql(p_start, spans, beats_per_bar)
            cid = f"ch_{sp.number:02d}" if beat_pos == 1.0 else f"ch_{sp.number:02d}_b{int(beat_pos)}"
            s_sec = round(tempo_map.ql_to_sec(p_start), 3)
            e_sec = round(tempo_map.ql_to_sec(p_end), 3)
            if p_end >= sp.end_ql - 1e-4 and sp.number in measure_map:
                e_sec = measure_map[sp.number].end_sec
            chords.append(
                ChordEvent(
                    id=cid,
                    measure=sp.number,
                    beat=beat_pos,
                    start_sec=s_sec,
                    end_sec=max(s_sec + 0.05, e_sec),
                    symbol=fig,
                    root=root_name,
                    quality=quality,
                    bass=bass_name,
                    pitch_classes=pitch_classes,
                    duration_beats=round(max(0.25, p_end - p_start), 2),
                    inversion=inversion,
                    is_continuation=p_idx > 0,
                    confidence=1.0,
                )
            )

    return chords


# ---------------------------------------------------------------------------
# Symbolic form / section segmentation
# ---------------------------------------------------------------------------


def _segment_symbolic_sections(
    score: music21.stream.Score,
    spans: list[_MeasureSpan],
    measures: list[MeasureInfo],
    tracks: list[TrackNotes],
    profile: GenreProfile,
    *,
    has_vocals: bool,
    beats_per_bar: int,
) -> list[SectionInfo]:
    if not measures:
        return []

    default_focus = "vocal_performance" if has_vocals else profile.default_visual_focus

    # 1) Honor explicit RehearsalMarks when >= 2 exist
    marks = sorted(
        score.flatten().getElementsByClass(music21.expressions.RehearsalMark),
        key=lambda r: float(r.offset),
    )
    if len(marks) >= 2:
        mark_bars: list[tuple[int, str]] = []
        for mk in marks:
            m_num, _ = _locate_ql(float(mk.offset), spans, beats_per_bar)
            label = str(getattr(mk, "content", None) or getattr(mk, "text", None) or "Section").strip()
            if not mark_bars or mark_bars[-1][0] != m_num:
                mark_bars.append((m_num, label or f"Section {len(mark_bars) + 1}"))
        if len(mark_bars) >= 2:
            m_map = {m.number: m for m in measures}
            m_nums = [m.number for m in measures]
            sections: list[SectionInfo] = []
            for idx, (start_m, label) in enumerate(mark_bars):
                lo = measures[0].number if idx == 0 else start_m
                if idx + 1 < len(mark_bars):
                    nxt = mark_bars[idx + 1][0]
                    prevs = [n for n in m_nums if n < nxt]
                    hi = prevs[-1] if prevs else lo
                else:
                    hi = measures[-1].number
                if hi < lo:
                    continue
                m_lo = m_map.get(lo, measures[0])
                m_hi = m_map.get(hi, measures[-1])
                sections.append(
                    SectionInfo(
                        id=f"sec_{idx + 1}",
                        label=label,
                        start_measure=lo,
                        end_measure=hi,
                        start_sec=m_lo.start_sec,
                        end_sec=m_hi.end_sec,
                        recommended_visual_focus=default_focus,
                    )
                )
            if sections:
                return sections

    # 2) Otherwise group into phrase-aligned sections (4- or 8-bar chunks for longer scores)
    n_bars = len(measures)
    if n_bars <= 4:
        return [
            SectionInfo(
                id="sec_1",
                label="Main Theme" if profile.id == "jazz" else "Main Section",
                start_measure=measures[0].number,
                end_measure=measures[-1].number,
                start_sec=measures[0].start_sec,
                end_sec=measures[-1].end_sec,
                recommended_visual_focus=default_focus,
            )
        ]

    # Measure-level note density to spot natural 4/8-bar energy contrasts
    counts = {m.number: 0 for m in measures}
    for tr in tracks:
        for n in tr.notes:
            if n.measure in counts:
                counts[n.measure] += 1

    # Non-pickup bars determine phrase grouping; attach pickup bar 0 to first section
    first_full_idx = 1 if measures[0].is_pickup and n_bars > 1 else 0
    full_bars = n_bars - first_full_idx
    chunk = 8 if full_bars >= 16 else 4
    n_secs = max(1, math.ceil(full_bars / chunk))
    pop_labels = ["Intro", "Verse 1", "Chorus 1", "Verse 2", "Chorus 2", "Bridge", "Final Chorus", "Outro"]
    jazz_labels = ["Head A", "Head A'", "Bridge (B)", "Head A''", "Solo Chorus 1", "Solo Chorus 2", "Out Head"]

    sections = []
    for s_i in range(n_secs):
        lo_idx = 0 if s_i == 0 else first_full_idx + s_i * chunk
        hi_idx = min(n_bars - 1, first_full_idx + (s_i + 1) * chunk - 1)
        if lo_idx > hi_idx:
            continue
        if profile.id == "jazz":
            label = jazz_labels[s_i] if s_i < len(jazz_labels) else f"Chorus {s_i + 1}"
        elif n_secs == 2:
            label = "Section A" if s_i == 0 else "Section B"
        else:
            label = pop_labels[s_i] if s_i < len(pop_labels) else f"Section {s_i + 1}"
        sec_density = sum(counts[measures[j].number] for j in range(lo_idx, hi_idx + 1)) / max(
            1, hi_idx - lo_idx + 1
        )
        avg_density = sum(counts.values()) / max(1, n_bars)
        focus = (
            "vocal_performance"
            if has_vocals and sec_density >= avg_density
            else profile.default_visual_focus
        )
        sections.append(
            SectionInfo(
                id=f"sec_{s_i + 1}",
                label=label,
                start_measure=measures[lo_idx].number,
                end_measure=measures[hi_idx].number,
                start_sec=measures[lo_idx].start_sec,
                end_sec=measures[hi_idx].end_sec,
                recommended_visual_focus=focus,
            )
        )
    return sections


# ---------------------------------------------------------------------------
# Public entrypoint: extract_symbolic_ir
# ---------------------------------------------------------------------------


def extract_symbolic_ir(
    score_path: Path,
    title: str,
    profile: GenreProfile,
    work_dir: Path,
    *,
    audio_path: Path | None = None,
    stem_backend: Literal["auto", "demucs", "lightweight_hpss"] = "auto",
    on_progress: ProgressCallback | None = None,
) -> MusicalIR:
    """Parse a MusicXML / MXL / MIDI score directly into a Canonical Musical IR.

    When `audio_path` is also supplied (hybrid mode, e.g. original song audio paired with
    a MuScriptor MusicXML), vocal acoustics are extracted from the audio while the symbolic
    score remains the single source of truth for timeline, tracks, chords, and local keys.
    """

    def emit(stage: str, pct: float, msg: str) -> None:
        if on_progress:
            on_progress(stage, pct, msg)

    mir_dir = work_dir / "mir"
    mir_dir.mkdir(parents=True, exist_ok=True)

    emit("symbolic_parse", 0.15, f"Parsing symbolic score {score_path.name}")
    parsed = music21.converter.parse(str(score_path))
    score = _normalize_score(parsed)

    emit("beats_and_tempo", 0.30, "Extracting exact tempo map, meter, and measure timeline")
    tempo_map = _extract_tempo_map(score)
    timeline, spans, primary_ts_str = _build_symbolic_timeline(score, tempo_map)
    beats_per_bar = timeline.beats_per_bar

    explicit_key, explicit_regions, primary_sharps = _extract_explicit_key_info(
        score, spans, timeline.measures, beats_per_bar
    )
    prefer_flats = (
        (primary_sharps is not None and primary_sharps < 0)
        or (explicit_key is not None and explicit_key.tonic in FLAT_KEY_TONICS)
        or profile.id in {"jazz", "rnb_neosoul"}
    )

    # Initial placeholder key for Jianpu degrees (re-anchored cleanly by KeyModePass)
    init_key = explicit_key or KeyInfo(tonic="Bb" if profile.id == "jazz" else "C", mode="major")

    emit("transcription", 0.48, "Extracting polyphonic instrument tracks from score")
    tracks = parse_score_tracks(score, spans, tempo_map, init_key, beats_per_bar=beats_per_bar)
    has_vocal_track = any(t.role == "vocal" for t in tracks)
    has_guitar = any(t.role == "guitar" for t in tracks)

    emit("chords_and_key", 0.68, f"Analyzing beat-level {profile.chord_vocabulary} harmony & key regions")
    beat_harm, beat_bass = _build_symbolic_beat_chroma(tracks, timeline)

    # Check if the score already has explicit ChordSymbol markings
    explicit_chords = _extract_explicit_chord_symbols(
        score,
        spans,
        timeline.measures,
        tempo_map,
        beats_per_bar,
        use_flats=prefer_flats,
    )

    if explicit_chords:
        harmony = explicit_chords
        changes = [c for c in harmony if not c.is_continuation]
        if explicit_key is not None:
            key_info = explicit_key
            key_regions = explicit_regions or [
                KeyRegion(
                    start_measure=timeline.measures[0].number,
                    end_measure=timeline.measures[-1].number,
                    start_sec=timeline.measures[0].start_sec,
                    end_sec=timeline.measures[-1].end_sec,
                    tonic=key_info.tonic,
                    mode=key_info.mode,
                    confidence=key_info.confidence,
                )
            ]
        else:
            # Derive global key + regions from beat chroma + explicit chord cadences
            guess = estimate_global_key_from_chroma(
                beat_harm.T if beat_harm.size > 0 else np.ones((12, 1)),
                bass_chroma=beat_bass.T if beat_bass.size > 0 else None,
                prefer_flats=prefer_flats,
            )
            allowed: set[tuple[int, str]] | None = None
            if primary_sharps is not None:
                maj_k = music21.key.KeySignature(primary_sharps).asKey("major")
                min_k = music21.key.KeySignature(primary_sharps).asKey("minor")
                allowed = {
                    (TONIC_TO_PC.get(_normalize_m21_note(maj_k.tonic.name), 0), "major"),
                    (TONIC_TO_PC.get(_normalize_m21_note(min_k.tonic.name), 0), "minor"),
                }
            h_raw = np.mean(beat_harm, axis=0) if beat_harm.size > 0 else np.ones(12)
            pc_dist = h_raw / max(float(np.linalg.norm(h_raw)), 1e-8)
            key_info = _refine_key_with_cadences(
                guess, changes, pc_dist, prefer_flats=prefer_flats, allowed=allowed
            )
            from music_vibe.mir.key_regions import estimate_key_regions_from_measure_chroma

            m_dists = np.zeros((len(timeline.measures), 12))
            m_idx = {m.number: i for i, m in enumerate(timeline.measures)}
            for b_i, b in enumerate(timeline.beats):
                mi = m_idx.get(b.measure)
                if mi is not None and b_i < beat_harm.shape[0]:
                    m_dists[mi] += 0.68 * beat_harm[b_i] + 0.32 * beat_bass[b_i]
            key_regions = estimate_key_regions_from_measure_chroma(
                timeline.measures,
                m_dists,
                global_key=key_info,
                chords=changes,
                prefer_flats=prefer_flats,
            )
        for ch in harmony:
            reg = next((r for r in key_regions if r.start_measure <= ch.measure <= r.end_measure), None)
            ch.key_context = reg.label if reg else key_info.label
    else:
        # Infer beat-level chords, inversions, global key, and local key regions from symbolic notes
        key_hint = explicit_key
        if key_hint is None and primary_sharps is not None:
            # Ambiguous sharps/flats KeySignature -> pass low confidence so cadence refinement chooses major/minor
            maj_k = music21.key.KeySignature(primary_sharps).asKey("major")
            key_hint = KeyInfo(
                tonic=_normalize_m21_note(maj_k.tonic.name), mode="major", confidence=0.6
            )
        key_info, harmony, key_regions = decode_chords_and_keys_from_beat_chroma(
            timeline,
            beat_harm,
            beat_bass,
            profile,
            initial_key=key_hint,
            explicit_key_regions=explicit_regions,
            prefer_flats=prefer_flats,
        )

    # Re-anchor Jianpu degrees now that key_info is finalized
    for tr in tracks:
        if tr.role == "drums":
            continue
        for n in tr.notes:
            n.jianpu = midi_to_jianpu(n.midi, key_info)

    for m in timeline.measures:
        region = next((r for r in key_regions if r.start_measure <= m.number <= r.end_measure), None)
        m.key = region.label if region else key_info.label

    # Optional hybrid audio vocal acoustics enrichment
    vocal_analysis = VocalAnalysis(present=False)
    stem_backend_used: str | None = None
    paired_stems = None
    paired_sr = 22050
    duration_sec = timeline.measures[-1].end_sec if timeline.measures else 0.0

    if audio_path is not None and audio_path.exists():
        from music_vibe.mir.audio_prep import prepare_audio
        from music_vibe.mir.stems import run_stem_separation
        from music_vibe.mir.vocal_acoustics import analyze_vocal_stem

        emit("audio_prep", 0.78, f"Preparing paired audio {audio_path.name} for vocal acoustics")
        prepared = prepare_audio(audio_path, work_dir)
        paired_sr = prepared.sample_rate
        duration_sec = max(duration_sec, prepared.duration_sec)
        stems = run_stem_separation(prepared, work_dir, profile, backend=stem_backend)
        paired_stems = stems
        stem_backend_used = stems.backend_used
        if stems.has_vocals and profile.vocal_analysis_mode != "off":
            emit("vocal_acoustics", 0.88, "Extracting vocal intonation, vibrato & dynamics from paired audio")
            vocal_analysis = analyze_vocal_stem(
                stems.vocals_path,
                timeline.measures,
                sr=prepared.sample_rate,
                has_vocals=True,
            )
        gc.collect()

    emit("form_segmentation", 0.92, "Segmenting symbolic form and visual focus sections")
    sections = _segment_symbolic_sections(
        score,
        spans,
        timeline.measures,
        tracks,
        profile,
        has_vocals=vocal_analysis.present or has_vocal_track,
        beats_per_bar=beats_per_bar,
    )

    from music_vibe.mir.arrangement import (
        extract_arrangement_from_stems,
        extract_arrangement_from_tracks,
        merge_hybrid_arrangement,
    )

    emit("arrangement", 0.96, "Analyzing multi-instrument arrangement layers, density, and register")
    arrangement = extract_arrangement_from_tracks(tracks, sections, timeline.measures)
    if paired_stems is not None:
        stem_arr = extract_arrangement_from_stems(
            paired_stems,
            sections,
            timeline.measures,
            sr=paired_sr,
            has_vocals=vocal_analysis.present,
        )
        arrangement = merge_hybrid_arrangement(arrangement, stem_arr)

    # Persist canonical MusicXML copy in mir/ for downstream notation & bundle provenance
    score_copy_path = mir_dir / "score.musicxml"
    try:
        score.write("musicxml", fp=str(score_copy_path))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not write canonical score.musicxml copy: %s", exc)

    provenance = {
        "mir_runner": "symbolic_music21",
        "source_mode": "hybrid_symbolic_audio" if audio_path else "symbolic",
        "score_file": score_path.name,
        "audio_file": audio_path.name if audio_path else None,
        "stem_backend": stem_backend_used,
        "explicit_chords_used": bool(explicit_chords),
        "tracks_count": len(tracks),
        "has_vocals": vocal_analysis.present,
        "arrangement_source": arrangement.source,
        "arrangement_roles": arrangement.detected_roles,
        "musicxml": score_copy_path.name if score_copy_path.exists() else score_path.name,
    }
    (mir_dir / "mir_backends.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")

    emit("mir_complete", 1.0, f"Symbolic score extraction complete ({len(tracks)} tracks, {len(harmony)} chord spans)")

    return MusicalIR(
        metadata=TrackMetadata(
            title=title,
            duration_sec=round(duration_sec, 2),
            genre_profile=profile.id,
            has_vocals=vocal_analysis.present or has_vocal_track,
            has_guitar=has_guitar,
            bpm_global=tempo_map.global_bpm,
            time_signature=primary_ts_str,
            feel=FeelInfo(
                type="swing" if profile.id == "jazz" else "straight",
                swing_ratio=0.62 if profile.id == "jazz" else 0.50,
            ),
            global_key=key_info,
        ),
        timeline=timeline,
        sections=sections,
        tracks=tracks,
        harmony=harmony,
        key_regions=key_regions,
        vocal_analysis=vocal_analysis,
        arrangement=arrangement,
    )
