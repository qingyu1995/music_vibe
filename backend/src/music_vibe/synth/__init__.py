"""Local audio synthesis for Draft Q&A 'What-If' A/B harmonic comparisons."""

from music_vibe.synth.audio_synth import (
    find_fluidsynth_and_soundfont,
    synthesize_chord_comparison_clip,
    synthesize_ir_excerpt,
    synthesize_qa_comparison_audio,
)
from music_vibe.synth.voicings import (
    build_styled_voicing,
    build_walking_bass_line,
    describe_harmonic_contrast,
    parse_chord_symbol,
)

__all__ = [
    "build_styled_voicing",
    "build_walking_bass_line",
    "describe_harmonic_contrast",
    "find_fluidsynth_and_soundfont",
    "parse_chord_symbol",
    "synthesize_chord_comparison_clip",
    "synthesize_ir_excerpt",
    "synthesize_qa_comparison_audio",
]
