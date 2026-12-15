"""Unified sheet music engraving service supporting Western, Jianpu, Guitar TAB, Dual views, and print HTML."""

from __future__ import annotations

from html import escape

from music_vibe.notation.guitar_tab_svg import render_guitar_tab_svg
from music_vibe.notation.jianpu_svg import render_jianpu_svg
from music_vibe.notation.models import MeasureBox, ScoreGeometry, SheetMusicResult
from music_vibe.notation.western_svg import render_western_svg
from music_vibe.theory.ir import MusicalIR, NotationFormat


def _compose_dual_svg(
    fmt: NotationFormat,
    top: SheetMusicResult,
    bottom: SheetMusicResult,
    top_label: str,
    bottom_label: str,
) -> SheetMusicResult:
    """Stack two vector SVG scores cleanly into one master responsive SVG preserving sync IDs."""
    canvas_w = 1000.0
    label_h = 26.0
    gap = 20.0

    top_scale = canvas_w / max(top.geometry.width, 1.0)
    top_h = top.geometry.height * top_scale

    bot_scale = canvas_w / max(bottom.geometry.width, 1.0)
    bot_h = bottom.geometry.height * bot_scale

    bot_y = label_h + top_h + gap + label_h
    total_h = bot_y + bot_h + 16.0

    # Strip XML prolog if present so nested <svg> is valid XML/HTML5
    top_svg_clean = top.svg.split("?>", 1)[-1].strip()
    bot_svg_clean = bottom.svg.split("?>", 1)[-1].strip()

    master_svg = "\n".join(
        [
            (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {canvas_w:.0f} {total_h:.0f}" '
            f'width="100%" class="mv-score-svg mv-dual-svg">'),
            f'<rect x="0" y="0" width="{canvas_w:.0f}" height="{total_h:.0f}" fill="#ffffff" />',
            (f'<text x="16" y="18" font-size="11" font-weight="700" font-family="Plus Jakarta Sans, sans-serif" '
            f'fill="#615a52">{escape(top_label.upper())}</text>'),
            f'<svg x="0" y="{label_h:.1f}" width="{canvas_w:.0f}" height="{top_h:.1f}">',
            top_svg_clean,
            "</svg>",
            (f'<line x1="16" y1="{label_h + top_h + gap / 2:.1f}" x2="{canvas_w - 16:.0f}" '
            f'y2="{label_h + top_h + gap / 2:.1f}" stroke="#e4ddd1" stroke-width="1.2" />'),
            (f'<text x="16" y="{bot_y - 8:.1f}" font-size="11" font-weight="700" '
            f'font-family="Plus Jakarta Sans, sans-serif" fill="#615a52">{escape(bottom_label.upper())}</text>'),
            f'<svg x="0" y="{bot_y:.1f}" width="{canvas_w:.0f}" height="{bot_h:.1f}">',
            bot_svg_clean,
            "</svg>",
            "</svg>",
        ]
    )

    # Combine scaled measure geometry from primary top score
    scaled_measures = [
        MeasureBox(
            measure=m.measure,
            start_sec=m.start_sec,
            end_sec=m.end_sec,
            x=round(m.x * top_scale, 1),
            y=round(label_h + m.y * top_scale, 1),
            width=round(m.width * top_scale, 1),
            height=round(m.height * top_scale, 1),
            system_index=m.system_index,
        )
        for m in (top.geometry.measures or bottom.geometry.measures)
    ]

    return SheetMusicResult(
        format=fmt,
        engine=f"{top.engine}+{bottom.engine}",
        svg=master_svg,
        geometry=ScoreGeometry(width=canvas_w, height=round(total_h, 1), measures=scaled_measures),
        chord_diagrams_count=top.chord_diagrams_count + bottom.chord_diagrams_count,
    )


def render_sheet_music(
    ir: MusicalIR,
    fmt: NotationFormat = "dual_western_jianpu",
) -> SheetMusicResult:
    """Render any supported sheet music format (Western, Jianpu, Guitar TAB, or Dual)."""
    if fmt == "western":
        return render_western_svg(ir)
    if fmt == "jianpu":
        return render_jianpu_svg(ir)
    if fmt == "guitar_tab":
        return render_guitar_tab_svg(ir)
    if fmt == "dual_western_jianpu":
        western = render_western_svg(ir)
        jianpu = render_jianpu_svg(ir)
        return _compose_dual_svg(
            "dual_western_jianpu",
            western,
            jianpu,
            "Western Staff Notation",
            "Numbered Musical Notation (简谱 / Jianpu)",
        )
    if fmt == "dual_western_tab":
        western = render_western_svg(ir)
        tab = render_guitar_tab_svg(ir)
        return _compose_dual_svg(
            "dual_western_tab",
            western,
            tab,
            "Western Staff Notation",
            "Guitar Tablature (TAB) & Chord Diagrams",
        )
    raise ValueError(f"Unsupported notation format: {fmt}")


def render_printable_html(ir: MusicalIR, result: SheetMusicResult, *, language: str = "en") -> str:
    """Return a clean print-to-PDF HTML document embedding the vector SVG score."""
    is_zh = language.strip().lower().startswith("zh")
    title = escape(ir.metadata.title)
    key_label = escape(ir.metadata.global_key.label)
    bpm = round(ir.metadata.bpm_global)
    html_lang = "zh-CN" if is_zh else "en"
    doc_title = f"{title} — {'乐谱' if is_zh else 'Sheet Music'} ({escape(result.format)})"
    format_lbl = "谱面格式" if is_zh else "Format"
    print_btn = "打印 / 保存 PDF" if is_zh else "Print / Save PDF"
    return f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
  <meta charset="utf-8" />
  <title>{doc_title}</title>
  <style>
    @page {{ size: letter portrait; margin: 0.5in; }}
    body {{
      font-family: Georgia, "Songti SC", "Noto Serif SC", "PingFang SC", "Microsoft YaHei", serif;
      color: #1b1917;
      background: #faf7f2;
      margin: 0;
      padding: 24px;
    }}
    .sheet-page {{
      max-width: 980px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e4ddd1;
      border-radius: 12px;
      padding: 24px;
    }}
    .toolbar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 16px;
      font-family: system-ui, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif;
      font-size: 13px;
      color: #615a52;
    }}
    .print-btn {{
      background: #b64823;
      color: #fff;
      border: none;
      border-radius: 8px;
      padding: 8px 16px;
      font-weight: 600;
      cursor: pointer;
    }}
    @media print {{
      body {{ background: #ffffff; padding: 0; }}
      .sheet-page {{ border: none; padding: 0; max-width: none; }}
      .toolbar {{ display: none; }}
    }}
  </style>
</head>
<body>
  <div class="sheet-page">
    <div class="toolbar">
      <span><strong>{title}</strong> · {key_label} · {bpm} BPM · {format_lbl}: {escape(result.format)}</span>
      <button class="print-btn" onclick="window.print()">{print_btn}</button>
    </div>
    {result.svg}
  </div>
</body>
</html>
"""
