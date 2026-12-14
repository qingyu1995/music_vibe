"""Canonical IR models and composable analysis pass registry."""

from music_vibe.theory.ir import (
    MusicalIR,
    OverridesPatch,
    apply_overrides,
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
    "MusicalIR",
    "OverridesPatch",
    "PassResult",
    "apply_overrides",
    "create_default_analyzer_registry",
    "default_analyzer_registry",
]
