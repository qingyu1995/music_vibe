"""Video Draft Storyboard schema, readability-budget generator, and validator."""

from music_vibe.storyboard.generator import (
    MAX_CALLOUT_WORDS,
    MIN_CALLOUT_SEC,
    MIN_GAP_SEC,
    build_initial_storyboard,
    compute_effective_duration,
    validate_storyboard,
)
from music_vibe.storyboard.schema import (
    CalloutItem,
    QAComparisonOption,
    QAComparisonSegment,
    SceneSegment,
    StoryboardDraft,
    StoryboardValidationReport,
    VideoConfig,
    VideoRenderStatus,
)

__all__ = [
    "MAX_CALLOUT_WORDS",
    "MIN_CALLOUT_SEC",
    "MIN_GAP_SEC",
    "CalloutItem",
    "QAComparisonOption",
    "QAComparisonSegment",
    "SceneSegment",
    "StoryboardDraft",
    "StoryboardValidationReport",
    "VideoConfig",
    "VideoRenderStatus",
    "build_initial_storyboard",
    "compute_effective_duration",
    "validate_storyboard",
]
