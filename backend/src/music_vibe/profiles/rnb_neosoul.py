"""R&B / Neo-Soul genre profile — extended 9th/13th voicings, pocket groove, expressive vocals."""

from music_vibe.profiles.base import GenreProfile

RNB_NEOSOUL_PROFILE = GenreProfile(
    id="rnb_neosoul",
    display_name="R&B / Neo-Soul",
    description=(
        "Contemporary R&B and Neo-Soul: lush maj9/m9/13th voicings, gospel-inflected secondary "
        "dominants and modal borrowing, laid-back pocket groove, and expressive vocal runs/melisma."
    ),
    stem_roles=("vocals", "keys", "guitar", "bass", "drums"),
    quantize_grid=4,
    swing_expected=True,
    chord_vocabulary="jazz_full",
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
        "neosoul_voicing",
        "progression_pattern",
        "melodic_contour",
        "motif_detection",
        "form_phrase",
        "arrangement",
        "vocal_performance",
    ),
    default_visual_focus="vocal_performance",
    essay_focus_points=(
        "Lush extended harmony (maj9, m9, 13th voicings) and smooth inner-voice leading",
        "Neo-Soul / Gospel turnarounds, stepwise diatonic descents (IVmaj7-iii7-ii7-I), and borrowed color",
        "Laid-back pocket groove, behind-the-beat syncopation, and Rhodes/guitar comping interplay",
        "Vocal artistry: melismatic runs, register shifts (chest/mix/falsetto), vibrato, and dynamic phrasing",
    ),
)
