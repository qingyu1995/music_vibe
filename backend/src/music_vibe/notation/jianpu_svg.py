"""Custom deterministic Numbered Musical Notation (Jianpu / 简谱) vector SVG engraver."""

from __future__ import annotations

from html import escape

from music_vibe.notation.bars import (
    bar_first_beat,
    bar_length_beats,
    bar_numbers,
    chord_label,
    chords_by_bar,
    roman_label,
)
from music_vibe.notation.models import MeasureBox, NoteBox, ScoreGeometry, SheetMusicResult
from music_vibe.theory.ir import MusicalIR, NoteEvent
from music_vibe.theory.music_utils import midi_to_jianpu


def _render_jianpu_note_group(
    note: NoteEvent,
    x: float,
    y_digit: float,
    ir: MusicalIR,
) -> tuple[str, NoteBox]:
    jp = note.jianpu or midi_to_jianpu(note.midi, ir.metadata.global_key)
    parts: list[str] = [
        (f'<g class="mv-note" data-note-id="{escape(note.id)}" data-measure-num="{note.measure}" '
        f'data-start-sec="{note.start_sec}" data-end-sec="{note.end_sec}">')
    ]

    # Accidental (# or b) tucked to upper-left of digit
    if jp.accidental:
        acc_char = "♯" if jp.accidental == "#" else "♭"
        parts.append(
            f'<text x="{x - 10:.1f}" y="{y_digit - 10:.1f}" font-size="11" '
            f'font-family="Georgia, serif" fill="#1b1917" text-anchor="end">{acc_char}</text>'
        )

    # Core Jianpu scale degree digit (1-7)
    parts.append(
        f'<text x="{x:.1f}" y="{y_digit:.1f}" font-size="22" font-weight="700" '
        f'font-family="JetBrains Mono, ui-monospace, monospace" fill="#1b1917" text-anchor="middle">{escape(jp.degree)}</text>'
    )

    # Upper octave dots (above digit)
    if jp.octave_shift > 0:
        for k in range(min(jp.octave_shift, 2)):
            dot_y = y_digit - 22.0 - k * 5.5
            parts.append(f'<circle cx="{x:.1f}" cy="{dot_y:.1f}" r="2.1" fill="#1b1917" />')

    # Duration underlines (8th = 1 underline, 16th = 2 underlines)
    underlines = 0
    if note.duration_beats <= 0.3:
        underlines = 2
    elif note.duration_beats <= 0.65:
        underlines = 1

    for u in range(underlines):
        uy = y_digit + 5.5 + u * 4.0
        parts.append(
            f'<line x1="{x - 9:.1f}" y1="{uy:.1f}" x2="{x + 9:.1f}" y2="{uy:.1f}" '
            f'stroke="#1b1917" stroke-width="1.6" />'
        )

    # Lower octave dots (placed cleanly below any rhythm underlines)
    if jp.octave_shift < 0:
        base_low = y_digit + 8.5 + underlines * 4.5
        for k in range(min(abs(jp.octave_shift), 2)):
            dot_y = base_low + k * 5.5
            parts.append(f'<circle cx="{x:.1f}" cy="{dot_y:.1f}" r="2.1" fill="#1b1917" />')

    # Augmentation dot (dotted quarter / dotted half)
    if abs(note.duration_beats - 1.5) < 0.18 or abs(note.duration_beats - 3.0) < 0.25:
        parts.append(f'<circle cx="{x + 12:.1f}" cy="{y_digit - 5:.1f}" r="2.1" fill="#1b1917" />')

    # Prolongation dashes (-) for half / whole notes
    dashes = 0
    if note.duration_beats >= 3.5:
        dashes = 3
    elif note.duration_beats >= 1.85:
        dashes = 1
    for d in range(dashes):
        dx = x + 18.0 + d * 14.0
        parts.append(
            f'<line x1="{dx - 4.5:.1f}" y1="{y_digit - 6.5:.1f}" x2="{dx + 4.5:.1f}" y2="{y_digit - 6.5:.1f}" '
            f'stroke="#1b1917" stroke-width="2" />'
        )

    parts.append("</g>")
    box = NoteBox(
        note_id=note.id,
        measure=note.measure,
        start_sec=note.start_sec,
        end_sec=note.end_sec,
        x=round(x - 12.0, 1),
        y=round(y_digit - 24.0, 1),
        width=24.0 + dashes * 14.0,
        height=38.0,
    )
    return "\n".join(parts), box


def render_jianpu_svg(ir: MusicalIR, *, bars_per_system: int = 4) -> SheetMusicResult:
    """Render publication-grade movable-do Jianpu (简谱) SVG with exact measure/note sync IDs."""
    width = 1000.0
    margin_x = 40.0
    header_h = 92.0
    system_h = 128.0

    chord_map = chords_by_bar(ir)
    section_starts = {s.start_measure: s.label for s in ir.sections}
    measure_by_num = {m.number: m for m in ir.timeline.measures}

    lead_notes = ir.tracks[0].notes if ir.tracks else []
    notes_by_bar: dict[int, list[NoteEvent]] = {}
    for n in lead_notes:
        notes_by_bar.setdefault(n.measure, []).append(n)

    bar_list = bar_numbers(ir, extra_max=max((n.measure for n in lead_notes), default=0))
    num_bars = len(bar_list)
    num_systems = (num_bars + bars_per_system - 1) // bars_per_system
    total_h = header_h + num_systems * system_h + 32.0
    usable_w = width - 2 * margin_x

    key_sig = f"1 = {ir.metadata.global_key.tonic}"
    feel_tag = f" · {ir.metadata.feel.type.title()}" if ir.metadata.feel.type != "straight" else ""
    subtitle = (
        f"{key_sig}   {ir.metadata.time_signature}   ♩ = {round(ir.metadata.bpm_global)}"
        f"{feel_tag}   ({ir.metadata.global_key.label})"
    )

    svg_parts: list[str] = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {total_h:.0f}" '
        f'width="100%" class="mv-score-svg mv-jianpu-svg">'),
        f'<rect x="0" y="0" width="{width:.0f}" height="{total_h:.0f}" fill="#ffffff" />',
        # Header title + movable-do signature
        (f'<text x="{width / 2:.1f}" y="36" text-anchor="middle" font-size="22" font-weight="600" '
        f'font-family="Newsreader, Georgia, serif" fill="#1b1917">{escape(ir.metadata.title)}</text>'),
        (f'<text x="{margin_x:.1f}" y="68" font-size="13" font-weight="600" '
        f'font-family="JetBrains Mono, ui-monospace, monospace" fill="#44403c">{escape(subtitle)}</text>'),
        (f'<text x="{width - margin_x:.1f}" y="68" text-anchor="end" font-size="11" '
        f'font-family="Plus Jakarta Sans, sans-serif" fill="#78716c">简谱 · Numbered Musical Notation</text>'),
        f'<line x1="{margin_x:.1f}" y1="80" x2="{width - margin_x:.1f}" y2="80" stroke="#e4ddd1" stroke-width="1" />',
    ]

    measure_boxes: list[MeasureBox] = []
    note_boxes: list[NoteBox] = []

    for sys_idx in range(num_systems):
        row_bars = bar_list[sys_idx * bars_per_system : (sys_idx + 1) * bars_per_system]
        bars_in_row = len(row_bars)
        bar_w = usable_w / float(bars_per_system)
        sys_top = header_h + sys_idx * system_h
        y_digit = sys_top + 74.0

        # Leading system barline
        svg_parts.append(
            f'<line x1="{margin_x:.1f}" y1="{y_digit - 26:.1f}" x2="{margin_x:.1f}" y2="{y_digit + 18:.1f}" '
            f'stroke="#1b1917" stroke-width="1.6" />'
        )

        for local_i in range(bars_in_row):
            bar_num = row_bars[local_i]
            x0 = margin_x + local_i * bar_w
            x1 = x0 + bar_w
            m_info = measure_by_num.get(bar_num)
            start_sec = m_info.start_sec if m_info else (bar_num - 1) * 2.0
            end_sec = m_info.end_sec if m_info else start_sec + 2.0
            bar_chords = chord_map.get(bar_num, [])
            chord = bar_chords[0] if bar_chords else None
            bar_len = float(bar_length_beats(ir, bar_num))
            first_beat = bar_first_beat(ir, bar_num)

            svg_parts.append(
                f'<g class="mv-measure" data-measure-id="m_{bar_num}" data-measure-num="{bar_num}" '
                f'data-start-sec="{start_sec}" data-end-sec="{end_sec}">'
            )
            # Interactive hover/active highlight rect
            svg_parts.append(
                f'<rect class="mv-measure-bg" x="{x0 + 2:.1f}" y="{sys_top + 14:.1f}" '
                f'width="{bar_w - 4:.1f}" height="{system_h - 22:.1f}" rx="8" fill="transparent" />'
            )

            # Rehearsal mark if a section begins here
            if bar_num in section_starts:
                sec_label = escape(section_starts[bar_num])
                svg_parts.append(
                    f'<rect x="{x0 + 6:.1f}" y="{sys_top + 4:.1f}" width="{max(54, len(sec_label) * 7 + 14):.1f}" '
                    f'height="18" rx="4" fill="#f3eee5" stroke="#d3c9b8" stroke-width="1" />'
                )
                svg_parts.append(
                    f'<text x="{x0 + 13:.1f}" y="{sys_top + 16.5:.1f}" font-size="10.5" font-weight="600" '
                    f'font-family="Plus Jakarta Sans, sans-serif" fill="#1b1917">{sec_label}</text>'
                )

            # Bar number + chord symbol above measure
            svg_parts.append(
                f'<text x="{x0 + 8:.1f}" y="{sys_top + 38:.1f}" font-size="9.5" '
                f'font-family="JetBrains Mono, monospace" fill="#78716c">{bar_num}</text>'
            )
            if chord:
                svg_parts.append(
                    f'<text x="{x0 + 28:.1f}" y="{sys_top + 39:.1f}" font-size="13" font-weight="700" '
                    f'font-family="JetBrains Mono, monospace" fill="#b64823">{escape(chord_label(bar_chords))}</text>'
                )

            # Notes inside measure
            bar_notes = sorted(notes_by_bar.get(bar_num, []), key=lambda n: n.beat)[:8]
            if not bar_notes:
                # Rest measure ("0 - - -")
                cx = x0 + bar_w * 0.25
                svg_parts.append(
                    f'<text x="{cx:.1f}" y="{y_digit:.1f}" font-size="22" font-weight="600" '
                    f'font-family="JetBrains Mono, monospace" fill="#78716c" text-anchor="middle">0</text>'
                )
                for dash_i in range(3):
                    dx = cx + 28 + dash_i * 28
                    if dx < x1 - 14:
                        svg_parts.append(
                            f'<line x1="{dx - 5:.1f}" y1="{y_digit - 6.5:.1f}" x2="{dx + 5:.1f}" '
                            f'y2="{y_digit - 6.5:.1f}" stroke="#78716c" stroke-width="1.8" />'
                        )
            else:
                # Place each note proportionally by beat (1.0 .. 5.0)
                pad_l, pad_r = 24.0, 22.0
                span_w = max(bar_w - pad_l - pad_r, 40.0)
                last_x = x0 + pad_l - 22.0
                for note in bar_notes:
                    frac = max(0.0, min(0.88, (note.beat - first_beat) / bar_len))
                    nx = max(x0 + pad_l + frac * span_w, last_x + 22.0)
                    nx = min(nx, x1 - pad_r)
                    frag, nbox = _render_jianpu_note_group(note, nx, y_digit, ir)
                    svg_parts.append(frag)
                    note_boxes.append(nbox)
                    last_x = nx

            # Roman numeral subtly below measure
            if chord and chord.roman_numeral:
                svg_parts.append(
                    f'<text x="{x0 + 28:.1f}" y="{sys_top + 112:.1f}" font-size="11" '
                    f'font-family="JetBrains Mono, monospace" fill="#615a52">{escape(roman_label(bar_chords))}</text>'
                )

            # Closing barline (double barline on final measure)
            if bar_num == bar_list[-1]:
                svg_parts.append(
                    f'<line x1="{x1 - 5:.1f}" y1="{y_digit - 26:.1f}" x2="{x1 - 5:.1f}" y2="{y_digit + 18:.1f}" '
                    f'stroke="#1b1917" stroke-width="1.4" />'
                )
                svg_parts.append(
                    f'<line x1="{x1:.1f}" y1="{y_digit - 26:.1f}" x2="{x1:.1f}" y2="{y_digit + 18:.1f}" '
                    f'stroke="#1b1917" stroke-width="3.2" />'
                )
            else:
                svg_parts.append(
                    f'<line x1="{x1:.1f}" y1="{y_digit - 26:.1f}" x2="{x1:.1f}" y2="{y_digit + 18:.1f}" '
                    f'stroke="#1b1917" stroke-width="1.4" />'
                )

            svg_parts.append("</g>")
            measure_boxes.append(
                MeasureBox(
                    measure=bar_num,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    x=round(x0, 1),
                    y=round(sys_top + 14.0, 1),
                    width=round(bar_w, 1),
                    height=round(system_h - 22.0, 1),
                    system_index=sys_idx,
                )
            )

    svg_parts.append("</svg>")
    return SheetMusicResult(
        format="jianpu",
        engine="music_vibe_jianpu_svg:1.0",
        svg="\n".join(svg_parts),
        geometry=ScoreGeometry(width=width, height=total_h, measures=measure_boxes, notes=note_boxes),
    )
