"""Built-in GenreProfiles and default registry accessor."""

from music_vibe.profiles.base import GenreProfile, GenreProfileRegistry
from music_vibe.profiles.jazz import JAZZ_PROFILE
from music_vibe.profiles.pop import MODERN_POP_PROFILE


def create_default_profile_registry() -> GenreProfileRegistry:
    registry = GenreProfileRegistry()
    registry.register(MODERN_POP_PROFILE)
    registry.register(JAZZ_PROFILE)
    return registry


default_profile_registry = create_default_profile_registry()

__all__ = [
    "JAZZ_PROFILE",
    "MODERN_POP_PROFILE",
    "GenreProfile",
    "GenreProfileRegistry",
    "create_default_profile_registry",
    "default_profile_registry",
]
