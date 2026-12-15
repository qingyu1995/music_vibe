"""Modern Pop genre profile — vocal performance enabled by default."""

from music_vibe.profiles.base import GenreProfile

MODERN_POP_PROFILE = GenreProfile(
    id="modern_pop",
    display_name="Modern Pop",
    description=(
        "Contemporary pop/vocal music: verse-chorus form, hook construction, chord loops, "
        "modal borrowing, guitar/keys accompaniment, and full vocal performance analysis."
    ),
    stem_roles=("vocals", "bass", "guitar", "other", "drums"),
    quantize_grid=4,
    swing_expected=False,
    chord_vocabulary="pop_extended",
    vocal_analysis_mode="default_on",
    default_notation="dual_western_jianpu",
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
        "modal_interchange",
        "progression_pattern",
        "melodic_contour",
        "motif_detection",
        "form_phrase",
        "arrangement",
        "vocal_performance",
    ),
    default_visual_focus="vocal_performance",
    essay_focus_points=(
        "Section energy arc (Intro -> Verse -> Pre-Chorus -> Chorus -> Bridge)",
        "Recognized chord loops, borrowed chords, and modal interchange",
        "Melodic hook intervals, syncopation, and groove density",
        "Vocal performance: pitch accuracy, vibrato, belting/falsetto register shifts, and phrasing",
    ),
)
