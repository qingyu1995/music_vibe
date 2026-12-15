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
    roman_numeral: str | None = None
    recommended_scale: str | None = None


class SectionOverride(BaseModel):
    section_id: str
    label: str | None = None
    recommended_visual_focus: VisualFocusMode | None = None


class OverridesPatch(BaseModel):
    """Non-destructive user corrections applied on top of cached MIR output."""

    global_key: KeyInfo | None = None
    bpm_global: float | None = None
    genre_profile: str | None = None
    chords: list[ChordOverride] = Field(default_factory=list)
    sections: list[SectionOverride] = Field(default_factory=list)


def apply_overrides(ir: MusicalIR, overrides: OverridesPatch | None) -> MusicalIR:
    """Return a new MusicalIR with user overrides applied without mutating cached IR."""
    if overrides is None:
        return ir

    patched = deepcopy(ir)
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
    if overrides.bpm_global is not None:
        patched.metadata.bpm_global = overrides.bpm_global
    if overrides.genre_profile is not None:
        patched.metadata.genre_profile = overrides.genre_profile

    chord_map = {c.id: c for c in patched.harmony}
    for co in overrides.chords:
        target = chord_map.get(co.chord_id)
        if target is None:
            continue
        if co.symbol is not None:
            target.symbol = co.symbol
        if co.roman_numeral is not None:
            target.roman_numeral = co.roman_numeral
        if co.recommended_scale is not None:
            target.recommended_scale = co.recommended_scale

    section_map = {s.id: s for s in patched.sections}
    for so in overrides.sections:
        target = section_map.get(so.section_id)
        if target is None:
            continue
        if so.label is not None:
            target.label = so.label
        if so.recommended_visual_focus is not None:
            target.recommended_visual_focus = so.recommended_visual_focus

    return patched
