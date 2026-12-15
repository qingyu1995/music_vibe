"""Pop, Jazz, and Vocal essay rubrics, LLM prompt builder, and grounded deterministic essay renderer."""

from __future__ import annotations

import json
from typing import Any

from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.ir import MusicalIR

DEPTH_GUIDANCE: dict[str, str] = {
    "accessible": (
        "Write in clear, approachable language for music lovers and self-taught players. "
        "Explain theory terms (such as borrowed chords, ii–V–I, or vibrato) intuitively in plain English."
    ),
    "intermediate": (
        "Write for songwriters, gigging musicians, and music theory students. "
        "Balance Roman numeral function, scale/mode names, and practical listening takeaways."
    ),
    "advanced": (
        "Write at conservatory / arranger depth. Analyze voice-leading mechanics, chord-scale tensions "
        "(9ths, #11ths, 13ths, altered dominants), harmonic rhythm, melodic targeting, and vocal acoustics precisely."
    ),
}

DEPTH_GUIDANCE_ZH: dict[str, str] = {
    "accessible": (
        "请使用通俗易懂的简体中文面向音乐爱好者与自学乐手撰写，"
        "用直观的听感语言解释乐理术语（如离调借用和弦、ii–V–I 进行、颤音等）。"
    ),
    "intermediate": (
        "请使用专业且流畅的简体中文面向词曲作者、乐队乐手与乐理学习者撰写，"
        "兼顾罗马数字级数功能、调式音阶与实用听觉亮点。"
    ),
    "advanced": (
        "请使用音乐学院/编曲专业级简体中文撰写，深入剖析声部进行、和弦引申音与和弦音阶"
        "（9音、#11音、13音、变化属和弦）、和声节奏、旋律目标音及人声声学细节。"
    ),
}

_GENRE_DISPLAY_ZH: dict[str, str] = {
    "modern_pop": "现代流行 (Modern Pop)",
    "jazz": "爵士乐 (Jazz)",
    "rnb_neosoul": "R&B / 新灵魂乐 (Neo-Soul)",
}

_FOCUS_ZH: dict[str, str] = {
    "melody_contour": "旋律走向",
    "chord_voicing": "和弦声部",
    "rhythm_tempo": "节奏律动",
    "vocal_performance": "人声表现",
    "instrument_spotlight": "乐器聚焦",
}

_FINDING_TYPE_ZH: dict[str, str] = {
    "recognized_progression": "典型和弦进行",
    "modal_interchange": "同主音调式借用",
    "borrowed_chord": "借用和弦",
    "cadence": "终止式",
    "secondary_dominant": "副属和弦",
    "ii_v_i": "ii–V–I 进行",
    "tritone_substitution": "三全音替代",
    "backdoor_dominant": "后门属和弦",
    "neosoul_voicing": "新灵魂乐延伸和弦声部",
    "melodic_contour": "旋律走向与目标音",
    "vocal_performance": "人声演唱亮点",
}

_SECTION_LABEL_ZH: dict[str, str] = {
    "intro": "前奏 (Intro)",
    "verse": "主歌 (Verse)",
    "pre-chorus": "导歌 (Pre-Chorus)",
    "chorus": "副歌 (Chorus)",
    "bridge": "桥段 (Bridge)",
    "outro": "尾奏 (Outro)",
    "solo": "独奏 (Solo)",
    "head": "主题 (Head)",
}

_VOCAL_TECHNIQUE_ZH: dict[str, str] = {
    "vibrato": "颤音控制",
    "pitch_accuracy": "音准表现",
    "dynamic_peak": "力度高潮",
    "register_shift": "换声区过渡",
    "melisma": "转音花腔",
    "belting": "高音混声/怒音",
    "falsetto": "假声处理",
    "phrasing": "乐句呼吸与律动",
}


def normalize_language(language: str | None) -> str:
    """Normalize language code to 'zh' or 'en'."""
    if not language:
        return "en"
    low = language.strip().lower()
    return "zh" if low.startswith("zh") else "en"


def _localize_section_label_zh(label: str) -> str:
    low = label.strip().lower()
    for eng, zh in _SECTION_LABEL_ZH.items():
        if low == eng:
            return zh
        if low.startswith(f"{eng} "):
            suffix = label.strip()[len(eng) :].strip()
            return f"{zh.split(' ')[0]} {suffix} ({label.strip()})"
    return label


def build_verified_fact_pack(ir: MusicalIR, profile: GenreProfile) -> dict[str, Any]:
    """Assemble a compact, strictly verified ground-truth summary from Canonical IR."""
    max_bar = max(
        (m.number for m in ir.timeline.measures),
        default=max((c.measure for c in ir.harmony), default=1),
    )
    return {
        "title": ir.metadata.title,
        "genre_profile": profile.id,
        "genre_display_name": profile.display_name,
        "key": ir.metadata.global_key.label,
        "bpm": ir.metadata.bpm_global,
        "time_signature": ir.metadata.time_signature,
        "feel": ir.metadata.feel.model_dump(),
        "total_measures": max_bar,
        "duration_sec": ir.metadata.duration_sec,
        "has_vocals": ir.vocal_analysis.present,
        "has_guitar": ir.metadata.has_guitar,
        "sections": [s.model_dump() for s in ir.sections],
        "progressions": [p.model_dump() for p in ir.progressions],
        "harmony": [
            {
                "measure": c.measure,
                "start_sec": c.start_sec,
                "symbol": c.symbol,
                "roman_numeral": c.roman_numeral,
                "function": c.function,
                "jazz_tags": c.jazz_tags,
                "recommended_scale": c.recommended_scale,
            }
            for c in ir.harmony
        ],
        "vocal_analysis": ir.vocal_analysis.model_dump() if ir.vocal_analysis.present else None,
        "theory_findings": [f.model_dump() for f in ir.theory_findings],
    }


def build_essay_rubric(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    depth: str = "intermediate",
    custom_focus: str | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Return a structured genre + vocal rubric used by both Cloud LLMs and Antigravity MCP."""
    depth_key = depth if depth in DEPTH_GUIDANCE else "intermediate"
    lang = normalize_language(language)

    if lang == "zh":
        sections = [
            "1. 音乐概览",
            "2. 曲式与结构演进",
            "3. 和声与和弦进行解析",
            "4. 旋律、节奏与器乐编配",
        ]
        if ir.vocal_analysis.present:
            sections.append("5. 人声演唱表现分析")
            sections.append("6. 导听亮点")
        else:
            sections.append("5. 导听亮点")

        genre_checklist = list(profile.essay_focus_points)
        if profile.id == "jazz":
            genre_checklist.append(
                "请明确解析检测到的 ii–V–I 进行、三全音替代、引导音（Guide Tones）声部连接以及和弦音阶选择。"
            )
        elif profile.id == "modern_pop":
            genre_checklist.append(
                "请明确解析流行和弦套路、同主音调式借用和弦、副歌记忆点（Hook）构建以及段落能量起伏。"
            )

        if ir.vocal_analysis.present:
            genre_checklist.append(
                "必须包含独立的人声演唱表现分析章节：准确引用音域/音区、音准得分、颤音频率与动态高潮乐句。"
            )
        else:
            genre_checklist.append(
                "本曲为纯器乐作品（has_vocals=false）：请勿包含人声演唱表现章节。"
            )

        return {
            "language": "zh",
            "depth": depth_key,
            "depth_guidance": DEPTH_GUIDANCE_ZH[depth_key],
            "required_sections": sections,
            "citation_format": "所有小节引用必须严格使用英文双中括号标签，例如 [[m.1]] 或 [[m.1-4]]，禁止引用超出 1..total_measures 范围的小节。",
            "genre_checklist": genre_checklist,
            "custom_focus": custom_focus,
        }

    sections = [
        "1. At-a-Glance Musical Profile",
        "2. Form & Structural Arc",
        "3. Harmonic & Progression Analysis",
        "4. Melodic, Rhythmic & Instrumental Craft",
    ]
    if ir.vocal_analysis.present:
        sections.append("5. Vocal Performance Analysis")
        sections.append("6. Guided Listening Highlights")
    else:
        sections.append("5. Guided Listening Highlights")

    genre_checklist = list(profile.essay_focus_points)
    if profile.id == "jazz":
        genre_checklist.append(
            "Explicitly explain detected ii–V–I chains, tritone substitutions, guide-tone movement, and chord-scale choices."
        )
    elif profile.id == "modern_pop":
        genre_checklist.append(
            "Explicitly explain Pop chord loops, modal interchange / borrowed chords, hook construction, and energy arc."
        )

    if ir.vocal_analysis.present:
        genre_checklist.append(
            "Dedicated Vocal Performance section required: cite vocal range/tessitura, intonation accuracy, vibrato rate/extent, and dynamic peak phrases."
        )
    else:
        genre_checklist.append(
            "Track is instrumental (has_vocals=false): do NOT include a Vocal Performance section."
        )

    return {
        "language": "en",
        "depth": depth_key,
        "depth_guidance": DEPTH_GUIDANCE[depth_key],
        "required_sections": sections,
        "citation_format": "Always cite measures using exact double-bracket tags like [[m.1]] or [[m.1-4]]. Never cite measures outside 1..total_measures.",
        "genre_checklist": genre_checklist,
        "custom_focus": custom_focus,
    }


def build_essay_prompt(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    depth: str = "intermediate",
    custom_focus: str | None = None,
    language: str = "en",
) -> str:
    """Build a strictly grounded system+user prompt for Gemini, Claude, or Antigravity."""
    lang = normalize_language(language)
    fact_pack = build_verified_fact_pack(ir, profile)
    rubric = build_essay_rubric(ir, profile, depth=depth, custom_focus=custom_focus, language=lang)
    if lang == "zh":
        return (
            "你是一位资深音乐理论家、编曲人兼声乐指导。请严格基于下方的 VERIFIED ANALYSIS JSON，"
            "使用自然、地道、出版级的简体中文撰写一篇乐理与演唱分析文章（Markdown 格式）。\n\n"
            "严格规则：\n"
            "1. 严禁虚构 JSON 中不存在的和弦、调性、BPM、演唱技巧或小节编号。\n"
            f"2. {rubric['citation_format']}\n"
            f"3. 深度要求（{rubric['depth']}）：{rubric['depth_guidance']}\n"
            "4. 必须包含以下二级标题（使用 `##`）：\n   - "
            + "\n   - ".join(rubric["required_sections"])
            + "\n5. 风格与人声分析要点：\n   - "
            + "\n   - ".join(rubric["genre_checklist"])
            + (f"\n6. 用户指定分析重点：{custom_focus}" if custom_focus else "")
            + "\n\nVERIFIED ANALYSIS JSON:\n"
            + json.dumps(fact_pack, indent=2, ensure_ascii=False)
        )
    return (
        "You are an expert music theorist, arranger, and vocal coach. Write a publication-grade Markdown "
        "music theory analysis essay strictly grounded in the VERIFIED ANALYSIS JSON below.\n\n"
        "STRICT RULES:\n"
        "1. Never invent chords, keys, BPMs, vocal techniques, or measure numbers absent from the JSON.\n"
        f"2. {rubric['citation_format']}\n"
        f"3. Depth ({rubric['depth']}): {rubric['depth_guidance']}\n"
        f"4. Required Markdown headings (use `##`):\n   - "
        + "\n   - ".join(rubric["required_sections"])
        + "\n5. Genre & Vocal Checklist:\n   - "
        + "\n   - ".join(rubric["genre_checklist"])
        + (f"\n6. User Custom Focus: {custom_focus}" if custom_focus else "")
        + "\n\nVERIFIED ANALYSIS JSON:\n"
        + json.dumps(fact_pack, indent=2)
    )


def _render_grounded_template_essay_zh(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    depth_key: str,
    custom_focus: str | None,
    generator_name: str,
) -> str:
    """Synthesize a strictly cited Simplified Chinese deterministic essay."""
    max_bar = max((m.number for m in ir.timeline.measures), default=max((c.measure for c in ir.harmony), default=1))
    genre_zh = _GENRE_DISPLAY_ZH.get(profile.id, profile.display_name)
    depth_labels = {"accessible": "通俗易懂", "intermediate": "进阶乐理", "advanced": "音乐学院专业"}
    depth_blurbs = {
        "accessible": "采用直观通俗的听感与乐理表达。",
        "intermediate": "兼顾和声级数分析与实用听觉/演奏要点。",
        "advanced": "已开启专业编曲级和弦音阶与声学细节解析。",
    }

    # 1. Section arc
    section_lines = []
    for s in ir.sections:
        cite = f"[[m.{s.start_measure}-{s.end_measure}]]" if s.end_measure > s.start_measure else f"[[m.{s.start_measure}]]"
        focus_zh = _FOCUS_ZH.get(s.recommended_visual_focus, s.recommended_visual_focus.replace("_", " "))
        section_lines.append(
            f"- **{_localize_section_label_zh(s.label)}** {cite}：时间范围 `{s.start_sec:.1f}s–{s.end_sec:.1f}s`，核心分析与视觉聚焦在「{focus_zh}」。"
        )
    if not section_lines:
        section_lines.append(f"- **主结构段落** [[m.1-{max_bar}]]：贯穿全曲 {max_bar} 个小节的连续和声发展。")

    # 2. Harmonic & Progression analysis
    prog_lines = []
    for p in ir.progressions:
        cite = f"[[m.{p.measure_range[0]}-{p.measure_range[1]}]]" if p.measure_range[1] > p.measure_range[0] else f"[[m.{p.measure_range[0]}]]"
        chords_in_prog = [c for c in ir.harmony if c.progression_id == p.id]
        chord_syms = " → ".join(c.symbol for c in chords_in_prog)
        romans = " → ".join(p.roman_sequence)
        scale_note = ""
        if depth_key == "advanced" and chords_in_prog:
            scales = "、".join(f"{c.symbol} ({c.recommended_scale})" for c in chords_in_prog[:4] if c.recommended_scale)
            scale_note = f" —— 推荐和弦音阶：{scales}。"
        prog_lines.append(f"- **{p.label}** {cite}：`{chord_syms}`（级数 `{romans}`）{scale_note}")

    if not prog_lines and ir.harmony:
        c0 = ir.harmony[0]
        prog_lines.append(f"- 开篇和声在 [[m.{c0.measure}]] 建立于 `{c0.symbol}`（`{c0.roman_numeral}`）。")

    harmony_findings = [f for f in ir.theory_findings if f.category == "harmony" and f.type != "recognized_progression"]
    harmony_notes = []
    for f in harmony_findings:
        cite = f"[[m.{f.measure_range[0]}-{f.measure_range[1]}]]" if f.measure_range[1] > f.measure_range[0] else f"[[m.{f.measure_range[0]}]]"
        ftype = _FINDING_TYPE_ZH.get(f.type, f.type.replace("_", " ").title())
        harmony_notes.append(f"- **{ftype}** {cite}：{f.summary}")

    # 3. Melodic & rhythmic craft
    mel_findings = [f for f in ir.theory_findings if f.category == "melody"]
    feel_desc = (
        f"摇摆律动（Swing 比例 `{ir.metadata.feel.swing_ratio:.2f}`）"
        if ir.metadata.feel.type == "swing"
        else ("平直律动 (Straight)" if ir.metadata.feel.type == "straight" else f"{ir.metadata.feel.type} 律动")
    )
    mel_lines = [
        f"- **速度与律动**：全曲稳定在 **{round(ir.metadata.bpm_global)} BPM**，`{ir.metadata.time_signature}` 拍，呈现{feel_desc}。",
    ]
    if mel_findings:
        for mf in mel_findings:
            cite = f"[[m.{mf.measure_range[0]}-{mf.measure_range[1]}]]" if mf.measure_range[1] > mf.measure_range[0] else f"[[m.{mf.measure_range[0]}]]"
            mel_lines.append(f"- **旋律走向与目标音** {cite}：{mf.summary}")
    elif ir.tracks and ir.tracks[0].notes:
        first_n = ir.tracks[0].notes[0]
        mel_lines.append(
            f"- **主旋律线条**：在 [[m.{first_n.measure}]] 以 `{first_n.pitch_name}` 起音，并与小节网格紧密对齐。"
        )

    if ir.metadata.has_guitar:
        mel_lines.append(
            "- **吉他与伴奏织体**：检测到吉他音域和声织体，已将吉他六线谱（TAB）与和弦指法图同步对齐至小节网格。"
        )

    # 4. Conditional Vocal Performance section
    vocal_section = ""
    guided_num = 5
    if ir.vocal_analysis.present:
        guided_num = 6
        vrange = ir.vocal_analysis.range
        vsum = ir.vocal_analysis.overall_summary
        range_str = f"{vrange.low}–{vrange.high}（核心音区 {vrange.tessitura}）" if vrange else "已检测到人声分轨"
        acc_str = f"{round(vsum.pitch_accuracy_score * 100)}%" if vsum else "暂无"
        vib_str = f"{vsum.vibrato_avg_rate_hz:.1f} Hz" if vsum and vsum.vibrato_avg_rate_hz > 0 else "极轻/直音为主"
        dyn_str = f"{vsum.dynamic_range_db:.1f} dB" if vsum else "暂无"
        ev_lines = []
        for ev in ir.vocal_analysis.events:
            cite = f"[[m.{ev.measure_range[0]}-{ev.measure_range[1]}]]" if ev.measure_range[1] > ev.measure_range[0] else f"[[m.{ev.measure_range[0]}]]"
            tech_zh = _VOCAL_TECHNIQUE_ZH.get(ev.technique, ev.technique.replace("_", " ").title())
            ev_lines.append(f"- **{tech_zh}** {cite}：{ev.critique}")
        vocal_section = (
            "\n## 5. 人声演唱表现分析\n"
            f"- **音域与核心音区**：{range_str}\n"
            f"- **音准表现**：{acc_str} | **平均颤音频率**：{vib_str} | **动态范围**：{dyn_str}\n\n"
            + ("\n".join(ev_lines) if ev_lines else f"- 已在 [[m.1-{max_bar}]] 全程追踪主唱人声表现。")
            + "\n"
        )

    # 5. Guided Listening Highlights
    highlights = sorted(ir.theory_findings, key=lambda x: (x.measure_range[0], -x.importance))[:5]
    highlight_lines = []
    for h in highlights:
        cite = f"[[m.{h.measure_range[0]}-{h.measure_range[1]}]]" if h.measure_range[1] > h.measure_range[0] else f"[[m.{h.measure_range[0]}]]"
        htype = _FINDING_TYPE_ZH.get(h.type, h.type.replace("_", " ").title())
        highlight_lines.append(f"- {cite} **{htype}**：{h.summary}")
    if not highlight_lines:
        highlight_lines.append(f"- [[m.1-{max_bar}]] 完整聆听全曲在 `{ir.metadata.global_key.label}` 调性下的和声推进与色彩变化。")

    focus_callout = f"\n> **自定义分析重点**：{custom_focus}\n" if custom_focus else ""

    return (
        f"# {ir.metadata.title} — 乐理与演唱深度分析\n\n"
        f"*音乐风格：**{genre_zh}** | 分析深度：**{depth_labels[depth_key]}**（{depth_blurbs[depth_key]}） | 生成引擎：`{generator_name}`*\n"
        f"{focus_callout}\n"
        "## 1. 音乐概览\n"
        f"- **主调中心**：{ir.metadata.global_key.label}\n"
        f"- **速度与拍号**：{round(ir.metadata.bpm_global)} BPM · {ir.metadata.time_signature}（{feel_desc}）\n"
        f"- **曲目长度**：共 {max_bar} 小节（{ir.metadata.duration_sec:.1f} 秒）\n"
        f"- **人声状态**：{'包含人声（已启用人声演唱表现分析）' if ir.vocal_analysis.present else '纯器乐作品'}\n\n"
        "## 2. 曲式与结构演进\n"
        + "\n".join(section_lines)
        + "\n\n## 3. 和声与和弦进行解析\n"
        + "\n".join(prog_lines)
        + ("\n\n" + "\n".join(harmony_notes) if harmony_notes else "")
        + "\n\n## 4. 旋律、节奏与器乐编配\n"
        + "\n".join(mel_lines)
        + "\n"
        + vocal_section
        + f"\n## {guided_num}. 导听亮点\n"
        + "\n".join(highlight_lines)
        + "\n"
    )


def render_grounded_template_essay(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    depth: str = "intermediate",
    custom_focus: str | None = None,
    generator_name: str = "antigravity_mcp_ready",
    language: str = "en",
) -> str:
    """Synthesize a rich, strictly cited deterministic essay tailored to Pop, Jazz, Vocals & depth."""
    depth_key = depth if depth in DEPTH_GUIDANCE else "intermediate"
    if normalize_language(language) == "zh":
        return _render_grounded_template_essay_zh(
            ir,
            profile,
            depth_key=depth_key,
            custom_focus=custom_focus,
            generator_name=generator_name,
        )

    max_bar = max((m.number for m in ir.timeline.measures), default=max((c.measure for c in ir.harmony), default=1))

    # 1. Section arc
    section_lines = []
    for s in ir.sections:
        cite = f"[[m.{s.start_measure}-{s.end_measure}]]" if s.end_measure > s.start_measure else f"[[m.{s.start_measure}]]"
        section_lines.append(
            f"- **{s.label}** {cite}: spans `{s.start_sec:.1f}s–{s.end_sec:.1f}s` with primary visual/analytical focus on "
            f"`{s.recommended_visual_focus.replace('_', ' ')}`."
        )
    if not section_lines:
        section_lines.append(f"- **Main Form** [[m.1-{max_bar}]]: continuous progression across {max_bar} measures.")

    # 2. Harmonic & Progression analysis
    prog_lines = []
    for p in ir.progressions:
        cite = f"[[m.{p.measure_range[0]}-{p.measure_range[1]}]]" if p.measure_range[1] > p.measure_range[0] else f"[[m.{p.measure_range[0]}]]"
        chords_in_prog = [c for c in ir.harmony if c.progression_id == p.id]
        chord_syms = " → ".join(c.symbol for c in chords_in_prog)
        romans = " → ".join(p.roman_sequence)
        scale_note = ""
        if depth_key == "advanced" and chords_in_prog:
            scales = ", ".join(f"{c.symbol} ({c.recommended_scale})" for c in chords_in_prog[:4] if c.recommended_scale)
            scale_note = f" — Chord-scale palette: {scales}."
        prog_lines.append(f"- **{p.label}** {cite}: `{chord_syms}` (`{romans}`){scale_note}")

    if not prog_lines and ir.harmony:
        c0 = ir.harmony[0]
        prog_lines.append(f"- Opening harmony centers on `{c0.symbol}` (`{c0.roman_numeral}`) at [[m.{c0.measure}]].")

    harmony_findings = [f for f in ir.theory_findings if f.category == "harmony" and f.type != "recognized_progression"]
    harmony_notes = []
    for f in harmony_findings:
        cite = f"[[m.{f.measure_range[0]}-{f.measure_range[1]}]]" if f.measure_range[1] > f.measure_range[0] else f"[[m.{f.measure_range[0]}]]"
        harmony_notes.append(f"- **{f.type.replace('_', ' ').title()}** {cite}: {f.summary}")

    # 3. Melodic & rhythmic craft
    mel_findings = [f for f in ir.theory_findings if f.category == "melody"]
    feel_desc = (
        f"swing feel (ratio `{ir.metadata.feel.swing_ratio:.2f}`)"
        if ir.metadata.feel.type == "swing"
        else f"{ir.metadata.feel.type} groove"
    )
    mel_lines = [
        f"- **Tempo & Feel**: anchored at **{round(ir.metadata.bpm_global)} BPM** in `{ir.metadata.time_signature}` with a {feel_desc}.",
    ]
    if mel_findings:
        for mf in mel_findings:
            cite = f"[[m.{mf.measure_range[0]}-{mf.measure_range[1]}]]" if mf.measure_range[1] > mf.measure_range[0] else f"[[m.{mf.measure_range[0]}]]"
            mel_lines.append(f"- **Melodic Targeting** {cite}: {mf.summary}")
    elif ir.tracks and ir.tracks[0].notes:
        first_n = ir.tracks[0].notes[0]
        mel_lines.append(
            f"- **Lead Line**: opens on `{first_n.pitch_name}` at [[m.{first_n.measure}]] with quantized phrase alignment."
        )

    if ir.metadata.has_guitar:
        mel_lines.append(
            "- **Guitar / Accompaniment**: guitar-range harmonic voicing detected; Guitar TAB & chord diagrams are aligned to the measure grid."
        )

    # 4. Conditional Vocal Performance section
    vocal_section = ""
    guided_num = 5
    if ir.vocal_analysis.present:
        guided_num = 6
        vrange = ir.vocal_analysis.range
        vsum = ir.vocal_analysis.overall_summary
        range_str = f"{vrange.low}–{vrange.high} (tessitura {vrange.tessitura})" if vrange else "Detected vocal stem"
        acc_str = f"{round(vsum.pitch_accuracy_score * 100)}%" if vsum else "N/A"
        vib_str = f"{vsum.vibrato_avg_rate_hz:.1f} Hz" if vsum and vsum.vibrato_avg_rate_hz > 0 else "minimal/straight tone"
        dyn_str = f"{vsum.dynamic_range_db:.1f} dB" if vsum else "N/A"
        ev_lines = []
        for ev in ir.vocal_analysis.events:
            cite = f"[[m.{ev.measure_range[0]}-{ev.measure_range[1]}]]" if ev.measure_range[1] > ev.measure_range[0] else f"[[m.{ev.measure_range[0]}]]"
            ev_lines.append(f"- **{ev.technique.replace('_', ' ').title()}** {cite}: {ev.critique}")
        vocal_section = (
            "\n## 5. Vocal Performance Analysis\n"
            f"- **Range & Tessitura**: {range_str}\n"
            f"- **Intonation Accuracy**: {acc_str} | **Average Vibrato**: {vib_str} | **Dynamic Range**: {dyn_str}\n\n"
            + ("\n".join(ev_lines) if ev_lines else f"- Lead vocal performance tracked across [[m.1-{max_bar}]].")
            + "\n"
        )

    # 5. Guided Listening Highlights
    highlights = sorted(ir.theory_findings, key=lambda x: (x.measure_range[0], -x.importance))[:5]
    highlight_lines = []
    for h in highlights:
        cite = f"[[m.{h.measure_range[0]}-{h.measure_range[1]}]]" if h.measure_range[1] > h.measure_range[0] else f"[[m.{h.measure_range[0]}]]"
        highlight_lines.append(f"- {cite} **{h.type.replace('_', ' ').title()}**: {h.summary}")
    if not highlight_lines:
        highlight_lines.append(f"- [[m.1-{max_bar}]] Listen through the full {ir.metadata.global_key.label} progression.")

    focus_callout = f"\n> **Custom Analytical Focus**: {custom_focus}\n" if custom_focus else ""
    depth_blurb = (
        "Written in accessible listening language."
        if depth_key == "accessible"
        else ("Conservatory-level harmonic & acoustic detail enabled." if depth_key == "advanced" else "Balanced theory & practical performance commentary.")
    )

    return (
        f"# {ir.metadata.title} — Music Theory Analysis\n\n"
        f"*Genre Profile: **{profile.display_name}** | Depth: **{depth_key}** ({depth_blurb}) | Generator: `{generator_name}`*\n"
        f"{focus_callout}\n"
        "## 1. At-a-Glance Musical Profile\n"
        f"- **Key Center**: {ir.metadata.global_key.label}\n"
        f"- **Tempo & Meter**: {round(ir.metadata.bpm_global)} BPM · {ir.metadata.time_signature} ({feel_desc})\n"
        f"- **Length**: {max_bar} measures ({ir.metadata.duration_sec:.1f}s)\n"
        f"- **Vocals**: {'Present (Vocal Performance Analysis included)' if ir.vocal_analysis.present else 'Instrumental'}\n\n"
        "## 2. Form & Structural Arc\n"
        + "\n".join(section_lines)
        + "\n\n## 3. Harmonic & Progression Analysis\n"
        + "\n".join(prog_lines)
        + ("\n\n" + "\n".join(harmony_notes) if harmony_notes else "")
        + "\n\n## 4. Melodic, Rhythmic & Instrumental Craft\n"
        + "\n".join(mel_lines)
        + "\n"
        + vocal_section
        + f"\n## {guided_num}. Guided Listening Highlights\n"
        + "\n".join(highlight_lines)
        + "\n"
    )
