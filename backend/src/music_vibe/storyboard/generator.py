"""Readability-budget auto-storyboard generator, smart focus selector, and validator."""

from __future__ import annotations

from music_vibe.profiles.base import GenreProfile
from music_vibe.storyboard.schema import (
    CalloutItem,
    SceneLayoutMode,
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

_FINDING_BADGE_ZH: dict[str, str] = {
    "recognized_progression": "核心套路",
    "modal_interchange": "借用色彩!",
    "borrowed_chord": "借用和弦!",
    "cadence": "终止解决",
    "authentic_cadence": "正格解决",
    "deceptive_cadence": "阻碍进行",
    "secondary_dominant": "副属离调!",
    "ii_v_i": "ii–V–I",
    "tritone_substitution": "三全音替代",
    "backdoor_dominant": "后门属和弦",
    "melodic_motif": "核心动机",
    "melodic_sequence": "动机模进!",
    "instrument_entry": "新声部进入!",
    "texture_breakdown": "织体留白",
    "arrangement_climax": "高潮满编!",
    "comping_pattern_shift": "织体切换",
    "form_architecture": "曲式结构",
}

_FINDING_BADGE_EN: dict[str, str] = {
    "recognized_progression": "HOOK LOOP",
    "modal_interchange": "BORROWED!",
    "borrowed_chord": "BORROWED!",
    "authentic_cadence": "PAC RESOLVE",
    "deceptive_cadence": "DECEPTIVE",
    "secondary_dominant": "SEC. DOM!",
    "ii_v_i": "ii–V–I",
    "tritone_substitution": "TRITONE SUB",
    "melodic_motif": "MOTIF",
    "melodic_sequence": "SEQUENCE!",
    "instrument_entry": "NEW LAYER!",
    "texture_breakdown": "BREAKDOWN",
    "arrangement_climax": "CLIMAX!",
    "comping_pattern_shift": "GROOVE SHIFT",
    "form_architecture": "FORM ARC",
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


def _choose_scene_layout(
    section: SectionInfo,
    ir: MusicalIR,
    focus: VisualFocusMode,
    idx: int,
    total_scenes: int,
    prev_layout: SceneLayoutMode | None,
) -> SceneLayoutMode:
    """Direct visual camera layout per section so the video breathes across multiple stages."""
    has_arrangement = ir.arrangement.source != "none" and len(ir.arrangement.sections) > 0
    sec_arr = next((a for a in ir.arrangement.sections if a.section_id == section.id), None)

    # Opening section always launches with the flagship Piano-Roll & Voice-Leading spotlight
    if idx == 0:
        return "piano_roll_spotlight"

    # Climax or prominent instrument entry -> full-width DAW multi-track arrangement stage
    if (
        has_arrangement
        and sec_arr is not None
        and (sec_arr.texture == "climax" or (len(sec_arr.entered_layers) > 0 and prev_layout != "arrangement_daw"))
    ):
        return "arrangement_daw"

    if focus == "instrument_spotlight" and has_arrangement and prev_layout != "arrangement_daw":
        return "arrangement_daw"

    # Keep visual language consistently in dark-studio Piano Roll (avoid switching to light Jianpu score sheets)
    return "piano_roll_spotlight"


def _build_hook_tagline(ir: MusicalIR, is_zh: bool) -> str:
    """Compose a concise grounded thesis tagline for the opening Title Hook card."""
    form_letters = "".join(s.form_letter for s in ir.sections if s.form_letter)
    parts: list[str] = []
    if form_letters:
        parts.append(f"{form_letters} 曲式" if is_zh else f"{form_letters} form")
    if ir.motifs:
        parts.append(
            f"{len(ir.motifs)} 组核心旋律动机" if is_zh else f"{len(ir.motifs)} recurring motifs"
        )
    sec_dom_count = sum(1 for c in ir.harmonic_events() if c.secondary_target)
    borrowed_count = sum(1 for f in ir.theory_findings if f.type in {"modal_interchange", "borrowed_chord"})
    if sec_dom_count > 0:
        parts.append(f"{sec_dom_count} 处副属离调" if is_zh else f"{sec_dom_count} secondary dominants")
    if borrowed_count > 0:
        parts.append(f"{borrowed_count} 处同主音借用" if is_zh else f"{borrowed_count} borrowed chords")
    if ir.arrangement.source != "none" and ir.arrangement.detected_roles:
        parts.append(
            f"{len(ir.arrangement.detected_roles)} 轨阶梯编曲"
            if is_zh
            else f"{len(ir.arrangement.detected_roles)}-layer arrangement arc"
        )
    if parts:
        sep = " · "
        return sep.join(parts[:4])
    return (
        f"{ir.metadata.global_key.label} · {round(ir.metadata.bpm_global)} BPM 作曲与编曲拆解"
        if is_zh
        else f"{ir.metadata.global_key.label} · {round(ir.metadata.bpm_global)} BPM Composition & Arrangement Breakdown"
    )


def _build_takeaways(ir: MusicalIR, is_zh: bool) -> list[str]:
    """Assemble 3–4 concise reusable songwriting/arranging takeaways for the Outro Recap card."""
    items: list[str] = []
    if ir.progressions:
        p0 = ir.progressions[0]
        romans = " → ".join(p0.roman_sequence[:4])
        items.append(
            f"和声骨架：{p0.label}（{romans}），通过转位低音增强流畅度"
            if is_zh
            else f"Harmonic engine: {p0.label} ({romans}) with smooth bass voice-leading"
        )
    if any(c.secondary_target for c in ir.harmonic_events()):
        sd = next(c for c in ir.harmonic_events() if c.secondary_target)
        items.append(
            f"拍级离调：第 {sd.measure} 小节切入 {sd.symbol}（{sd.roman_numeral}），瞬间拉升推进张力"
            if is_zh
            else f"Beat-level tonicization: {sd.symbol} ({sd.roman_numeral}) at m.{sd.measure} adds forward pull"
        )
    if any(f.type in {"modal_interchange", "borrowed_chord"} for f in ir.theory_findings):
        bf = next(f for f in ir.theory_findings if f.type in {"modal_interchange", "borrowed_chord"})
        items.append(
            f"明暗对比：第 {bf.measure_range[0]} 小节借用同主音小调色彩，反衬主和弦明亮释放"
            if is_zh
            else f"Modal contrast: borrowed color at m.{bf.measure_range[0]} brightens the tonic release"
        )
    if ir.motifs:
        m0 = ir.motifs[0]
        items.append(
            f"动机经济性：{m0.label} 全曲再现 {len(m0.occurrences)} 次（模进/移调/八度升华）"
            if is_zh
            else f"Motivic economy: {m0.label} recurs {len(m0.occurrences)}× via sequence & transposition"
        )
    if ir.arrangement.source != "none" and len(ir.arrangement.sections) >= 2:
        items.append(
            f"阶梯加法配器：能量从 {ir.arrangement.energy_arc[0]:.2f} 逐段推升至 {max(ir.arrangement.energy_arc):.2f} 满编高潮"
            if is_zh
            else f"Additive layering: arrangement density builds from {ir.arrangement.energy_arc[0]:.2f} to {max(ir.arrangement.energy_arc):.2f} climax"
        )
    return items[:4]


def build_initial_storyboard(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    language: str = "en",
) -> StoryboardDraft:
    """Create a 4K UHD readability-paced multi-layout video draft from Canonical IR + GenreProfile."""
    is_zh = language.strip().lower().startswith("zh")
    lang_code = "zh" if is_zh else "en"
    scenes: list[SceneSegment] = []
    prev_focus: VisualFocusMode | None = None
    prev_layout: SceneLayoutMode | None = None
    total_sections = len(ir.sections)

    for idx, section in enumerate(ir.sections):
        prog_label: str | None = None
        for prog in ir.progressions:
            if prog.measure_range[0] <= section.end_measure and prog.measure_range[1] >= section.start_measure:
                prog_label = prog.label
                break

        focus = _choose_scene_visual_focus(section, ir, profile, prev_focus)
        layout = _choose_scene_layout(section, ir, focus, idx, total_sections, prev_layout)
        prev_focus = focus
        prev_layout = layout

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
                layout_mode=layout,
                progression_label=prog_label,
            )
        )

    # Candidate callouts: combine theory findings + standout vocal events, prioritize by importance
    candidates: list[tuple[float, float, int, int, str, str, str, str | None]] = []
    for finding in ir.theory_findings:
        cat = finding.category if finding.category in {"harmony", "melody", "rhythm", "vocal", "instrument"} else "overview"
        callout_title = (
            _FINDING_TITLE_ZH.get(finding.type, finding.type.replace("_", " ").title())
            if is_zh
            else finding.type.replace("_", " ").title()
        )
        badge = (
            _FINDING_BADGE_ZH.get(finding.type) if is_zh else _FINDING_BADGE_EN.get(finding.type)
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
                badge,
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
                    "人声高光" if is_zh else "VOCAL PEAK",
                )
            )

    # Sort chronologically (tie-break by higher importance first)
    candidates.sort(key=lambda c: (c[0], -c[1]))

    track_end = max(ir.metadata.duration_sec, scenes[-1].end_sec if scenes else 8.0)
    callouts: list[CalloutItem] = []
    last_end = -MIN_GAP_SEC

    for start_raw, _imp, m_start, m_end, cat, title, body, badge in candidates:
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
                badge=badge,
                highlight_measures=list(range(m_start, max(m_start, m_end) + 1)),
            )
        )
        last_end = end

    return StoryboardDraft(
        video_config=VideoConfig(
            resolution="3840x2160",
            theme="midnight_studio",
            language=lang_code,  # type: ignore[arg-type]
            default_notation_mode=profile.default_notation,
            show_vocal_hud=ir.vocal_analysis.present,
            intro_duration_sec=3.0,
            outro_duration_sec=4.5,
            hook_tagline=_build_hook_tagline(ir, is_zh),
            takeaways=_build_takeaways(ir, is_zh),
        ),
        scenes=scenes,
        callouts=callouts,
    )


def compute_effective_duration(draft: StoryboardDraft, base_duration_sec: float) -> float:
    """Total rendered video duration = intro + audio + optional QA lab intro + Q&A inserts + outro."""
    intro_dur = max(0.0, float(draft.video_config.intro_duration_sec or 0.0))
    outro_dur = max(0.0, float(draft.video_config.outro_duration_sec or 0.0))
    qa_intro_dur = (
        max(0.0, float(draft.video_config.qa_intro_duration_sec or 0.0))
        if draft.qa_comparisons and draft.video_config.qa_placement == "after_music"
        else 0.0
    )
    qa_total = sum(max(2.0, qa.duration_sec) for qa in draft.qa_comparisons)
    return round(intro_dur + max(1.0, base_duration_sec) + qa_intro_dur + qa_total + outro_dur, 2)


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
