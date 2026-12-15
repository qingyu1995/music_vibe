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
    "melodic_motif": "旋律动机与再现",
    "melodic_sequence": "旋律模进发展",
    "form_architecture": "曲式结构与再现布局",
    "phrase_structure": "乐句结构与终止式",
    "arrangement_texture": "编曲织体与配器层次",
    "arrangement_entry": "乐器进入与叠加",
    "arrangement_breakdown": "编曲抽离与留白",
    "arrangement_climax": "高潮能量与满编峰值",
    "arrangement_register": "音区分布与频率避让",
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


def normalize_essay_style(style: str | None) -> str:
    """Normalize essay rubric style to 'composition_arrangement' or 'listening'."""
    if not style:
        return "listening"
    low = style.strip().lower().replace("-", "_")
    if low in {"composition_arrangement", "composition", "arrangement", "composer", "arranger"}:
        return "composition_arrangement"
    return "listening"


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
    arrangement_pack = None
    if ir.arrangement.source != "none":
        arrangement_pack = {
            "source": ir.arrangement.source,
            "detected_roles": ir.arrangement.detected_roles,
            "energy_arc": ir.arrangement.energy_arc,
            "layers_overall": [ly.model_dump() for ly in ir.arrangement.layers_overall],
            "sections": [s.model_dump() for s in ir.arrangement.sections],
        }

    return {
        "title": ir.metadata.title,
        "genre_profile": profile.id,
        "genre_display_name": profile.display_name,
        "key": ir.metadata.global_key.label,
        "key_confidence": ir.metadata.global_key.confidence,
        "bpm": ir.metadata.bpm_global,
        "time_signature": ir.metadata.time_signature,
        "pickup_beats": ir.timeline.pickup_beats,
        "meter_confidence": ir.timeline.meter_confidence,
        "downbeat_confidence": ir.timeline.downbeat_confidence,
        "feel": ir.metadata.feel.model_dump(),
        "total_measures": max_bar,
        "duration_sec": ir.metadata.duration_sec,
        "has_vocals": ir.vocal_analysis.present,
        "has_guitar": ir.metadata.has_guitar,
        "key_regions": [
            {
                "start_measure": r.start_measure,
                "end_measure": r.end_measure,
                "key": r.label,
                "confidence": r.confidence,
            }
            for r in ir.key_regions
        ],
        "sections": [s.model_dump() for s in ir.sections],
        "progressions": [p.model_dump() for p in ir.progressions],
        "motifs": [m.model_dump() for m in ir.motifs],
        "harmony": [
            {
                "id": c.id,
                "measure": c.measure,
                "beat": c.beat,
                "duration_beats": c.duration_beats,
                "start_sec": c.start_sec,
                "symbol": c.symbol,
                "bass": c.bass,
                "inversion": c.inversion,
                "roman_numeral": c.roman_numeral,
                "function": c.function,
                "secondary_target": c.secondary_target,
                "key_context": c.key_context,
                "jazz_tags": c.jazz_tags,
                "recommended_scale": c.recommended_scale,
                "confidence": c.confidence,
            }
            for c in ir.harmonic_events()
        ],
        "arrangement": arrangement_pack,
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
    style: str = "listening",
) -> dict[str, Any]:
    """Return a structured genre + vocal or composition/arrangement rubric for LLMs and MCP."""
    depth_key = depth if depth in DEPTH_GUIDANCE else "intermediate"
    lang = normalize_language(language)
    style_key = normalize_essay_style(style)

    if style_key == "composition_arrangement":
        if lang == "zh":
            sections = [
                "1. 曲式结构与乐句布局",
                "2. 和声引擎与声部进行",
                "3. 旋律写作与动机发展",
                "4. 编曲配器、织体与能量演进",
            ]
            if ir.vocal_analysis.present:
                sections.append("5. 人声制作与编曲空间配合")
                sections.append("6. 可复用作曲编曲技法与改编建议")
            else:
                sections.append("5. 可复用作曲编曲技法与改编建议")

            checklist = [
                "结合重复关系（A/A'/B/C 曲式标签）、乐句结构（平行/对比乐段、2+2+4 乐句）与终止式（PAC/IAC/HC/PC/DC）说明段落比例与高潮落点。",
                "分析拍级和声节奏、转位与低音线条（斜线和弦/低音进行）、副属和弦、离调借用、转调区域（key_regions）以及循环和弦套路（loop_count）。",
                "剖析核心旋律动机（motifs）的再现、移调、模进与倒影发展，并基于真实和弦音区分和弦音、引导音与非和弦音类型（延留音、先现音、经过音、辅助音、倚音等）。",
                "基于 arrangement 分段数据详细说明各段激活乐器层、进入/抽离（entered/exited layers）、织体密度与能量弧线、乐器声部职责（pad/comping/ostinato/groove/lead）及音区避让。",
                "对置信度低于 0.4 的检测结果使用谨慎措辞，并在末尾给出 3–5 条可直接复用于创作/编曲的技法，以及具体的重配和声/改写低音/调整织体 A/B 实验建议。",
            ]
            checklist.extend(profile.essay_focus_points)
            if ir.vocal_analysis.present:
                checklist.append("说明编曲织体如何为主唱音域/核心音区与动态高潮让出频段空间。")
            else:
                checklist.append("本曲为纯器乐作品（has_vocals=false）：请勿包含人声章节。")

            return {
                "language": "zh",
                "style": "composition_arrangement",
                "depth": depth_key,
                "depth_guidance": DEPTH_GUIDANCE_ZH[depth_key],
                "required_sections": sections,
                "citation_format": "所有小节引用必须严格使用英文双中括号标签，例如 [[m.1]] 或 [[m.1-4]]（若存在弱起小节可引用 [[m.0]]），禁止引用超出范围的小节。",
                "genre_checklist": checklist,
                "custom_focus": custom_focus,
            }

        sections = [
            "1. Structural & Formal Architecture",
            "2. Harmonic Engine & Voice Leading",
            "3. Melodic & Motivic Development",
            "4. Arrangement, Instrumentation & Texture",
        ]
        if ir.vocal_analysis.present:
            sections.append("5. Vocal Production & Arrangement Interaction")
            sections.append("6. Reusable Composition & Arrangement Techniques")
        else:
            sections.append("5. Reusable Composition & Arrangement Techniques")

        checklist = [
            "Map repetition-based form letters (A/A'/B/C), phrase architecture (parallel/contrasting periods, 2+2+4 sentences), closing cadences (PAC/IAC/HC/PC/DC), and climax placement.",
            "Analyze beat-level harmonic rhythm, bass-line motion and inversions, secondary dominants, modal interchange, local key regions/modulations, and recurring loop lengths.",
            "Break down recurring melodic motifs and transformations (exact, transposed, diatonic sequence, inversion, rhythmic variation) plus real-chord tone vs. non-chord-tone craft (suspensions, anticipations, passing/neighbor tones, appoggiaturas).",
            "Ground arrangement commentary in per-section active layers, entries/dropouts, texture & density/energy arc, instrument roles (lead, pad, comping, ostinato, bass, groove), register spacing, breakdowns, and climax builds.",
            "Hedge any fact with confidence < 0.4, and close with 3–5 concrete reusable songwriting/arranging techniques plus actionable reharmonization, voicing, bass-line, or re-orchestration A/B what-if ideas.",
        ]
        checklist.extend(profile.essay_focus_points)
        if ir.vocal_analysis.present:
            checklist.append(
                "Explain how the arrangement carves register and dynamic space around the lead vocal tessitura and peak phrases."
            )
        else:
            checklist.append("Track is instrumental (has_vocals=false): do NOT include a Vocal section.")

        return {
            "language": "en",
            "style": "composition_arrangement",
            "depth": depth_key,
            "depth_guidance": DEPTH_GUIDANCE[depth_key],
            "required_sections": sections,
            "citation_format": "Always cite measures using exact double-bracket tags like [[m.1]] or [[m.1-4]] (and [[m.0]] only if a pickup bar exists). Never cite measures outside the timeline.",
            "genre_checklist": checklist,
            "custom_focus": custom_focus,
        }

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
            "style": "listening",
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
        "style": "listening",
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
    style: str = "listening",
) -> str:
    """Build a strictly grounded system+user prompt for Gemini, Claude, or Antigravity."""
    lang = normalize_language(language)
    style_key = normalize_essay_style(style)
    fact_pack = build_verified_fact_pack(ir, profile)
    rubric = build_essay_rubric(
        ir, profile, depth=depth, custom_focus=custom_focus, language=lang, style=style_key
    )
    if lang == "zh":
        role_desc = (
            "你是一位资深作曲家、编曲人与音乐制作人。请严格基于下方的 VERIFIED ANALYSIS JSON，"
            "撰写一篇面向词曲作者与编曲人的**作曲与编曲深度拆解报告**（Markdown 格式）。\n\n"
            if style_key == "composition_arrangement"
            else "你是一位资深音乐理论家、编曲人兼声乐指导。请严格基于下方的 VERIFIED ANALYSIS JSON，"
            "使用自然、地道、出版级的简体中文撰写一篇乐理与演唱分析文章（Markdown 格式）。\n\n"
        )
        return (
            role_desc
            + "严格规则：\n"
            "1. 严禁虚构 JSON 中不存在的和弦、调性、BPM、乐器层、动机或小节编号。\n"
            f"2. {rubric['citation_format']}\n"
            f"3. 深度要求（{rubric['depth']}）：{rubric['depth_guidance']}\n"
            "4. 必须包含以下二级标题（使用 `##`）：\n   - "
            + "\n   - ".join(rubric["required_sections"])
            + "\n5. 分析要点清单：\n   - "
            + "\n   - ".join(rubric["genre_checklist"])
            + (f"\n6. 用户指定分析重点：{custom_focus}" if custom_focus else "")
            + "\n\nVERIFIED ANALYSIS JSON:\n"
            + json.dumps(fact_pack, indent=2, ensure_ascii=False)
        )
    role_desc = (
        "You are an expert composer, arranger, and record producer. Write a publication-grade Markdown "
        "composition & arrangement breakdown for songwriters and arrangers, strictly grounded in the VERIFIED ANALYSIS JSON below.\n\n"
        if style_key == "composition_arrangement"
        else "You are an expert music theorist, arranger, and vocal coach. Write a publication-grade Markdown "
        "music theory analysis essay strictly grounded in the VERIFIED ANALYSIS JSON below.\n\n"
    )
    return (
        role_desc
        + "STRICT RULES:\n"
        "1. Never invent chords, keys, BPMs, instrument layers, motifs, vocal techniques, or measure numbers absent from the JSON.\n"
        f"2. {rubric['citation_format']}\n"
        f"3. Depth ({rubric['depth']}): {rubric['depth_guidance']}\n"
        "4. Required Markdown headings (use `##`):\n   - "
        + "\n   - ".join(rubric["required_sections"])
        + "\n5. Analytical Checklist:\n   - "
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


def _cite_range(start_m: int, end_m: int) -> str:
    return f"[[m.{start_m}-{end_m}]]" if end_m > start_m else f"[[m.{start_m}]]"


def _render_composition_arrangement_essay(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    depth_key: str,
    custom_focus: str | None,
    generator_name: str,
    language: str,
) -> str:
    """Render a composer/arranger-oriented breakdown grounded in Steps 1–4 IR facts."""
    is_zh = normalize_language(language) == "zh"
    max_bar = max(
        (m.number for m in ir.timeline.measures),
        default=max((c.measure for c in ir.harmony), default=1),
    )

    # 1. Structural & Formal Architecture
    form_letters = [s.form_letter for s in ir.sections if s.form_letter]
    form_str = "".join(form_letters) if form_letters else ""
    struct_lines: list[str] = []
    if form_str:
        struct_lines.append(
            f"- **曲式架构**：`{form_str}`（主调 `{ir.metadata.global_key.label}` · {round(ir.metadata.bpm_global)} BPM · `{ir.metadata.time_signature}`）"
            if is_zh
            else f"- **Macro Form**: `{form_str}` in `{ir.metadata.global_key.label}` at {round(ir.metadata.bpm_global)} BPM (`{ir.metadata.time_signature}`)."
        )
    if len(ir.key_regions) > 1:
        kr_desc = " → ".join(
            f"`{r.label}` {_cite_range(r.start_measure, r.end_measure)}" for r in ir.key_regions
        )
        struct_lines.append(
            f"- **调性布局与转调区域**：{kr_desc}" if is_zh else f"- **Tonal Regions & Modulations**: {kr_desc}."
        )
    for s in ir.sections:
        cite = _cite_range(s.start_measure, s.end_measure)
        extras: list[str] = []
        if s.form_letter:
            extras.append(f"曲式 `{s.form_letter}`" if is_zh else f"form `{s.form_letter}`")
        if s.phrase_structure:
            extras.append(
                f"乐句 `{s.phrase_structure}`" if is_zh else f"phrase `{s.phrase_structure}`"
            )
        if s.cadence_type:
            extras.append(f"终止 `{s.cadence_type}`" if is_zh else f"cadence `{s.cadence_type}`")
        extra_txt = f"（{' · '.join(extras)}）" if (extras and is_zh) else (f" ({', '.join(extras)})" if extras else "")
        label_str = _localize_section_label_zh(s.label) if is_zh else s.label
        struct_lines.append(f"- **{label_str}** {cite}{extra_txt}")
    if not struct_lines:
        struct_lines.append(
            f"- 连续段落结构 {_cite_range(1, max_bar)}。" if is_zh else f"- Continuous form across {_cite_range(1, max_bar)}."
        )

    # 2. Harmonic Engine & Voice Leading
    harm_lines: list[str] = []
    for p in ir.progressions:
        cite = _cite_range(p.measure_range[0], p.measure_range[1])
        romans = " → ".join(p.roman_sequence)
        loop_txt = (
            f"（循环 ×{p.loop_count}）"
            if (is_zh and p.loop_count > 1)
            else (f" (loops ×{p.loop_count})" if p.loop_count > 1 else "")
        )
        harm_lines.append(f"- **{p.label}** {cite}{loop_txt}：`{romans}`" if is_zh else f"- **{p.label}** {cite}{loop_txt}: `{romans}`.")

    inverted = [c for c in ir.harmonic_events() if c.inversion and c.inversion > 0]
    if inverted:
        inv_samples = ", ".join(f"`{c.symbol}` ({c.roman_numeral}) [[m.{c.measure}]]" for c in inverted[:4])
        harm_lines.append(
            f"- **转位与低音声部进行**：{inv_samples}"
            if is_zh
            else f"- **Inversions & Bass-Line Voice Leading**: {inv_samples}."
        )
    sec_doms = [c for c in ir.harmonic_events() if c.secondary_target]
    if sec_doms:
        sd_samples = ", ".join(f"`{c.symbol}` ({c.roman_numeral}) [[m.{c.measure}]]" for c in sec_doms[:4])
        harm_lines.append(
            f"- **副属和弦与离调推进**：{sd_samples}"
            if is_zh
            else f"- **Secondary Dominants & Tonicizations**: {sd_samples}."
        )
    for f in [x for x in ir.theory_findings if x.category == "harmony" and x.type != "recognized_progression"][:5]:
        cite = _cite_range(f.measure_range[0], f.measure_range[1])
        ftype = _FINDING_TYPE_ZH.get(f.type, f.type) if is_zh else f.type.replace("_", " ").title()
        harm_lines.append(f"- **{ftype}** {cite}：{f.summary}" if is_zh else f"- **{ftype}** {cite}: {f.summary}")
    if not harm_lines and ir.harmony:
        c0 = ir.harmony[0]
        harm_lines.append(
            f"- 开篇和声建立在 [[m.{c0.measure}]] 的 `{c0.symbol}`（`{c0.roman_numeral}`）。"
            if is_zh
            else f"- Opening harmonic anchor is `{c0.symbol}` (`{c0.roman_numeral}`) at [[m.{c0.measure}]]."
        )

    # 3. Melodic & Motivic Development
    mel_lines: list[str] = []
    for m in ir.motifs[:4]:
        occ_refs = ", ".join(
            f"{_cite_range(o.measure_range[0], o.measure_range[1])} ({o.variation})"
            for o in m.occurrences[:5]
        )
        pitches = "–".join(m.pitch_names[:5]) if m.pitch_names else str(m.intervals)
        mel_lines.append(
            f"- **{m.label}**（音高 `{pitches}`，共出现 {len(m.occurrences)} 次）：{occ_refs}"
            if is_zh
            else f"- **{m.label}** (`{pitches}`, {len(m.occurrences)} occurrences): {occ_refs}."
        )
    for mf in [x for x in ir.theory_findings if x.category == "melody"][:4]:
        cite = _cite_range(mf.measure_range[0], mf.measure_range[1])
        nct = mf.evidence.get("nct_counts") if isinstance(mf.evidence, dict) else None
        nct_note = ""
        if isinstance(nct, dict) and nct:
            top_nct = ", ".join(f"{k}: {v}" for k, v in sorted(nct.items(), key=lambda kv: -kv[1])[:4])
            nct_note = f"（非和弦音分布：{top_nct}）" if is_zh else f" (NCT palette: {top_nct})"
        mel_lines.append(f"- {cite} {mf.summary}{nct_note}")
    if not mel_lines:
        mel_lines.append(
            f"- 旋律与和声骨架在 [[m.1-{max_bar}]] 保持同步推进。"
            if is_zh
            else f"- Lead melody aligns to the harmonic grid across [[m.1-{max_bar}]]."
        )

    # 4. Arrangement, Instrumentation & Texture
    arr_lines: list[str] = []
    if ir.arrangement.source != "none":
        roles_str = ", ".join(ir.arrangement.detected_roles) if ir.arrangement.detected_roles else "n/a"
        arr_lines.append(
            f"- **配器来源与检测声部**（`{ir.arrangement.source}`）：{roles_str}"
            if is_zh
            else f"- **Detected Instrumentation** (`{ir.arrangement.source}`): {roles_str}."
        )
        for sa in ir.arrangement.sections:
            cite = _cite_range(sa.measure_range[0], sa.measure_range[1])
            entered = f" +进入 [{', '.join(sa.entered_layers)}]" if (is_zh and sa.entered_layers) else (
                f" +entered [{', '.join(sa.entered_layers)}]" if sa.entered_layers else ""
            )
            exited = f" -抽离 [{', '.join(sa.exited_layers)}]" if (is_zh and sa.exited_layers) else (
                f" -dropped [{', '.join(sa.exited_layers)}]" if sa.exited_layers else ""
            )
            role_tags = ", ".join(f"{ly.role}:{ly.pattern_role}" for ly in sa.layers if ly.active and ly.pattern_role)
            role_suffix = f" · 职责 `{role_tags}`" if (is_zh and role_tags) else (f" · roles `{role_tags}`" if role_tags else "")
            sec_lbl = _localize_section_label_zh(sa.section_label) if is_zh else sa.section_label
            arr_lines.append(
                f"- **{sec_lbl}** {cite}：织体 `{sa.texture}`（密度 {sa.density_score:.2f}），激活层 `{', '.join(sa.active_layers)}`{entered}{exited}{role_suffix}"
                if is_zh
                else f"- **{sec_lbl}** {cite}: `{sa.texture}` texture (density `{sa.density_score:.2f}`), active `{', '.join(sa.active_layers)}`{entered}{exited}{role_suffix}."
            )
    for af in [x for x in ir.theory_findings if x.category == "arrangement"][:4]:
        cite = _cite_range(af.measure_range[0], af.measure_range[1])
        arr_lines.append(f"- {cite} {af.summary}")
    if not arr_lines:
        arr_lines.append(
            f"- 当前项目在 [[m.1-{max_bar}]] 暂无分轨/多声部编曲分层数据，可上传多轨 MusicXML/MIDI 或启用 Demucs 分轨获得配器图谱。"
            if is_zh
            else f"- No multi-stem or multi-part arrangement telemetry recorded for [[m.1-{max_bar}]]; attach a multi-track MusicXML/MIDI score or Demucs stems to populate layer-by-layer entries."
        )

    # 5. Conditional Vocal Production & Arrangement Interaction
    vocal_section = ""
    takeaway_num = 5
    if ir.vocal_analysis.present:
        takeaway_num = 6
        vrange = ir.vocal_analysis.range
        vsum = ir.vocal_analysis.overall_summary
        range_str = f"{vrange.low}–{vrange.high} (tessitura {vrange.tessitura})" if vrange else "vocal stem"
        dyn_str = f"{vsum.dynamic_range_db:.1f} dB" if vsum else "N/A"
        if is_zh:
            vocal_section = (
                "\n## 5. 人声制作与编曲空间配合\n"
                f"- **主唱音域与动态空间**：{range_str}，动态范围 {dyn_str}；建议在中频（主唱核心音区）保持伴奏织体避让。\n"
            )
        else:
            vocal_section = (
                "\n## 5. Vocal Production & Arrangement Interaction\n"
                f"- **Vocal Register & Headroom**: {range_str} with `{dyn_str}` dynamic range; accompanying layers should carve mid-register space around peak vocal phrases.\n"
            )

    # 6. Reusable Composition & Arrangement Techniques + What-If ideas
    anchor_m = ir.harmony[0].measure if ir.harmony else 1
    anchor_sym = ir.harmony[0].symbol if ir.harmony else "I"
    takeaways: list[str] = []
    if ir.progressions:
        p0 = ir.progressions[0]
        p_cite = _cite_range(p0.measure_range[0], p0.measure_range[1])
        takeaways.append(
            f"- **和声循环复用** {p_cite}：复用 `{p0.label}`（`{' → '.join(p0.roman_sequence)}`）框架，并在重复段落通过转位或延伸音制造递进。"
            if is_zh
            else f"- **Reusable Harmonic Engine** {p_cite}: reuse the `{p0.label}` (`{' → '.join(p0.roman_sequence)}`) cycle, varying chord inversions or extensions on repeats."
        )
    if ir.motifs:
        m0 = ir.motifs[0]
        m_cite = _cite_range(m0.occurrences[0].measure_range[0], m0.occurrences[0].measure_range[1]) if m0.occurrences else f"[[m.{anchor_m}]]"
        takeaways.append(
            f"- **动机经济性** {m_cite}：围绕 `{m0.label}` 做模进、倒影或节奏偏移，兼顾记忆点与段落新鲜感。"
            if is_zh
            else f"- **Motivic Economy** {m_cite}: develop `{m0.label}` across sections via diatonic sequence, inversion, or rhythmic displacement."
        )
    if ir.arrangement.sections:
        takeaways.append(
            f"- **编曲层次对比** [[m.1-{max_bar}]]：在进入副歌/高潮前抽离低频或和声层制造留白，再同步叠加鼓组与全编织体。"
            if is_zh
            else f"- **Arrangement Contrast** [[m.1-{max_bar}]]: use subtractive dropouts ahead of peak sections so full-layer entries land with clear dynamic lift."
        )
    takeaways.append(
        f"- **A/B 编曲实验建议** [[m.{anchor_m}]]：尝试将 `{anchor_sym}` 改为开放排布（`open_spread`）或无根音壳式声部（`shell`），或将低音线条切换为全音符持续/步行低音对比听感。"
        if is_zh
        else f"- **A/B Re-Arrangement Experiment** [[m.{anchor_m}]]: audition `{anchor_sym}` with an `open_spread` or `shell` voicing, or test a `whole_note` vs. `walking` bass line via `add_qa_comparison`."
    )

    focus_callout = (
        f"\n> **{'自定义分析重点' if is_zh else 'Custom Analytical Focus'}**：{custom_focus}\n"
        if custom_focus
        else ""
    )
    if is_zh:
        genre_zh = _GENRE_DISPLAY_ZH.get(profile.id, profile.display_name)
        return (
            f"# {ir.metadata.title} — 作曲与编曲深度拆解\n\n"
            f"*风格：**{genre_zh}** | 模板：**作曲与编曲** | 深度：**{depth_key}** | 生成引擎：`{generator_name}`*\n"
            f"{focus_callout}\n"
            "## 1. 曲式结构与乐句布局\n"
            + "\n".join(struct_lines)
            + "\n\n## 2. 和声引擎与声部进行\n"
            + "\n".join(harm_lines)
            + "\n\n## 3. 旋律写作与动机发展\n"
            + "\n".join(mel_lines)
            + "\n\n## 4. 编曲配器、织体与能量演进\n"
            + "\n".join(arr_lines)
            + "\n"
            + vocal_section
            + f"\n## {takeaway_num}. 可复用作曲编曲技法与改编建议\n"
            + "\n".join(takeaways)
            + "\n"
        )
    return (
        f"# {ir.metadata.title} — Composition & Arrangement Breakdown\n\n"
        f"*Genre Profile: **{profile.display_name}** | Style: **Composition & Arrangement** | Depth: **{depth_key}** | Generator: `{generator_name}`*\n"
        f"{focus_callout}\n"
        "## 1. Structural & Formal Architecture\n"
        + "\n".join(struct_lines)
        + "\n\n## 2. Harmonic Engine & Voice Leading\n"
        + "\n".join(harm_lines)
        + "\n\n## 3. Melodic & Motivic Development\n"
        + "\n".join(mel_lines)
        + "\n\n## 4. Arrangement, Instrumentation & Texture\n"
        + "\n".join(arr_lines)
        + "\n"
        + vocal_section
        + f"\n## {takeaway_num}. Reusable Composition & Arrangement Techniques\n"
        + "\n".join(takeaways)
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
    style: str = "listening",
) -> str:
    """Synthesize a rich, strictly cited deterministic essay tailored to Pop, Jazz, Vocals & depth."""
    depth_key = depth if depth in DEPTH_GUIDANCE else "intermediate"
    if normalize_essay_style(style) == "composition_arrangement":
        return _render_composition_arrangement_essay(
            ir,
            profile,
            depth_key=depth_key,
            custom_focus=custom_focus,
            generator_name=generator_name,
            language=language,
        )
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
