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
) -> dict[str, Any]:
    """Return a structured genre + vocal rubric used by both Cloud LLMs and Antigravity MCP."""
    depth_key = depth if depth in DEPTH_GUIDANCE else "intermediate"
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
) -> str:
    """Build a strictly grounded system+user prompt for Gemini, Claude, or Antigravity."""
    fact_pack = build_verified_fact_pack(ir, profile)
    rubric = build_essay_rubric(ir, profile, depth=depth, custom_focus=custom_focus)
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


def render_grounded_template_essay(
    ir: MusicalIR,
    profile: GenreProfile,
    *,
    depth: str = "intermediate",
    custom_focus: str | None = None,
    generator_name: str = "antigravity_mcp_ready",
) -> str:
    """Synthesize a rich, strictly cited deterministic essay tailored to Pop, Jazz, Vocals & depth."""
    depth_key = depth if depth in DEPTH_GUIDANCE else "intermediate"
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
