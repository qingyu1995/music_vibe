"""Video Draft & Timeline Storyboard schema (internal format rendered via visual UI)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from music_vibe.theory.ir import NotationFormat, VisualFocusMode


class VideoConfig(BaseModel):
    """Video render configuration — defaults to 4K UHD (3840x2160)."""

    resolution: Literal["3840x2160", "1920x1080"] = "3840x2160"
    fps: Literal[30, 60] = 30
    theme: Literal["warm_studio", "midnight_studio", "concert_ivory"] = "warm_studio"
    default_notation_mode: NotationFormat = "dual_western_jianpu"
    show_progression_strip: bool = True
    show_roman_numerals: bool = True
    show_chord_scales: bool = True
    show_vocal_hud: bool = True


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
    highlight_measures: list[int] = Field(default_factory=list)


class QAComparisonOption(BaseModel):
    label: str  # e.g. "Original (A): B7(#11)"
    chord_symbol: str
    pitch_classes: list[str] = Field(default_factory=list)
    audio_clip_path: str | None = None


class QAComparisonSegment(BaseModel):
    """Pause-and-Compare insert generated from a user's question during the Draft Session."""

    id: str
    anchor_measure: int
    trigger_sec: float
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
