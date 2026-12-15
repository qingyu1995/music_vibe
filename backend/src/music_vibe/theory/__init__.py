"""Canonical IR models and composable analysis pass registry."""

from music_vibe.theory.ir import (
    ChordAddOverride,
    ChordOverride,
    KeyRegionOverride,
    MusicalIR,
    OverridesPatch,
    SectionAddOverride,
    SectionOverride,
    apply_overrides,
    merge_overrides,
)
from music_vibe.theory.registry import (
    AnalysisPass,
    AnalyzerRegistry,
    PassResult,
    create_default_analyzer_registry,
    default_analyzer_registry,
)

__all__ = [
    "AnalysisPass",
    "AnalyzerRegistry",
    "ChordAddOverride",
    "ChordOverride",
    "KeyRegionOverride",
    "MusicalIR",
    "OverridesPatch",
    "PassResult",
    "SectionAddOverride",
    "SectionOverride",
    "apply_overrides",
    "create_default_analyzer_registry",
    "default_analyzer_registry",
    "merge_overrides",
]
