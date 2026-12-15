"""Video Draft & Timeline Storyboard schema (internal format rendered via visual UI)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from music_vibe.theory.ir import NotationFormat, VisualFocusMode

SceneLayoutMode = Literal[
    "piano_roll_spotlight",
    "arrangement_daw",
    "score_spotlight",
    "studio_split",
]


class VideoConfig(BaseModel):
    """Video render configuration — defaults to 4K UHD (3840x2160) cinematic dark studio."""

    resolution: Literal["3840x2160", "1920x1080"] = "3840x2160"
    fps: Literal[30, 60] = 30
    theme: Literal["warm_studio", "midnight_studio", "concert_ivory"] = "midnight_studio"
    language: Literal["en", "zh"] = "en"
    default_notation_mode: NotationFormat = "dual_western_jianpu"
    show_progression_strip: bool = True
    show_roman_numerals: bool = True
    show_chord_scales: bool = True
    show_vocal_hud: bool = True
    intro_duration_sec: float = Field(default=3.0, ge=0.0, le=8.0)
    outro_duration_sec: float = Field(default=4.5, ge=0.0, le=10.0)
    qa_placement: Literal["after_music", "inline"] = "after_music"
    qa_intro_duration_sec: float = Field(default=2.6, ge=0.0, le=6.0)
    hook_tagline: str | None = None
    takeaways: list[str] = Field(default_factory=list)


class SceneSegment(BaseModel):
    """A human-readable scene block on the Visual Storyboard & Timeline."""

    id: str
    section_id: str | None = None
    title: str
    start_measure: int
    end_measure: int
    start_sec: float
    end_sec: float
    notation_mode: NotationFormat = "dual_western_jianpu"
    visual_focus: VisualFocusMode = "melody_contour"
    layout_mode: SceneLayoutMode = "piano_roll_spotlight"
    progression_label: str | None = None


class CalloutItem(BaseModel):
    """A timed, concise theory or vocal performance callout overlay."""

    id: str
    start_sec: float
    end_sec: float
    anchor_measure: int
    category: Literal["overview", "harmony", "melody", "rhythm", "vocal", "instrument"]
    title: str
    body: str
    badge: str | None = None
    highlight_measures: list[int] = Field(default_factory=list)


VoicingStyle = Literal["default", "close", "open_spread", "shell", "quartal", "power", "arpeggio"]
BassPattern = Literal[
    "default",
    "whole_note",
    "half_note",
    "walking",
    "octave_pulse",
    "pedal",
    "syncopated",
    "none",
]
RhythmStyle = Literal[
    "default",
    "sustained_pad",
    "pop_syncopated",
    "jazz_swing",
    "arpeggio_8th",
    "bossa",
    "staccato_chop",
]
ArrangementMode = Literal[
    "default",
    "full",
    "no_melody",
    "bass_and_melody",
    "chords_only",
    "octave_up",
    "octave_down",
]
WhatIfType = Literal["chord_swap", "voicing", "bass_line", "rhythm", "re_orchestration"]


class QAComparisonOption(BaseModel):
    label: str  # e.g. "Original (A): B7(#11)"
    chord_symbol: str
    pitch_classes: list[str] = Field(default_factory=list)
    audio_clip_path: str | None = None
    voicing_style: VoicingStyle = "default"
    bass_pattern: BassPattern = "default"
    rhythm_style: RhythmStyle = "default"
    arrangement_mode: ArrangementMode = "default"
    pedal_bass: str | None = None


class QAComparisonSegment(BaseModel):
    """Pause-and-Compare insert generated from a user's question during the Draft Session."""

    id: str
    anchor_measure: int
    trigger_sec: float
    what_if_type: WhatIfType = "chord_swap"
    question: str
    explanation: str
    original: QAComparisonOption
    alternative: QAComparisonOption
    duration_sec: float = 12.0


class StoryboardDraft(BaseModel):
    version: str = "1.0"
    video_config: VideoConfig = Field(default_factory=VideoConfig)
    scenes: list[SceneSegment] = Field(default_factory=list)
    callouts: list[CalloutItem] = Field(default_factory=list)
    qa_comparisons: list[QAComparisonSegment] = Field(default_factory=list)


class StoryboardValidationReport(BaseModel):
    """Readability-budget and timing check report for a storyboard draft."""

    valid: bool = True
    scene_count: int = 0
    callout_count: int = 0
    qa_insert_count: int = 0
    base_duration_sec: float = 0.0
    effective_duration_sec: float = 0.0
    warnings: list[str] = Field(default_factory=list)


class VideoRenderStatus(BaseModel):
    """Status and metadata for a 4K/1080p MP4 render job."""

    status: Literal["idle", "queued", "rendering", "completed", "failed"] = "idle"
    job_id: str | None = None
    resolution: Literal["3840x2160", "1920x1080"] = "3840x2160"
    fps: Literal[30, 60] = 30
    encoder: str = "libx264"
    engine: str = "remotion"
    progress: float = 0.0
    message: str = "Ready to render"
    output_filename: str | None = None
    file_size_bytes: int | None = None
    duration_sec: float | None = None
    error: str | None = None
