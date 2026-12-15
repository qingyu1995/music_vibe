"""Jazz genre profile — extended/altered harmony, swing grid, conditional vocal analysis."""

from music_vibe.profiles.base import GenreProfile

JAZZ_PROFILE = GenreProfile(
    id="jazz",
    display_name="Jazz",
    description=(
        "Swing, bebop, modal, and contemporary jazz: ii-V-I turnarounds, tritone substitutions, "
        "extended/altered chords, chord-scale relationships, head/solo form, and vocal jazz phrasing."
    ),
    stem_roles=("lead", "vocals", "piano", "guitar", "bass", "drums"),
    quantize_grid=3,
    swing_expected=True,
    chord_vocabulary="jazz_full",
    vocal_analysis_mode="conditional",
    default_notation="western",
    supported_notations=(
        "western",
        "jianpu",
        "guitar_tab",
        "dual_western_jianpu",
        "dual_western_tab",
    ),
    analyzer_passes=(
        "key_mode",
        "key_center_modulation",
        "functional_harmony",
        "jazz_harmony",
        "progression_pattern",
        "melodic_contour",
        "motif_detection",
        "form_phrase",
        "arrangement",
        "vocal_performance",
    ),
    default_visual_focus="chord_voicing",
    essay_focus_points=(
        "Head/Solo form architecture (AABA, 12-Bar Blues, Rhythm Changes)",
        "ii-V-I chains, tritone substitutions, backdoor dominants, and key center shifts",
        "Chord-scale mapping (Dorian, Mixolydian, Lydian Dominant, Altered) and guide tones",
        "Swing feel, syncopation, and (when vocals present) vocal jazz phrasing and scatting",
    ),
)
