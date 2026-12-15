"""Canonical Musical Intermediate Representation (IR v1.1) and non-destructive overrides."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, Field

VisualFocusMode = Literal[
    "melody_contour",
    "chord_voicing",
    "rhythm_tempo",
    "vocal_performance",
    "instrument_spotlight",
]

NotationFormat = Literal["western", "jianpu", "guitar_tab", "dual_western_jianpu", "dual_western_tab"]


class FeelInfo(BaseModel):
    type: Literal["straight", "swing", "shuffle", "rubato"] = "straight"
    swing_ratio: float = Field(default=0.5, ge=0.5, le=0.75)


class KeyInfo(BaseModel):
    tonic: str = "C"
    mode: str = "major"
    # 0..1 estimator confidence (None = unknown / user-provided)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @property
    def label(self) -> str:
        return f"{self.tonic} {self.mode}"


class TrackMetadata(BaseModel):
    title: str
    artist: str | None = None
    duration_sec: float = 0.0
    genre_profile: str = "modern_pop"
    has_vocals: bool = False
    has_guitar: bool = False
    bpm_global: float = 120.0
    time_signature: str = "4/4"
    feel: FeelInfo = Field(default_factory=FeelInfo)
    global_key: KeyInfo = Field(default_factory=KeyInfo)


class BeatEvent(BaseModel):
    index: int
    time_sec: float
    measure: int
    beat_in_measure: int
    is_downbeat: bool = False


class MeasureInfo(BaseModel):
    number: int
    start_sec: float
    end_sec: float
    time_signature: str = "4/4"
    key: str = "C major"
    # True for an anacrusis (partial bar before the first full downbeat), numbered 0 like a score
    is_pickup: bool = False


class Timeline(BaseModel):
    beats: list[BeatEvent] = Field(default_factory=list)
    measures: list[MeasureInfo] = Field(default_factory=list)
    beats_per_bar: int = Field(default=4, ge=1, le=12)
    pickup_beats: int = Field(default=0, ge=0)
    # 0..1 confidences of the meter (beats per bar) and downbeat phase estimates
    meter_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    downbeat_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class KeyRegion(BaseModel):
    """A contiguous span of measures sharing one local tonal center (modulations / key changes)."""

    start_measure: int
    end_measure: int
    start_sec: float
    end_sec: float
    tonic: str
    mode: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @property
    def label(self) -> str:
        return f"{self.tonic} {self.mode}"


class SectionInfo(BaseModel):
    id: str
    label: str
    start_measure: int
    end_measure: int
    start_sec: float
    end_sec: float
    recommended_visual_focus: VisualFocusMode = "melody_contour"
    # Repetition-based form letter ("A", "A'", "B", "C"), phrase shape, and closing cadence
    form_letter: str = ""
    phrase_structure: str | None = None
    cadence_type: str | None = None
    repeats_section_id: str | None = None


class ProgressionInfo(BaseModel):
    id: str
    label: str
    measure_range: tuple[int, int]
    roman_sequence: list[str] = Field(default_factory=list)
    chord_ids: list[str] = Field(default_factory=list)
    loop_count: int = Field(default=1, ge=1)
    pattern_length: int | None = None


class ChordEvent(BaseModel):
    id: str
    measure: int
    beat: float = 1.0
    start_sec: float
    end_sec: float
    symbol: str
    root: str
    quality: str
    bass: str | None = None
    pitch_classes: list[str] = Field(default_factory=list)
    roman_numeral: str = ""
    key_context: str = ""
    progression_id: str | None = None
    progression_index: int | None = None
    function: str = ""
    jazz_tags: list[str] = Field(default_factory=list)
    recommended_scale: str | None = None
    duration_beats: float | None = None
    # 0 = root position, 1 = 1st inversion (3rd in bass), 2 = 2nd (5th), 3 = 3rd (7th); None = non-chord-tone bass
    inversion: int | None = 0
    # Tonicized target for applied chords, e.g. "V" for V7/V (secondary dominant)
    secondary_target: str | None = None
    # True when this event only re-states the chord held over from the previous bar (lead-sheet
    # convenience so every bar shows a symbol). Harmonic analyzers skip continuation events.
    is_continuation: bool = False
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class JianpuNote(BaseModel):
    degree: str  # "1"-"7" or "0" for rest
    accidental: str = ""  # "", "#", "b"
    octave_shift: int = 0  # -2, -1, 0, +1, +2


class GuitarTabPosition(BaseModel):
    string: int = Field(ge=1, le=6)
    fret: int = Field(ge=0, le=24)


class NoteEvent(BaseModel):
    id: str
    midi: int = Field(ge=0, le=127)
    pitch_name: str
    jianpu: JianpuNote | None = None
    guitar_tab: GuitarTabPosition | None = None
    measure: int
    beat: float
    duration_beats: float
    start_sec: float
    end_sec: float
    chord_relation: str | None = None
    lyric: str | None = None


class TrackNotes(BaseModel):
    id: str
    role: Literal["melody", "vocal", "guitar", "piano", "bass", "harmony", "solo", "drums"]
    instrument: str
    notes: list[NoteEvent] = Field(default_factory=list)


class VocalRange(BaseModel):
    low: str
    high: str
    tessitura: str


class VocalSummary(BaseModel):
    pitch_accuracy_score: float = Field(ge=0.0, le=1.0)
    vibrato_avg_rate_hz: float = 0.0
    dynamic_range_db: float = 0.0
    critic_backend: str = "local_acoustics"


class VocalEvent(BaseModel):
    id: str
    measure_range: tuple[int, int]
    time_range: tuple[float, float]
    technique: str
    metrics: dict[str, Any] = Field(default_factory=dict)
    critique: str


class VocalAnalysis(BaseModel):
    present: bool = False
    range: VocalRange | None = None
    overall_summary: VocalSummary | None = None
    events: list[VocalEvent] = Field(default_factory=list)


class InstrumentLayerSummary(BaseModel):
    """Per-instrument or per-stem activity, density, register, and role summary."""

    role: str
    instrument: str
    source: Literal["symbolic", "audio_stem", "hybrid"] = "audio_stem"
    active: bool = True
    activity_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    energy_db: float | None = None
    note_density_per_bar: float | None = None
    onset_density_per_bar: float | None = None
    polyphony_avg: float | None = None
    register_low: str | None = None
    register_high: str | None = None
    spectral_centroid_hz: float | None = None
    pattern_role: str = ""


class SectionArrangement(BaseModel):
    """Arrangement snapshot for one musical section (entries, dropouts, density, and layers)."""

    section_id: str
    section_label: str
    measure_range: tuple[int, int]
    time_range: tuple[float, float]
    active_layers: list[str] = Field(default_factory=list)
    entered_layers: list[str] = Field(default_factory=list)
    exited_layers: list[str] = Field(default_factory=list)
    density_score: float = Field(default=0.0, ge=0.0, le=1.0)
    texture: Literal["sparse", "medium", "dense", "breakdown", "climax"] = "medium"
    layers: list[InstrumentLayerSummary] = Field(default_factory=list)


class ArrangementAnalysis(BaseModel):
    """Whole-track and section-by-section instrumentation, texture, and energy arc."""

    source: Literal["none", "audio_stems", "symbolic_tracks", "hybrid"] = "none"
    detected_roles: list[str] = Field(default_factory=list)
    layers_overall: list[InstrumentLayerSummary] = Field(default_factory=list)
    sections: list[SectionArrangement] = Field(default_factory=list)
    energy_arc: list[float] = Field(default_factory=list)


class MotifOccurrence(BaseModel):
    """One occurrence of a recurring melodic motif (exact, transposed, sequential, or inverted)."""

    measure_range: tuple[int, int]
    start_sec: float
    end_sec: float
    variation: Literal["exact", "transposed", "sequence", "inversion", "rhythmic_variation"] = "exact"
    transpose_semitones: int = 0


class MotifInfo(BaseModel):
    """A recurring melodic cell detected in the lead line."""

    id: str
    label: str
    intervals: list[int] = Field(default_factory=list)
    rhythm_ratios: list[float] = Field(default_factory=list)
    pitch_names: list[str] = Field(default_factory=list)
    occurrences: list[MotifOccurrence] = Field(default_factory=list)


class TheoryFinding(BaseModel):
    id: str
    category: Literal["harmony", "melody", "rhythm", "form", "vocal", "arrangement"]
    type: str
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    measure_range: tuple[int, int]
    time_range: tuple[float, float]
    recommended_visual_focus: VisualFocusMode = "chord_voicing"
    summary: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class MusicalIR(BaseModel):
    """Canonical single source of truth shared across notation, essay, and 4K video."""

    schema_version: str = "1.1"
    metadata: TrackMetadata
    timeline: Timeline = Field(default_factory=Timeline)
    sections: list[SectionInfo] = Field(default_factory=list)
    progressions: list[ProgressionInfo] = Field(default_factory=list)
    motifs: list[MotifInfo] = Field(default_factory=list)
    tracks: list[TrackNotes] = Field(default_factory=list)
    harmony: list[ChordEvent] = Field(default_factory=list)
    key_regions: list[KeyRegion] = Field(default_factory=list)
    vocal_analysis: VocalAnalysis = Field(default_factory=VocalAnalysis)
    arrangement: ArrangementAnalysis = Field(default_factory=ArrangementAnalysis)
    theory_findings: list[TheoryFinding] = Field(default_factory=list)

    def key_for_measure(self, measure: int) -> KeyInfo:
        """Local key at a measure (falls back to the global key when no region covers it)."""
        for region in self.key_regions:
            if region.start_measure <= measure <= region.end_measure:
                return KeyInfo(tonic=region.tonic, mode=region.mode, confidence=region.confidence)
        return self.metadata.global_key

    def harmonic_events(self) -> list[ChordEvent]:
        """Chord changes only (drops bar-line continuation re-statements of a held chord)."""
        return [c for c in self.harmony if not c.is_continuation]


class ChordOverride(BaseModel):
    chord_id: str
    symbol: str | None = None
    bass: str | None = None
    beat: float | None = None
    duration_beats: float | None = None
    roman_numeral: str | None = None
    recommended_scale: str | None = None
    delete: bool = False


class ChordAddOverride(BaseModel):
    """Insert a new chord event (optionally splitting an existing chord in the same bar)."""

    id: str | None = None
    measure: int
    beat: float = Field(default=1.0, ge=1.0)
    duration_beats: float | None = Field(default=None, gt=0.0)
    symbol: str
    bass: str | None = None
    roman_numeral: str | None = None
    recommended_scale: str | None = None
    split_existing: bool = True


class SectionOverride(BaseModel):
    section_id: str
    label: str | None = None
    start_measure: int | None = None
    end_measure: int | None = None
    form_letter: str | None = None
    recommended_visual_focus: VisualFocusMode | None = None
    delete: bool = False


class SectionAddOverride(BaseModel):
    """Insert a new structural section span by measure boundaries."""

    id: str | None = None
    label: str
    start_measure: int
    end_measure: int
    form_letter: str = ""
    recommended_visual_focus: VisualFocusMode = "melody_contour"


class KeyRegionOverride(BaseModel):
    """User-defined local tonal center across a measure range."""

    start_measure: int
    end_measure: int
    tonic: str
    mode: str = "major"


class OverridesPatch(BaseModel):
    """Non-destructive user corrections applied on top of cached MIR output."""

    global_key: KeyInfo | None = None
    bpm_global: float | None = None
    genre_profile: str | None = None
    time_signature: str | None = None
    pickup_beats: int | None = Field(default=None, ge=0)
    downbeat_offset_sec: float | None = Field(default=None, ge=0.0)
    key_regions: list[KeyRegionOverride] | None = None
    chords: list[ChordOverride] = Field(default_factory=list)
    add_chords: list[ChordAddOverride] = Field(default_factory=list)
    sections: list[SectionOverride] = Field(default_factory=list)
    add_sections: list[SectionAddOverride] = Field(default_factory=list)


def _parse_time_signature(ts: str) -> tuple[int, int]:
    """Parse '3/4' -> (3, 4), falling back to (4, 4)."""
    try:
        num_s, den_s = ts.strip().split("/", 1)
        num = max(1, min(12, int(num_s)))
        den = int(den_s) if int(den_s) in {2, 4, 8, 16} else 4
        return num, den
    except (ValueError, AttributeError):
        return 4, 4


def _measure_bounds(patched: MusicalIR, measure_num: int) -> tuple[float, float]:
    """Return `(start_sec, end_sec)` for a measure number using timeline or BPM fallback."""
    for m in patched.timeline.measures:
        if m.number == measure_num:
            return m.start_sec, m.end_sec
    bpb = max(patched.timeline.beats_per_bar, 1)
    bar_sec = (60.0 / max(patched.metadata.bpm_global, 30.0)) * bpb
    start = max(0.0, (measure_num - 1) * bar_sec)
    return round(start, 3), round(start + bar_sec, 3)


def _locate_measure_beat(
    measures: list[MeasureInfo],
    time_sec: float,
    bpb: int,
) -> tuple[int, float]:
    """Map a timestamp in seconds to `(measure_number, 1-indexed beat)`."""
    if not measures:
        return 1, 1.0
    for m in measures:
        if m.start_sec - 1e-4 <= time_sec < m.end_sec - 1e-4:
            dur = max(m.end_sec - m.start_sec, 1e-4)
            frac = max(0.0, (time_sec - m.start_sec) / dur)
            beat = 1.0 + frac * bpb
            return m.number, round(min(float(bpb) + 0.99, beat), 2)
    if time_sec < measures[0].start_sec:
        return measures[0].number, 1.0
    last = measures[-1]
    return last.number, 1.0


def _regrid_timeline(
    patched: MusicalIR,
    *,
    time_signature: str | None,
    pickup_beats: int | None,
    downbeat_offset_sec: float | None,
) -> None:
    """Rebuild beats and measures when meter, pickup, or downbeat offset is overridden."""
    if time_signature is not None:
        bpb, den = _parse_time_signature(time_signature)
        patched.metadata.time_signature = f"{bpb}/{den}"
        patched.timeline.beats_per_bar = bpb
        patched.timeline.meter_confidence = 1.0
    else:
        bpb = patched.timeline.beats_per_bar

    beat_sec = 60.0 / max(patched.metadata.bpm_global, 30.0)
    duration = max(
        patched.metadata.duration_sec,
        patched.timeline.measures[-1].end_sec if patched.timeline.measures else 0.0,
        beat_sec * bpb,
    )

    if downbeat_offset_sec is not None:
        # Build a clean beat grid anchored at the user-supplied bar-1 downbeat timestamp
        downbeat = max(0.0, float(downbeat_offset_sec))
        pre_beats: list[float] = []
        if pickup_beats is not None:
            p_count = min(int(pickup_beats), max(bpb - 1, 0))
            for k in range(p_count, 0, -1):
                bt = downbeat - k * beat_sec
                if bt >= -1e-4:
                    pre_beats.append(max(0.0, round(bt, 4)))
        else:
            # Infer pickup beats fitting strictly before the bar-1 downbeat
            t_back = downbeat - beat_sec
            while t_back >= -1e-4 and len(pre_beats) < max(bpb - 1, 0):
                pre_beats.append(max(0.0, round(t_back, 4)))
                t_back -= beat_sec
            pre_beats.reverse()
            p_count = len(pre_beats)

        post_beats: list[float] = []
        t_cur = downbeat
        while t_cur < duration - 1e-4:
            post_beats.append(round(t_cur, 4))
            t_cur += beat_sec
        beat_times = pre_beats + post_beats
        patched.timeline.pickup_beats = p_count
        patched.timeline.downbeat_confidence = 1.0
    else:
        p_count = int(pickup_beats) if pickup_beats is not None else patched.timeline.pickup_beats
        p_count = min(max(0, p_count), max(bpb - 1, 0))
        patched.timeline.pickup_beats = p_count
        if pickup_beats is not None:
            patched.timeline.downbeat_confidence = 1.0
        if patched.timeline.beats:
            beat_times = [b.time_sec for b in patched.timeline.beats]
        else:
            beat_times = []
            t_cur = 0.0
            while t_cur < duration - 1e-4:
                beat_times.append(round(t_cur, 4))
                t_cur += beat_sec

    if not beat_times:
        return

    new_beats: list[BeatEvent] = []
    new_measures: list[MeasureInfo] = []
    ts_str = patched.metadata.time_signature

    # Pickup measure (measure 0) if p_count > 0
    if p_count > 0 and len(beat_times) > p_count:
        for i in range(p_count):
            new_beats.append(
                BeatEvent(
                    index=i,
                    time_sec=beat_times[i],
                    measure=0,
                    beat_in_measure=(bpb - p_count) + i + 1,
                    is_downbeat=False,
                )
            )
        new_measures.append(
            MeasureInfo(
                number=0,
                start_sec=round(beat_times[0], 3),
                end_sec=round(beat_times[p_count], 3),
                time_signature=ts_str,
                key=patched.key_for_measure(0).label,
                is_pickup=True,
            )
        )

    full_beats = beat_times[p_count:]
    for rel_idx, bt in enumerate(full_beats):
        m_num = (rel_idx // bpb) + 1
        b_in_m = (rel_idx % bpb) + 1
        new_beats.append(
            BeatEvent(
                index=p_count + rel_idx,
                time_sec=bt,
                measure=m_num,
                beat_in_measure=b_in_m,
                is_downbeat=(b_in_m == 1),
            )
        )

    total_full_bars = (len(full_beats) + bpb - 1) // bpb
    for bar_idx in range(total_full_bars):
        start_i = bar_idx * bpb
        end_i = (bar_idx + 1) * bpb
        m_start = full_beats[start_i]
        m_end = full_beats[end_i] if end_i < len(full_beats) else max(duration, m_start + beat_sec * bpb)
        m_num = bar_idx + 1
        new_measures.append(
            MeasureInfo(
                number=m_num,
                start_sec=round(m_start, 3),
                end_sec=round(m_end, 3),
                time_signature=ts_str,
                key=patched.key_for_measure(m_num).label,
                is_pickup=False,
            )
        )

    patched.timeline.beats = new_beats
    patched.timeline.measures = new_measures

    # Re-align chords, notes, and sections onto the updated bar grid
    for chord in patched.harmony:
        m_num, beat_pos = _locate_measure_beat(new_measures, chord.start_sec, bpb)
        chord.measure = m_num
        chord.beat = beat_pos
    for track in patched.tracks:
        for n in track.notes:
            m_num, beat_pos = _locate_measure_beat(new_measures, n.start_sec, bpb)
            n.measure = m_num
            n.beat = beat_pos
    for sec in patched.sections:
        s_m, _ = _locate_measure_beat(new_measures, sec.start_sec, bpb)
        e_m, _ = _locate_measure_beat(new_measures, max(sec.start_sec, sec.end_sec - 0.05), bpb)
        sec.start_measure = s_m
        sec.end_measure = max(s_m, e_m)


def _sync_chord_symbol_fields(chord: ChordEvent, symbol: str, explicit_bass: str | None = None) -> None:
    """Re-parse root, quality, bass, and pitch_classes when a chord symbol is overridden."""
    from music_vibe.synth.voicings import parse_chord_symbol as parse_voicing_chord
    from music_vibe.theory.analyzers import parse_chord_symbol as parse_theory_chord

    root, quality, parsed_bass = parse_theory_chord(symbol)
    _, pcs, _ = parse_voicing_chord(symbol)
    chord.symbol = symbol
    chord.root = root
    chord.quality = quality
    chord.bass = explicit_bass if explicit_bass is not None else parsed_bass
    chord.pitch_classes = pcs
    chord.confidence = 1.0
    chord.is_continuation = False


def merge_overrides(existing: OverridesPatch | None, incoming: OverridesPatch) -> OverridesPatch:
    """Merge an incremental OverridesPatch onto an existing one without clobbering earlier edits."""
    if existing is None:
        return deepcopy(incoming)

    merged = deepcopy(existing)
    if incoming.global_key is not None:
        merged.global_key = deepcopy(incoming.global_key)
    if incoming.bpm_global is not None:
        merged.bpm_global = incoming.bpm_global
    if incoming.genre_profile is not None:
        merged.genre_profile = incoming.genre_profile
    if incoming.time_signature is not None:
        merged.time_signature = incoming.time_signature
    if incoming.pickup_beats is not None:
        merged.pickup_beats = incoming.pickup_beats
    if incoming.downbeat_offset_sec is not None:
        merged.downbeat_offset_sec = incoming.downbeat_offset_sec
    if incoming.key_regions is not None:
        merged.key_regions = deepcopy(incoming.key_regions)

    # Merge chord overrides by chord_id
    by_chord_id = {c.chord_id: c for c in merged.chords}
    for co in incoming.chords:
        if co.chord_id in by_chord_id:
            prev = by_chord_id[co.chord_id]
            update_data = co.model_dump(exclude_unset=True)
            for k, v in update_data.items():
                setattr(prev, k, v)
        else:
            merged.chords.append(deepcopy(co))
            by_chord_id[co.chord_id] = merged.chords[-1]

    # Merge chord additions by (measure, rounded beat) or explicit id
    for add in incoming.add_chords:
        matched_idx = next(
            (
                i
                for i, cur in enumerate(merged.add_chords)
                if (add.id and cur.id == add.id)
                or (cur.measure == add.measure and abs(cur.beat - add.beat) < 0.05)
            ),
            None,
        )
        if matched_idx is not None:
            merged.add_chords[matched_idx] = deepcopy(add)
        else:
            merged.add_chords.append(deepcopy(add))

    # Merge section overrides by section_id
    by_sec_id = {s.section_id: s for s in merged.sections}
    for so in incoming.sections:
        if so.section_id in by_sec_id:
            prev = by_sec_id[so.section_id]
            update_data = so.model_dump(exclude_unset=True)
            for k, v in update_data.items():
                setattr(prev, k, v)
        else:
            merged.sections.append(deepcopy(so))
            by_sec_id[so.section_id] = merged.sections[-1]

    # Merge section additions by id or measure span
    for sadd in incoming.add_sections:
        matched_idx = next(
            (
                i
                for i, cur in enumerate(merged.add_sections)
                if (sadd.id and cur.id == sadd.id)
                or (cur.start_measure == sadd.start_measure and cur.end_measure == sadd.end_measure)
            ),
            None,
        )
        if matched_idx is not None:
            merged.add_sections[matched_idx] = deepcopy(sadd)
        else:
            merged.add_sections.append(deepcopy(sadd))

    return merged


def apply_overrides(ir: MusicalIR, overrides: OverridesPatch | None) -> MusicalIR:
    """Return a new MusicalIR with user overrides applied without mutating cached IR."""
    if overrides is None:
        return ir

    patched = deepcopy(ir)
    if overrides.bpm_global is not None:
        patched.metadata.bpm_global = overrides.bpm_global
    if overrides.genre_profile is not None:
        patched.metadata.genre_profile = overrides.genre_profile

    # 1. Timeline / meter / pickup / downbeat re-gridding (before measure-indexed edits)
    if (
        overrides.time_signature is not None
        or overrides.pickup_beats is not None
        or overrides.downbeat_offset_sec is not None
    ):
        _regrid_timeline(
            patched,
            time_signature=overrides.time_signature,
            pickup_beats=overrides.pickup_beats,
            downbeat_offset_sec=overrides.downbeat_offset_sec,
        )

    # 2. Global key & local key regions
    if overrides.global_key is not None:
        old_label = patched.metadata.global_key.label
        patched.metadata.global_key = overrides.global_key
        # Regions that inherited the (mis-detected) global key follow the user's correction
        for region in patched.key_regions:
            if region.label == old_label:
                region.tonic = overrides.global_key.tonic
                region.mode = overrides.global_key.mode
                region.confidence = None
        new_label = overrides.global_key.label
        for measure in patched.timeline.measures:
            if measure.key == old_label:
                measure.key = new_label
        for chord in patched.harmony:
            if chord.key_context == old_label:
                chord.key_context = new_label

    if overrides.key_regions is not None:
        new_regions: list[KeyRegion] = []
        for kr in sorted(overrides.key_regions, key=lambda r: (r.start_measure, r.end_measure)):
            s_sec, _ = _measure_bounds(patched, kr.start_measure)
            _, e_sec = _measure_bounds(patched, kr.end_measure)
            new_regions.append(
                KeyRegion(
                    start_measure=kr.start_measure,
                    end_measure=max(kr.start_measure, kr.end_measure),
                    start_sec=s_sec,
                    end_sec=max(s_sec, e_sec),
                    tonic=kr.tonic,
                    mode=kr.mode,
                    confidence=1.0,
                )
            )
        patched.key_regions = new_regions
        for measure in patched.timeline.measures:
            measure.key = patched.key_for_measure(measure.number).label
        for chord in patched.harmony:
            chord.key_context = patched.key_for_measure(chord.measure).label

    # 3. Existing chord edits / deletions
    deleted_chord_ids: set[str] = set()
    chord_map = {c.id: c for c in patched.harmony}
    bpb = max(patched.timeline.beats_per_bar, 1)
    for co in overrides.chords:
        target = chord_map.get(co.chord_id)
        if target is None:
            continue
        if co.delete:
            deleted_chord_ids.add(co.chord_id)
            continue
        if co.symbol is not None:
            _sync_chord_symbol_fields(target, co.symbol, explicit_bass=co.bass)
        elif co.bass is not None:
            target.bass = co.bass
        if co.beat is not None:
            m_start, m_end = _measure_bounds(patched, target.measure)
            beat_sec = max((m_end - m_start) / bpb, 0.05)
            target.beat = co.beat
            target.start_sec = round(m_start + max(0.0, co.beat - 1.0) * beat_sec, 3)
        if co.duration_beats is not None:
            m_start, m_end = _measure_bounds(patched, target.measure)
            beat_sec = max((m_end - m_start) / bpb, 0.05)
            target.duration_beats = co.duration_beats
            target.end_sec = round(target.start_sec + co.duration_beats * beat_sec, 3)
        if co.roman_numeral is not None:
            target.roman_numeral = co.roman_numeral
        if co.recommended_scale is not None:
            target.recommended_scale = co.recommended_scale

    if deleted_chord_ids:
        patched.harmony = [c for c in patched.harmony if c.id not in deleted_chord_ids]

    # 4. Chord additions & mid-bar splits
    for idx, add in enumerate(overrides.add_chords):
        m_start, m_end = _measure_bounds(patched, add.measure)
        beat_sec = max((m_end - m_start) / bpb, 0.05)
        new_start = round(m_start + max(0.0, add.beat - 1.0) * beat_sec, 3)

        if add.split_existing:
            for existing_c in patched.harmony:
                if (
                    existing_c.measure == add.measure
                    and existing_c.start_sec <= new_start - 1e-4
                    and existing_c.end_sec > new_start + 1e-4
                ):
                    existing_c.end_sec = new_start
                    existing_c.duration_beats = round(max(0.25, (new_start - existing_c.start_sec) / beat_sec), 3)

        if add.duration_beats is not None:
            new_end = round(new_start + add.duration_beats * beat_sec, 3)
            dur_beats = add.duration_beats
        else:
            later = [
                c.start_sec
                for c in patched.harmony
                if c.measure == add.measure and c.start_sec > new_start + 1e-4
            ]
            new_end = round(min(later) if later else m_end, 3)
            dur_beats = round(max(0.25, (new_end - new_start) / beat_sec), 3)

        new_id = add.id or f"ch_ovr_{add.measure}_{round(add.beat * 10)}_{idx}"
        new_chord = ChordEvent(
            id=new_id,
            measure=add.measure,
            beat=add.beat,
            start_sec=new_start,
            end_sec=max(new_start + 0.05, new_end),
            symbol=add.symbol,
            root="C",
            quality="maj",
            bass=add.bass,
            roman_numeral=add.roman_numeral or "",
            key_context=patched.key_for_measure(add.measure).label,
            recommended_scale=add.recommended_scale,
            duration_beats=dur_beats,
            confidence=1.0,
        )
        _sync_chord_symbol_fields(new_chord, add.symbol, explicit_bass=add.bass)
        patched.harmony.append(new_chord)

    if overrides.chords or overrides.add_chords:
        patched.harmony.sort(key=lambda c: (c.measure, c.beat, c.start_sec))

    # 5. Section edits, boundary shifts, deletions & additions
    deleted_sec_ids: set[str] = set()
    section_map = {s.id: s for s in patched.sections}
    for so in overrides.sections:
        target = section_map.get(so.section_id)
        if target is None:
            continue
        if so.delete:
            deleted_sec_ids.add(so.section_id)
            continue
        if so.label is not None:
            target.label = so.label
        if so.start_measure is not None:
            target.start_measure = so.start_measure
            target.start_sec = _measure_bounds(patched, so.start_measure)[0]
        if so.end_measure is not None:
            target.end_measure = max(target.start_measure, so.end_measure)
            target.end_sec = _measure_bounds(patched, target.end_measure)[1]
        if so.form_letter is not None:
            target.form_letter = so.form_letter
        if so.recommended_visual_focus is not None:
            target.recommended_visual_focus = so.recommended_visual_focus

    if deleted_sec_ids:
        patched.sections = [s for s in patched.sections if s.id not in deleted_sec_ids]

    for idx, sadd in enumerate(overrides.add_sections):
        s_m = sadd.start_measure
        e_m = max(s_m, sadd.end_measure)
        s_sec = _measure_bounds(patched, s_m)[0]
        e_sec = _measure_bounds(patched, e_m)[1]
        patched.sections.append(
            SectionInfo(
                id=sadd.id or f"sec_ovr_{s_m}_{e_m}_{idx}",
                label=sadd.label,
                start_measure=s_m,
                end_measure=e_m,
                start_sec=s_sec,
                end_sec=max(s_sec, e_sec),
                recommended_visual_focus=sadd.recommended_visual_focus,
                form_letter=sadd.form_letter,
            )
        )

    if overrides.sections or overrides.add_sections:
        patched.sections.sort(key=lambda s: (s.start_measure, s.start_sec))

    return patched

