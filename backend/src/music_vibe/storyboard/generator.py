"""Readability-budget auto-storyboard generator, smart focus selector, and validator."""

from __future__ import annotations

from music_vibe.profiles.base import GenreProfile
from music_vibe.storyboard.schema import (
    CalloutItem,
    SceneSegment,
    StoryboardDraft,
    StoryboardValidationReport,
    VideoConfig,
)
from music_vibe.theory.ir import MusicalIR, SectionInfo, VisualFocusMode

MIN_CALLOUT_SEC = 3.5
MAX_CALLOUT_SEC = 7.0
WORDS_PER_SEC = 3.2
MAX_CALLOUT_WORDS = 22
MAX_CALLOUT_CJK_CHARS = 44
MIN_GAP_SEC = 1.5

_SECTION_LABEL_ZH: dict[str, str] = {
    "intro": "前奏",
    "verse": "主歌",
    "pre-chorus": "导歌",
    "chorus": "副歌",
    "bridge": "桥段",
    "outro": "尾奏",
    "solo": "独奏",
    "head": "主题",
}

_FINDING_TITLE_ZH: dict[str, str] = {
    "recognized_progression": "典型和弦进行",
    "modal_interchange": "调式借用和弦",
    "borrowed_chord": "借用和弦",
    "cadence": "终止式",
    "secondary_dominant": "副属和弦",
    "ii_v_i": "ii–V–I 进行",
    "tritone_substitution": "三全音替代",
    "backdoor_dominant": "后门属和弦",
    "neosoul_voicing": "新灵魂乐声部",
    "melodic_contour": "旋律走向",
    "vocal_performance": "人声亮点",
    "modulation": "转调",
    "instrument_entry": "配器加厚 / 乐器进入",
    "texture_breakdown": "织体抽离 / 段落对比",
    "arrangement_climax": "编曲高潮",
    "comping_pattern_shift": "伴奏织体变化",
    "register_stratification": "声部音域分层",
    "form_architecture": "曲式结构",
    "phrase_structure": "乐句结构",
    "melodic_motif": "旋律动机",
    "melodic_sequence": "旋律模进",
}

_VOCAL_TECH_ZH: dict[str, str] = {
    "vibrato": "颤音",
    "pitch_accuracy": "音准",
    "dynamic_peak": "力度高潮",
    "register_shift": "换声区",
    "melisma": "转音花腔",
    "belting": "高音混声",
    "falsetto": "假声",
    "phrasing": "乐句律动",
}


def _is_cjk_char(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff" or "\u3400" <= ch <= "\u4dbf"


def count_reading_units(text: str) -> float:
    """Count reading units across English words and CJK characters (2 CJK chars ~= 1 English word)."""
    cjk_count = 0
    non_cjk_chars: list[str] = []
    for ch in text.strip():
        if _is_cjk_char(ch):
            cjk_count += 1
            non_cjk_chars.append(" ")
        else:
            non_cjk_chars.append(ch)
    latin_words = sum(1 for tok in "".join(non_cjk_chars).split() if any(c.isalnum() for c in tok))
    return latin_words + cjk_count * 0.5


def _trim_callout_body(text: str, max_words: int = MAX_CALLOUT_WORDS) -> str:
    """Keep callout body concise (<= 22 English words or <= 44 Chinese chars) for easy reading."""
    cleaned = text.strip()
    if count_reading_units(cleaned) <= max_words:
        return " ".join(cleaned.split()) if not any(_is_cjk_char(c) for c in cleaned) else cleaned

    # If text contains CJK characters, trim cleanly by reading units
    if any(_is_cjk_char(c) for c in cleaned):
        out: list[str] = []
        units = 0.0
        in_latin_word = False
        for ch in cleaned:
            if _is_cjk_char(ch):
                in_latin_word = False
                if units + 0.5 > max_words:
                    break
                units += 0.5
                out.append(ch)
            elif ch.isalnum():
                if not in_latin_word:
                    if units + 1.0 > max_words:
                        break
                    units += 1.0
                    in_latin_word = True
                out.append(ch)
            else:
                in_latin_word = False
                out.append(ch)
        return "".join(out).rstrip(" ,;:，；：。") + "…"

    words = cleaned.split()
    trimmed = " ".join(words[:max_words]).rstrip(",;:")
    return f"{trimmed}…"


def _localize_scene_title(label: str, is_zh: bool) -> str:
    if not is_zh:
        return label
    low = label.strip().lower()
    for eng, zh in _SECTION_LABEL_ZH.items():
        if low == eng:
            return zh
        if low.startswith(f"{eng} "):
            suffix = label.strip()[len(eng) :].strip()
            return f"{zh} {suffix}"
    return label


def _choose_scene_visual_focus(
    section: SectionInfo,
    ir: MusicalIR,
    profile: GenreProfile,
    previous_focus: VisualFocusMode | None,
) -> VisualFocusMode:
    """Pick the most informative Dynamic Focus Visualizer for a section."""
    # Check if high-importance findings live inside this section
    overlapping_findings = [
        f
        for f in ir.theory_findings
        if f.measure_range[0] <= section.end_measure and f.measure_range[1] >= section.start_measure
    ]
    overlapping_vocals = [
        e
        for e in ir.vocal_analysis.events
        if e.measure_range[0] <= section.end_measure and e.measure_range[1] >= section.start_measure
    ]

    label_lower = section.label.lower()
    if ir.vocal_analysis.present and ("chorus" in label_lower or "bridge" in label_lower) and overlapping_vocals:
        return "vocal_performance"

    if overlapping_findings:
        best = max(overlapping_findings, key=lambda f: f.importance)
        candidate = best.recommended_visual_focus
        if candidate == "vocal_performance" and not ir.vocal_analysis.present:
            candidate = "melody_contour"
        if candidate != previous_focus or len(overlapping_findings) == 1:
            return candidate

    if "solo" in label_lower or "intro" in label_lower or "outro" in label_lower:
        if ir.metadata.has_guitar:
            return "instrument_spotlight"
        return "melody_contour" if previous_focus != "melody_contour" else "rhythm_tempo"

    if ir.metadata.feel.swing_ratio >= 0.56 and previous_focus != "rhythm_tempo":
        return "rhythm_tempo"

    fallback = section.recommended_visual_focus or profile.default_visual_focus
    if fallback == "vocal_performance" and not ir.vocal_analysis.present:
        return "melody_contour"
    return fallback


def build_initial_storyboard(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    language: str = "en",
) -> StoryboardDraft:
    """Create a 4K UHD readability-paced video draft from Canonical IR + GenreProfile."""
    is_zh = language.strip().lower().startswith("zh")
    lang_code = "zh" if is_zh else "en"
    scenes: list[SceneSegment] = []
    prev_focus: VisualFocusMode | None = None

    for idx, section in enumerate(ir.sections):
        prog_label: str | None = None
        for prog in ir.progressions:
            if prog.measure_range[0] <= section.end_measure and prog.measure_range[1] >= section.start_measure:
                prog_label = prog.label
                break

        focus = _choose_scene_visual_focus(section, ir, profile, prev_focus)
        prev_focus = focus

        notation_mode = profile.default_notation
        if focus == "instrument_spotlight" and ir.metadata.has_guitar and "guitar_tab" in profile.supported_notations:
            notation_mode = "dual_western_tab" if "dual_western_tab" in profile.supported_notations else "guitar_tab"

        scenes.append(
            SceneSegment(
                id=f"scene_{idx + 1}",
                section_id=section.id,
                title=_localize_scene_title(section.label, is_zh),
                start_measure=section.start_measure,
                end_measure=section.end_measure,
                start_sec=round(section.start_sec, 2),
                end_sec=round(section.end_sec, 2),
                notation_mode=notation_mode,
                visual_focus=focus,
                progression_label=prog_label,
            )
        )

    # Candidate callouts: combine theory findings + standout vocal events, prioritize by importance
    candidates: list[tuple[float, float, int, int, str, str, str]] = []
    for finding in ir.theory_findings:
        cat = finding.category if finding.category in {"harmony", "melody", "rhythm", "vocal", "instrument"} else "overview"
        callout_title = (
            _FINDING_TITLE_ZH.get(finding.type, finding.type.replace("_", " ").title())
            if is_zh
            else finding.type.replace("_", " ").title()
        )
        candidates.append(
            (
                finding.time_range[0],
                finding.importance,
                finding.measure_range[0],
                finding.measure_range[1],
                cat,
                callout_title,
                _trim_callout_body(finding.summary),
            )
        )

    if ir.vocal_analysis.present:
        for ev in ir.vocal_analysis.events:
            vocal_title = (
                f"人声：{_VOCAL_TECH_ZH.get(ev.technique, ev.technique.replace('_', ' ').title())}"
                if is_zh
                else f"Vocal: {ev.technique.replace('_', ' ').title()}"
            )
            candidates.append(
                (
                    ev.time_range[0],
                    0.82,
                    ev.measure_range[0],
                    ev.measure_range[1],
                    "vocal",
                    vocal_title,
                    _trim_callout_body(ev.critique),
                )
            )

    # Sort chronologically (tie-break by higher importance first)
    candidates.sort(key=lambda c: (c[0], -c[1]))

    track_end = max(ir.metadata.duration_sec, scenes[-1].end_sec if scenes else 8.0)
    callouts: list[CalloutItem] = []
    last_end = -MIN_GAP_SEC

    for start_raw, _imp, m_start, m_end, cat, title, body in candidates:
        word_count = max(1.0, count_reading_units(body))
        required_dur = min(MAX_CALLOUT_SEC, max(MIN_CALLOUT_SEC, word_count / WORDS_PER_SEC + 0.6))
        start = max(0.3, start_raw, last_end + MIN_GAP_SEC)
        if start + MIN_CALLOUT_SEC > track_end + 0.25:
            continue
        end = min(track_end, start + required_dur)
        if end - start < MIN_CALLOUT_SEC:
            continue

        callouts.append(
            CalloutItem(
                id=f"callout_{len(callouts) + 1}",
                start_sec=round(start, 2),
                end_sec=round(end, 2),
                anchor_measure=m_start,
                category=cat,  # type: ignore[arg-type]
                title=title,
                body=body,
                highlight_measures=list(range(m_start, max(m_start, m_end) + 1)),
            )
        )
        last_end = end

    return StoryboardDraft(
        video_config=VideoConfig(
            resolution="3840x2160",
            language=lang_code,  # type: ignore[arg-type]
            default_notation_mode=profile.default_notation,
            show_vocal_hud=ir.vocal_analysis.present,
        ),
        scenes=scenes,
        callouts=callouts,
    )


def compute_effective_duration(draft: StoryboardDraft, base_duration_sec: float) -> float:
    """Total rendered video duration = audio duration + all Pause-and-Compare Q&A inserts."""
    qa_total = sum(max(2.0, qa.duration_sec) for qa in draft.qa_comparisons)
    return round(max(1.0, base_duration_sec) + qa_total, 2)


def validate_storyboard(draft: StoryboardDraft, ir: MusicalIR) -> StoryboardValidationReport:
    """Validate callout readability budget, overlap spacing, and timeline boundaries."""
    warnings: list[str] = []
    sorted_callouts = sorted(draft.callouts, key=lambda c: c.start_sec)

    for idx, c in enumerate(sorted_callouts):
        dur = c.end_sec - c.start_sec
        units = count_reading_units(c.body)
        if units > MAX_CALLOUT_WORDS:
            if any(_is_cjk_char(ch) for ch in c.body):
                warnings.append(
                    f"Callout '{c.title}' is too dense ({round(units * 2)} CJK chars / {units:.1f} units; recommended <= {MAX_CALLOUT_CJK_CHARS} chars)."
                )
            else:
                warnings.append(
                    f"Callout '{c.title}' has {round(units)} words (recommended <= {MAX_CALLOUT_WORDS})."
                )
        if dur < MIN_CALLOUT_SEC - 0.1:
            warnings.append(f"Callout '{c.title}' duration ({dur:.1f}s) is below readability minimum ({MIN_CALLOUT_SEC}s).")
        if idx > 0:
            gap = c.start_sec - sorted_callouts[idx - 1].end_sec
            if gap < 0:
                warnings.append(f"Callout '{c.title}' overlaps previous callout by {abs(gap):.1f}s.")
            elif gap < MIN_GAP_SEC - 0.05:
                warnings.append(f"Callout '{c.title}' gap ({gap:.1f}s) is tighter than {MIN_GAP_SEC}s breathing room.")

    base_dur = round(ir.metadata.duration_sec, 2)
    eff_dur = compute_effective_duration(draft, base_dur)

    return StoryboardValidationReport(
        valid=len(warnings) == 0,
        scene_count=len(draft.scenes),
        callout_count=len(draft.callouts),
        qa_insert_count=len(draft.qa_comparisons),
        base_duration_sec=base_dur,
        effective_duration_sec=eff_dur,
        warnings=warnings,
    )
