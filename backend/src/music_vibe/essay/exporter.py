"""Standalone Markdown and publication-grade Print-to-PDF HTML exporters for essays."""

from __future__ import annotations

import re
from html import escape

from music_vibe.essay.models import CitationRef, HydratedEssay
from music_vibe.theory.ir import MusicalIR


def _fmt_time(sec: float) -> str:
    s = max(0, round(sec))
    return f"{s // 60}:{s % 60:02d}"


def _replace_citation_tokens_markdown(text: str, cite_map: dict[str, CitationRef]) -> str:
    def _sub(match: re.Match[str]) -> str:
        tok = match.group(0)
        ref = cite_map.get(tok)
        if not ref or not ref.valid:
            return tok
        bar = f"m.{ref.start_measure}–{ref.end_measure}" if ref.end_measure > ref.start_measure else f"m.{ref.start_measure}"
        return f"**[{bar} · {_fmt_time(ref.start_sec)}]**"

    return re.sub(r"\[\[m\.\d+(?:\s*[-–]\s*\d+)?\]\]", _sub, text)


def export_essay_markdown(hydrated: HydratedEssay) -> bytes:
    """Export clean standalone Markdown with YAML frontmatter and resolved timestamps."""
    cite_map = {c.token: c for c in hydrated.citations}
    resolved = _replace_citation_tokens_markdown(hydrated.markdown, cite_map)
    is_zh = hydrated.language.startswith("zh")
    title_suffix = "乐理与演唱分析" if is_zh else "Music Theory Analysis"
    frontmatter = (
        "---\n"
        f'title: "{hydrated.title} — {title_suffix}"\n'
        f'genre_profile: "{hydrated.genre_profile}"\n'
        f'depth: "{hydrated.depth}"\n'
        f'language: "{hydrated.language}"\n'
        f'provider: "{hydrated.provider}"\n'
        f"verified_citations: {hydrated.validation.valid_count}/{hydrated.validation.total_citations}\n"
        "---\n\n"
    )
    return (frontmatter + resolved).encode("utf-8")


def _inline_md_to_html(text: str, cite_map: dict[str, CitationRef]) -> str:
    out = escape(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"\*(.+?)\*", r"<em>\1</em>", out)
    out = re.sub(r"`(.+?)`", r"<code>\1</code>", out)

    def _sub_cite(match: re.Match[str]) -> str:
        tok = match.group(0)
        ref = cite_map.get(tok)
        if not ref or not ref.valid:
            return f'<span class="cite-invalid">{tok}</span>'
        bar = f"m.{ref.start_measure}–{ref.end_measure}" if ref.end_measure > ref.start_measure else f"m.{ref.start_measure}"
        return f'<span class="cite-badge">{bar} · {_fmt_time(ref.start_sec)}</span>'

    return re.sub(r"\[\[m\.\d+(?:\s*[-–]\s*\d+)?\]\]", _sub_cite, out)


def _body_md_to_html(body: str, cite_map: dict[str, CitationRef]) -> str:
    blocks: list[str] = []
    in_list = False
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            if in_list:
                blocks.append("</ul>")
                in_list = False
            continue
        if line.startswith(("- ", "* ")):
            if not in_list:
                blocks.append("<ul>")
                in_list = True
            blocks.append(f"<li>{_inline_md_to_html(line[2:], cite_map)}</li>")
        elif line.startswith("> "):
            if in_list:
                blocks.append("</ul>")
                in_list = False
            blocks.append(f"<blockquote>{_inline_md_to_html(line[2:], cite_map)}</blockquote>")
        else:
            if in_list:
                blocks.append("</ul>")
                in_list = False
            blocks.append(f"<p>{_inline_md_to_html(line, cite_map)}</p>")
    if in_list:
        blocks.append("</ul>")
    return "\n".join(blocks)


def export_essay_print_html(ir: MusicalIR, hydrated: HydratedEssay, *, language: str | None = None) -> str:
    """Render an editorial Print-to-PDF HTML document with inline SVG score excerpts."""
    lang = (language or hydrated.language or "en").lower()
    is_zh = lang.startswith("zh")
    cite_map = {c.token: c for c in hydrated.citations}
    excerpt_map = {e.id: e for e in hydrated.excerpts}

    section_html_parts: list[str] = []
    for sec in hydrated.sections:
        body_html = _body_md_to_html(sec.body_markdown, cite_map)
        ex_html = ""
        if sec.excerpt_id and sec.excerpt_id in excerpt_map:
            ex = excerpt_map[sec.excerpt_id]
            ex_html = (
                '<figure class="score-excerpt">'
                f"{ex.svg}"
                f"<figcaption>{escape(ex.caption)}</figcaption>"
                "</figure>"
            )
        section_html_parts.append(f"<section><h2>{escape(sec.title)}</h2>{body_html}{ex_html}</section>")

    vocal_strip = ""
    if ir.vocal_analysis.present and ir.vocal_analysis.overall_summary:
        vr = ir.vocal_analysis.range
        vs = ir.vocal_analysis.overall_summary
        lbl_range = "人声音域" if is_zh else "Vocal Range"
        lbl_int = "音准表现" if is_zh else "Intonation"
        lbl_vib = "平均颤音" if is_zh else "Avg Vibrato"
        lbl_dyn = "动态范围" if is_zh else "Dynamic Range"
        lbl_det = "已检测" if is_zh else "Detected"
        vocal_strip = (
            '<div class="meta-strip">'
            f"<div><strong>{lbl_range}</strong><span>{escape(vr.low + '–' + vr.high) if vr else lbl_det}</span></div>"
            f"<div><strong>{lbl_int}</strong><span>{round(vs.pitch_accuracy_score * 100)}%</span></div>"
            f"<div><strong>{lbl_vib}</strong><span>{vs.vibrato_avg_rate_hz:.1f} Hz</span></div>"
            f"<div><strong>{lbl_dyn}</strong><span>{vs.dynamic_range_db:.1f} dB</span></div>"
            "</div>"
        )

    title = escape(hydrated.title)
    key_lbl = escape(ir.metadata.global_key.label)
    bpm = round(ir.metadata.bpm_global)
    val = hydrated.validation
    html_lang = "zh-CN" if is_zh else "en"
    doc_title = f"{title} — {'乐理与演唱分析文章' if is_zh else 'Music Theory Analysis Essay'}"
    toolbar_meta = (
        f"已验证小节引用：{val.valid_count}/{val.total_citations} · 深度：{escape(hydrated.depth)} · 引擎：{escape(hydrated.provider)}"
        if is_zh
        else f"Verified Citations: {val.valid_count}/{val.total_citations} · Depth: {escape(hydrated.depth)} · Generator: {escape(hydrated.provider)}"
    )
    print_btn_label = "打印 / 保存 PDF" if is_zh else "Print / Save PDF"

    return f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
  <meta charset="utf-8" />
  <title>{doc_title}</title>
  <style>
    @page {{ size: letter portrait; margin: 0.65in; }}
    body {{ font-family: Georgia, "Times New Roman", "Songti SC", "Noto Serif SC", "PingFang SC", "Microsoft YaHei", serif; color: #1b1917; background: #faf7f2; margin: 0; padding: 28px; line-height: 1.7; }}
    .page {{ max-width: 820px; margin: 0 auto; background: #ffffff; border: 1px solid #e4ddd1; border-radius: 14px; padding: 36px 42px; }}
    .toolbar {{ display: flex; justify-content: space-between; align-items: center; padding-bottom: 16px; margin-bottom: 24px; border-bottom: 1px solid #e4ddd1; font-family: system-ui, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif; font-size: 12px; color: #615a52; }}
    .print-btn {{ background: #b64823; color: #fff; border: none; border-radius: 8px; padding: 8px 16px; font-weight: 600; cursor: pointer; }}
    h1 {{ font-size: 30px; margin: 0 0 6px; letter-spacing: -0.02em; }}
    .subtitle {{ font-family: system-ui, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif; font-size: 13px; color: #615a52; margin-bottom: 20px; }}
    .meta-strip {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; background: #f3eee5; border: 1px solid #e4ddd1; border-radius: 10px; padding: 12px 16px; margin: 16px 0 24px; font-family: system-ui, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif; font-size: 12px; }}
    .meta-strip strong {{ display: block; color: #615a52; font-size: 10px; text-transform: uppercase; letter-spacing: 0.05em; }}
    .meta-strip span {{ font-family: ui-monospace, monospace; font-size: 14px; font-weight: 600; color: #1b1917; }}
    h2 {{ font-size: 20px; margin: 28px 0 10px; border-bottom: 1px solid #ece6db; padding-bottom: 6px; }}
    ul {{ padding-left: 20px; margin: 8px 0 14px; }}
    li {{ margin-bottom: 6px; }}
    blockquote {{ margin: 12px 0; padding: 10px 14px; background: #f9ebe5; border-left: 3px solid #b64823; font-style: italic; }}
    code {{ font-family: ui-monospace, monospace; font-size: 0.9em; background: #f3eee5; padding: 1px 5px; border-radius: 4px; }}
    .cite-badge {{ font-family: ui-monospace, monospace; font-size: 0.82em; background: #f9ebe5; color: #9a3b1b; padding: 1px 6px; border-radius: 5px; font-weight: 600; }}
    .score-excerpt {{ margin: 16px 0; padding: 12px; border: 1px solid #e4ddd1; border-radius: 10px; background: #ffffff; page-break-inside: avoid; }}
    .score-excerpt figcaption {{ margin-top: 6px; font-family: ui-monospace, monospace; font-size: 11px; color: #615a52; text-align: center; }}
    @media print {{
      body {{ background: #ffffff; padding: 0; }}
      .page {{ border: none; padding: 0; max-width: none; }}
      .toolbar {{ display: none; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <div class="toolbar">
      <span>{toolbar_meta}</span>
      <button class="print-btn" onclick="window.print()">{print_btn_label}</button>
    </div>
    <h1>{title}</h1>
    <div class="subtitle">{key_lbl} · {bpm} BPM ({escape(ir.metadata.feel.type)}) · {escape(hydrated.genre_profile.replace('_', ' ').title())}</div>
    {vocal_strip}
    {"".join(section_html_parts)}
  </div>
</body>
</html>
"""
