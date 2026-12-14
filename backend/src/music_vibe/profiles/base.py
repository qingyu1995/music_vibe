"""GenreProfile specification and extensible registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from music_vibe.theory.ir import NotationFormat, VisualFocusMode


@dataclass(frozen=True)
class GenreProfile:
    """Declarative configuration that adapts MIR, theory, notation, essay, and video to a genre."""

    id: str
    display_name: str
    description: str
    stem_roles: tuple[str, ...]
    quantize_grid: Literal[3, 4]  # 4 = straight 16ths, 3 = triplet/swing 8ths
    swing_expected: bool
    chord_vocabulary: Literal["pop_extended", "jazz_full", "classical_triads"]
    vocal_analysis_mode: Literal["default_on", "conditional", "off"]
    default_notation: NotationFormat
    supported_notations: tuple[NotationFormat, ...]
    analyzer_passes: tuple[str, ...]
    default_visual_focus: VisualFocusMode
    essay_focus_points: tuple[str, ...] = field(default_factory=tuple)


class GenreProfileRegistry:
    """Registry allowing new genres (Classical, Rock, R&B, Folk, etc.) to plug in cleanly."""

    def __init__(self) -> None:
        self._profiles: dict[str, GenreProfile] = {}

    def register(self, profile: GenreProfile, *, overwrite: bool = False) -> None:
        if profile.id in self._profiles and not overwrite:
            raise ValueError(f"GenreProfile '{profile.id}' is already registered.")
        self._profiles[profile.id] = profile

    def get(self, profile_id: str) -> GenreProfile:
        if profile_id not in self._profiles:
            available = ", ".join(sorted(self._profiles))
            raise KeyError(f"Unknown genre profile '{profile_id}'. Available: {available}")
        return self._profiles[profile_id]

    def list_profiles(self) -> list[GenreProfile]:
        return list(self._profiles.values())

    def has(self, profile_id: str) -> bool:
        return profile_id in self._profiles
