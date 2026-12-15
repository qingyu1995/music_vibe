"""Guitar Tablature (TAB) & Pop/Jazz Chord Diagram vector SVG engraver."""

from __future__ import annotations

from dataclasses import dataclass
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
from music_vibe.theory.ir import ChordEvent, MusicalIR, NoteEvent
from music_vibe.theory.music_utils import GUITAR_OPEN_MIDI, TONIC_TO_PC, midi_to_guitar_tab


@dataclass(frozen=True)
class GuitarVoicing:
    """6-string voicing ordered from Low E (string 6) to High e (string 1); -1 = muted."""

    symbol: str
    frets: tuple[int, int, int, int, int, int]


# Curated idiomatic Pop & Jazz guitar voicings (Low E -> High e)
KNOWN_VOICINGS: dict[str, tuple[int, int, int, int, int, int]] = {
    "C": (-1, 3, 2, 0, 1, 0),
    "Cadd9": (-1, 3, 2, 0, 3, 0),
    "Cmaj7": (-1, 3, 2, 0, 0, 0),
    "Cm": (-1, 3, 5, 5, 4, 3),
    "Cm7": (-1, 3, 5, 3, 4, 3),
    "Cm9": (-1, 3, 1, 3, 3, -1),
    "D": (-1, -1, 0, 2, 3, 2),
    "Dsus2": (-1, -1, 0, 2, 3, 0),
    "Dsus4": (-1, -1, 0, 2, 3, 3),
    "Dm": (-1, -1, 0, 2, 3, 1),
    "Dm7": (-1, -1, 0, 2, 1, 1),
    "D7": (-1, -1, 0, 2, 1, 2),
    "E": (0, 2, 2, 1, 0, 0),
    "Em": (0, 2, 2, 0, 0, 0),
    "Em7": (0, 2, 2, 0, 3, 0),
    "E7": (0, 2, 0, 1, 0, 0),
    "F": (1, 3, 3, 2, 1, 1),
    "Fmaj7": (-1, -1, 3, 2, 1, 0),
    "F7": (1, 3, 1, 2, 1, 1),
    "F13": (1, -1, 1, 2, 3, -1),
    "G": (3, 2, 0, 0, 0, 3),
    "Gadd9": (3, 2, 0, 2, 0, 3),
    "Gmaj7": (3, 2, 0, 0, 0, 2),
    "G7": (3, 2, 0, 0, 0, 1),
    "Gm7": (3, 5, 3, 3, 3, 3),
    "A": (-1, 0, 2, 2, 2, 0),
    "Am": (-1, 0, 2, 2, 1, 0),
    "Am7": (-1, 0, 2, 0, 1, 0),
    "A7": (-1, 0, 2, 0, 2, 0),
    "Bb": (-1, 1, 3, 3, 3, 1),
    "Bbmaj7": (-1, 1, 3, 2, 3, 1),
    "Bm7": (-1, 2, 4, 2, 3, 2),
    "B7": (-1, 2, 1, 2, 0, 2),
    "B7#11": (-1, 2, 3, 2, 4, -1),
}

# Open string pitch classes ordered Low E (str 6) -> High e (str 1)
OPEN_PCS_LOW_TO_HIGH = (4, 9, 2, 7, 11, 4)


def voicing_for_chord(chord: ChordEvent) -> GuitarVoicing:
    """Look up an idiomatic Pop/Jazz guitar voicing or synthesize a playable 4-fret voicing."""
    base_sym = chord.symbol.split("/")[0].strip()
    if base_sym in KNOWN_VOICINGS:
        return GuitarVoicing(symbol=chord.symbol, frets=KNOWN_VOICINGS[base_sym])

    # Algorithmic fallback: find a compact 4-fret voicing containing root + chord tones
    root_pc = TONIC_TO_PC.get(chord.root, 0)
    target_pcs = {TONIC_TO_PC[p] for p in chord.pitch_classes if p in TONIC_TO_PC} or {
        root_pc,
        (root_pc + (3 if "min" in chord.quality else 4)) % 12,
        (root_pc + 7) % 12,
    }
    # Anchor root on A string (string 5, open pc=9) or E string (string 6, open pc=4)
    a_fret = (root_pc - 9) % 12
    e_fret = (root_pc - 4) % 12
    base_fret = a_fret if a_fret <= 7 else e_fret
    min_f = max(1, base_fret)
    max_f = min_f + 3

    frets: list[int] = []
    for s_idx, open_pc in enumerate(OPEN_PCS_LOW_TO_HIGH):
        chosen = -1
        if s_idx == 0 and e_fret == base_fret:
            chosen = e_fret
        elif s_idx == 1 and a_fret == base_fret:
            chosen = a_fret
        else:
            for f in range(min_f, max_f + 1):
                if (open_pc + f) % 12 in target_pcs:
                    chosen = f
                    break
            if chosen == -1 and open_pc in target_pcs and base_fret <= 2:
                chosen = 0
        frets.append(chosen)

    return GuitarVoicing(symbol=chord.symbol, frets=tuple(frets))  # type: ignore[arg-type]


def _render_chord_diagram(voicing: GuitarVoicing, x: float, y: float) -> str:
    """Render a compact 6-string x 4-fret Pop/Jazz chord box SVG group."""
    box_w = 56.0
    box_h = 48.0
    str_gap = box_w / 5.0
    fret_gap = box_h / 4.0

    played = [f for f in voicing.frets if f > 0]
    min_fret = min(played) if played else 1
    max_fret = max(played) if played else 1
    base_fret = 1 if max_fret <= 4 else min_fret

    parts = [
        f'<g class="mv-chord-diagram" transform="translate({x:.1f},{y:.1f})">',
        (f'<text x="{box_w / 2:.1f}" y="-14" text-anchor="middle" font-size="11.5" font-weight="700" '
        f'font-family="JetBrains Mono, monospace" fill="#1b1917">{escape(voicing.symbol)}</text>'),
    ]

    # Top nut or base fret indicator
    nut_w = 3.2 if base_fret == 1 else 1.2
    parts.append(f'<line x1="0" y1="0" x2="{box_w:.1f}" y2="0" stroke="#1b1917" stroke-width="{nut_w}" />')
    if base_fret > 1:
        parts.append(
            f'<text x="-6" y="12" text-anchor="end" font-size="9.5" font-weight="600" '
            f'font-family="JetBrains Mono, monospace" fill="#615a52">{base_fret}fr</text>'
        )

    # Horizontal fret wires
    for f_i in range(1, 5):
        fy = f_i * fret_gap
        parts.append(f'<line x1="0" y1="{fy:.1f}" x2="{box_w:.1f}" y2="{fy:.1f}" stroke="#a8a29e" stroke-width="1" />')

    # Vertical string lines + dots / open / muted markers
    for s_i, fret in enumerate(voicing.frets):
        sx = s_i * str_gap
        parts.append(f'<line x1="{sx:.1f}" y1="0" x2="{sx:.1f}" y2="{box_h:.1f}" stroke="#57534e" stroke-width="1" />')
        if fret < 0:
            parts.append(
                f'<text x="{sx:.1f}" y="-4" text-anchor="middle" font-size="8.5" '
                f'font-family="Plus Jakarta Sans, sans-serif" fill="#78716c">×</text>'
            )
        elif fret == 0:
            parts.append(f'<circle cx="{sx:.1f}" cy="-6.5" r="2.7" fill="none" stroke="#1b1917" stroke-width="1.1" />')
        else:
            rel = fret - base_fret + 1
            if 1 <= rel <= 4:
                cy = (rel - 0.5) * fret_gap
                parts.append(f'<circle cx="{sx:.1f}" cy="{cy:.1f}" r="3.6" fill="#b64823" />')

    parts.append("</g>")
    return "\n".join(parts)


def render_guitar_tab_svg(ir: MusicalIR, *, bars_per_system: int = 4) -> SheetMusicResult:
    """Render 6-string Guitar Tablature (TAB) + Pop/Jazz Chord Diagrams SVG with sync geometry."""
    width = 1000.0
    margin_x = 42.0
    header_h = 74.0

    # Deduplicate chord diagrams (up to 8 unique chords across track)
    unique_voicings: list[GuitarVoicing] = []
    seen_syms: set[str] = set()
    for ch in ir.harmony:
        if ch.symbol not in seen_syms:
            seen_syms.add(ch.symbol)
            unique_voicings.append(voicing_for_chord(ch))
            if len(unique_voicings) >= 8:
                break

    diagrams_h = 98.0 if unique_voicings else 0.0
    system_h = 152.0
    string_gap = 12.5
    tab_height = string_gap * 5.0

    chord_map = chords_by_bar(ir)
    section_starts = {s.start_measure: s.label for s in ir.sections}
    measure_by_num = {m.number: m for m in ir.timeline.measures}

    # Prefer dedicated guitar track if present, otherwise adapt lead track ergonomically
    chosen_track = next((t for t in ir.tracks if t.role == "guitar"), ir.tracks[0] if ir.tracks else None)
    lead_notes = chosen_track.notes if chosen_track else []
    notes_by_bar: dict[int, list[NoteEvent]] = {}
    for n in lead_notes:
        notes_by_bar.setdefault(n.measure, []).append(n)

    bar_list = bar_numbers(ir, extra_max=max((n.measure for n in lead_notes), default=0))
    num_bars = len(bar_list)
    num_systems = (num_bars + bars_per_system - 1) // bars_per_system
    total_h = header_h + diagrams_h + num_systems * system_h + 28.0
    usable_w = width - 2 * margin_x - 30.0  # Reserve 30px for TAB clef on left

    svg_parts: list[str] = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {total_h:.0f}" '
        f'width="100%" class="mv-score-svg mv-tab-svg">'),
        f'<rect x="0" y="0" width="{width:.0f}" height="{total_h:.0f}" fill="#ffffff" />',
        (f'<text x="{width / 2:.1f}" y="34" text-anchor="middle" font-size="22" font-weight="600" '
        f'font-family="Newsreader, Georgia, serif" fill="#1b1917">{escape(ir.metadata.title)}</text>'),
        (f'<text x="{margin_x:.1f}" y="58" font-size="12" font-family="JetBrains Mono, monospace" fill="#44403c">'
        f'Key: {escape(ir.metadata.global_key.label)} · {round(ir.metadata.bpm_global)} BPM ({escape(ir.metadata.feel.type)}) · Standard Tuning (E A D G B e)</text>'),
        (f'<text x="{width - margin_x:.1f}" y="58" text-anchor="end" font-size="11" '
        f'font-family="Plus Jakarta Sans, sans-serif" fill="#78716c">Guitar Tablature (TAB)</text>'),
    ]

    # Render Chord Diagram Strip
    if unique_voicings:
        strip_y = header_h + 28.0
        spacing = min(112.0, (width - 2 * margin_x) / max(len(unique_voicings), 1))
        start_x = margin_x + 16.0
        for idx, v in enumerate(unique_voicings):
            svg_parts.append(_render_chord_diagram(v, start_x + idx * spacing, strip_y))
        sep_y = header_h + diagrams_h - 6.0
        svg_parts.append(
            f'<line x1="{margin_x:.1f}" y1="{sep_y:.1f}" x2="{width - margin_x:.1f}" y2="{sep_y:.1f}" '
            f'stroke="#e4ddd1" stroke-width="1" />'
        )

    measure_boxes: list[MeasureBox] = []
    note_boxes: list[NoteBox] = []
    tuning_labels = ("e", "B", "G", "D", "A", "E")

    for sys_idx in range(num_systems):
        row_bars = bar_list[sys_idx * bars_per_system : (sys_idx + 1) * bars_per_system]
        bars_in_row = len(row_bars)
        bar_w = usable_w / float(bars_per_system)

        sys_top = header_h + diagrams_h + sys_idx * system_h
        staff_top = sys_top + 46.0
        staff_x0 = margin_x + 30.0
        staff_x1 = staff_x0 + bars_in_row * bar_w

        # 6 horizontal guitar strings across active bars
        for s_idx in range(6):
            sy = staff_top + s_idx * string_gap
            svg_parts.append(
                f'<text x="{margin_x + 4:.1f}" y="{sy + 3.5:.1f}" font-size="9" '
                f'font-family="JetBrains Mono, monospace" fill="#78716c">{tuning_labels[s_idx]}</text>'
            )
            svg_parts.append(
                f'<line x1="{margin_x + 16:.1f}" y1="{sy:.1f}" x2="{staff_x1:.1f}" y2="{sy:.1f}" '
                f'stroke="#a8a29e" stroke-width="1" />'
            )

        # Vertical TAB emblem
        for t_idx, ch in enumerate(("T", "A", "B")):
            ty = staff_top + 14.0 + t_idx * 20.0
            svg_parts.append(
                f'<text x="{margin_x + 22:.1f}" y="{ty:.1f}" text-anchor="middle" font-size="13" '
                f'font-weight="700" font-family="Plus Jakarta Sans, sans-serif" fill="#1b1917">{ch}</text>'
            )
        svg_parts.append(
            f'<line x1="{margin_x + 16:.1f}" y1="{staff_top:.1f}" x2="{margin_x + 16:.1f}" '
            f'y2="{staff_top + tab_height:.1f}" stroke="#1b1917" stroke-width="1.6" />'
        )

        for local_i in range(bars_in_row):
            bar_num = row_bars[local_i]
            x0 = staff_x0 + local_i * bar_w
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
            svg_parts.append(
                f'<rect class="mv-measure-bg" x="{x0 + 1:.1f}" y="{sys_top + 16:.1f}" '
                f'width="{bar_w - 2:.1f}" height="{system_h - 24:.1f}" rx="8" fill="transparent" />'
            )

            if bar_num in section_starts:
                sec_label = escape(section_starts[bar_num])
                svg_parts.append(
                    f'<rect x="{x0 + 4:.1f}" y="{sys_top + 2:.1f}" width="{max(54, len(sec_label) * 7 + 14):.1f}" '
                    f'height="17" rx="4" fill="#f3eee5" stroke="#d3c9b8" stroke-width="1" />'
                )
                svg_parts.append(
                    f'<text x="{x0 + 10:.1f}" y="{sys_top + 14:.1f}" font-size="10" font-weight="600" '
                    f'font-family="Plus Jakarta Sans, sans-serif" fill="#1b1917">{sec_label}</text>'
                )

            svg_parts.append(
                f'<text x="{x0 + 6:.1f}" y="{sys_top + 36:.1f}" font-size="9.5" '
                f'font-family="JetBrains Mono, monospace" fill="#78716c">{bar_num}</text>'
            )
            if chord:
                svg_parts.append(
                    f'<text x="{x0 + 26:.1f}" y="{sys_top + 36:.1f}" font-size="12.5" font-weight="700" '
                    f'font-family="JetBrains Mono, monospace" fill="#b64823">{escape(chord_label(bar_chords))}</text>'
                )

            bar_notes = sorted(notes_by_bar.get(bar_num, []), key=lambda n: n.beat)[:8]
            if bar_notes:
                pad_l, pad_r = 22.0, 18.0
                span_w = max(bar_w - pad_l - pad_r, 36.0)
                last_x = x0 + pad_l - 20.0
                for note in bar_notes:
                    pos = note.guitar_tab or midi_to_guitar_tab(note.midi)
                    if pos is None:
                        continue
                    frac = max(0.0, min(0.88, (note.beat - first_beat) / bar_len))
                    nx = min(max(x0 + pad_l + frac * span_w, last_x + 20.0), x1 - pad_r)
                    ny = staff_top + (pos.string - 1) * string_gap

                    svg_parts.append(
                        f'<g class="mv-note" data-note-id="{escape(note.id)}" data-measure-num="{bar_num}" '
                        f'data-start-sec="{note.start_sec}" data-end-sec="{note.end_sec}">'
                    )
                    # Knockout white pill behind fret number so string line stays clean
                    svg_parts.append(
                        f'<rect x="{nx - 8:.1f}" y="{ny - 6.5:.1f}" width="16" height="13" rx="3" fill="#ffffff" />'
                    )
                    svg_parts.append(
                        f'<text x="{nx:.1f}" y="{ny + 4:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" '
                        f'font-family="JetBrains Mono, monospace" fill="#1b1917">{pos.fret}</text>'
                    )
                    # Rhythm stem below TAB staff
                    stem_top = staff_top + tab_height + 4.0
                    stem_bot = stem_top + (12.0 if note.duration_beats >= 1.8 else 18.0)
                    svg_parts.append(
                        f'<line x1="{nx:.1f}" y1="{stem_top:.1f}" x2="{nx:.1f}" y2="{stem_bot:.1f}" '
                        f'stroke="#44403c" stroke-width="1.3" />'
                    )
                    if note.duration_beats <= 0.65:
                        svg_parts.append(
                            f'<line x1="{nx:.1f}" y1="{stem_bot:.1f}" x2="{nx + 7:.1f}" y2="{stem_bot - 4:.1f}" '
                            f'stroke="#44403c" stroke-width="1.4" />'
                        )
                    svg_parts.append("</g>")
                    note_boxes.append(
                        NoteBox(
                            note_id=note.id,
                            measure=bar_num,
                            start_sec=note.start_sec,
                            end_sec=note.end_sec,
                            x=round(nx - 9.0, 1),
                            y=round(ny - 8.0, 1),
                            width=18.0,
                            height=16.0,
                        )
                    )
                    last_x = nx
            elif chord:
                # Render strummed chord voicing fret stack on beat 1 when no lead note exists
                voicing = voicing_for_chord(chord)
                cx = x0 + 26.0
                # voicing.frets is Low E (idx 0 = str 6) -> High e (idx 5 = str 1)
                for idx, fret in enumerate(voicing.frets):
                    if fret < 0:
                        continue
                    string_num = 6 - idx
                    ny = staff_top + (string_num - 1) * string_gap
                    svg_parts.append(
                        f'<rect x="{cx - 7:.1f}" y="{ny - 5.5:.1f}" width="14" height="11" rx="2" fill="#ffffff" />'
                    )
                    svg_parts.append(
                        f'<text x="{cx:.1f}" y="{ny + 3.5:.1f}" text-anchor="middle" font-size="10.5" font-weight="600" '
                        f'font-family="JetBrains Mono, monospace" fill="#44403c">{fret}</text>'
                    )

            if chord and chord.roman_numeral:
                svg_parts.append(
                    f'<text x="{x0 + 26:.1f}" y="{staff_top + tab_height + 36:.1f}" font-size="10.5" '
                    f'font-family="JetBrains Mono, monospace" fill="#615a52">{escape(roman_label(bar_chords))}</text>'
                )

            # Closing barline
            if bar_num == bar_list[-1]:
                svg_parts.append(
                    f'<line x1="{x1 - 5:.1f}" y1="{staff_top:.1f}" x2="{x1 - 5:.1f}" y2="{staff_top + tab_height:.1f}" '
                    f'stroke="#1b1917" stroke-width="1.3" />'
                )
                svg_parts.append(
                    f'<line x1="{x1:.1f}" y1="{staff_top:.1f}" x2="{x1:.1f}" y2="{staff_top + tab_height:.1f}" '
                    f'stroke="#1b1917" stroke-width="3.2" />'
                )
            else:
                svg_parts.append(
                    f'<line x1="{x1:.1f}" y1="{staff_top:.1f}" x2="{x1:.1f}" y2="{staff_top + tab_height:.1f}" '
                    f'stroke="#1b1917" stroke-width="1.3" />'
                )

            svg_parts.append("</g>")
            measure_boxes.append(
                MeasureBox(
                    measure=bar_num,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    x=round(x0, 1),
                    y=round(sys_top + 16.0, 1),
                    width=round(bar_w, 1),
                    height=round(system_h - 24.0, 1),
                    system_index=sys_idx,
                )
            )

    svg_parts.append("</svg>")
    _ = GUITAR_OPEN_MIDI  # Keep tuning reference aligned with music_utils
    return SheetMusicResult(
        format="guitar_tab",
        engine="music_vibe_guitar_tab_svg:1.0",
        svg="\n".join(svg_parts),
        geometry=ScoreGeometry(width=width, height=total_h, measures=measure_boxes, notes=note_boxes),
        chord_diagrams_count=len(unique_voicings),
    )
