"""Local audio synthesis for Draft Q&A 'What-If' A/B harmonic comparisons."""

from music_vibe.synth.audio_synth import (
    find_fluidsynth_and_soundfont,
    synthesize_chord_comparison_clip,
    synthesize_qa_comparison_audio,
)
from music_vibe.synth.voicings import describe_harmonic_contrast, parse_chord_symbol

__all__ = [
    "describe_harmonic_contrast",
    "find_fluidsynth_and_soundfont",
    "parse_chord_symbol",
    "synthesize_chord_comparison_clip",
    "synthesize_qa_comparison_audio",
]
