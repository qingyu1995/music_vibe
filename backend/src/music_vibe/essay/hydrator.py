"""Programmatic citation validator and inline SVG score-excerpt hydrator for essays."""

from __future__ import annotations

import re

from music_vibe.essay.models import (
    CitationRef,
    CitationValidationReport,
    EssaySection,
    HydratedEssay,
    ScoreExcerpt,
)
from music_vibe.notation import render_sheet_music
from music_vibe.theory.ir import (
    MeasureInfo,
    MusicalIR,
    NotationFormat,
    Timeline,
    TrackMetadata,
    TrackNotes,
)

CITATION_RE = re.compile(r"\[\[m\.(\d+)(?:\s*[-–]\s*(\d+))?\]\]")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")


def slice_ir_for_measures(ir: MusicalIR, start_m: int, end_m: int) -> MusicalIR:
    """Create a compact sub-IR for measures [start_m..end_m] (capped at 4 bars) for inline SVG excerpts."""
    capped_end = min(end_m, start_m + 3)
    measures = [m for m in ir.timeline.measures if start_m <= m.number <= capped_end]
    if not measures:
        measures = [
            MeasureInfo(number=n, start_sec=(n - 1) * 2.0, end_sec=n * 2.0, key=ir.metadata.global_key.label)
            for n in range(start_m, capped_end + 1)
        ]

    # Re-number sliced bars to 1..k for clean standalone engraving while preserving original timestamps
    # (a sliced pickup bar keeps number 0 so it is still engraved as a short anacrusis bar)
    has_pickup = bool(measures) and measures[0].is_pickup
    offset = start_m if has_pickup else start_m - 1
    renumbered_measures = [
        m.model_copy(update={"number": m.number - offset})
        for m in measures
    ]
    sliced_harmony = [
        c.model_copy(update={"measure": c.measure - offset})
        for c in ir.harmony
        if start_m <= c.measure <= capped_end
    ]
    sliced_tracks: list[TrackNotes] = []
    for track in ir.tracks[:1]:
        t_notes = [
            n.model_copy(update={"measure": n.measure - offset})
            for n in track.notes
            if start_m <= n.measure <= capped_end
        ]
        sliced_tracks.append(track.model_copy(update={"notes": t_notes}))

    bar_label = f"m.{start_m}–{capped_end}" if capped_end > start_m else f"m.{start_m}"
    chords_preview = " → ".join(c.symbol for c in sliced_harmony)
    excerpt_title = f"Excerpt {bar_label}" + (f" · {chords_preview}" if chords_preview else "")

    return MusicalIR(
        metadata=TrackMetadata(
            title=excerpt_title,
            duration_sec=max(0.1, measures[-1].end_sec - measures[0].start_sec),
            genre_profile=ir.metadata.genre_profile,
            has_vocals=ir.metadata.has_vocals,
            has_guitar=ir.metadata.has_guitar,
            bpm_global=ir.metadata.bpm_global,
            time_signature=ir.metadata.time_signature,
            feel=ir.metadata.feel,
            global_key=ir.metadata.global_key,
        ),
        timeline=Timeline(
            measures=renumbered_measures,
            beats_per_bar=ir.timeline.beats_per_bar,
            pickup_beats=ir.timeline.pickup_beats if has_pickup else 0,
        ),
        harmony=sliced_harmony,
        tracks=sliced_tracks,
    )


def _validate_citation(
    token: str,
    start_m: int,
    end_m: int,
    ir: MusicalIR,
    max_measure: int,
) -> CitationRef:
    measure_map = {m.number: m for m in ir.timeline.measures}
    # Bar 0 is a valid citation target only when the track has a pickup (anacrusis) bar.
    min_measure = 0 if 0 in measure_map else 1
    if start_m < min_measure or end_m < start_m or end_m > max_measure:
        return CitationRef(
            token=token,
            start_measure=start_m,
            end_measure=end_m,
            start_sec=0.0,
            end_sec=0.0,
            valid=False,
            reason=f"Measure range m.{start_m}–{end_m} is outside track bounds ({min_measure}..{max_measure}).",
        )

    m_start = measure_map.get(start_m)
    m_end = measure_map.get(end_m)
    start_sec = m_start.start_sec if m_start else round((start_m - 1) * (240.0 / max(ir.metadata.bpm_global, 60.0)), 2)
    end_sec = m_end.end_sec if m_end else round(end_m * (240.0 / max(ir.metadata.bpm_global, 60.0)), 2)

    chords = [c for c in ir.harmony if start_m <= c.measure <= end_m]
    return CitationRef(
        token=token,
        start_measure=start_m,
        end_measure=end_m,
        start_sec=round(start_sec, 2),
        end_sec=round(end_sec, 2),
        valid=True,
        chords=[c.symbol for c in chords],
        roman_numerals=[c.roman_numeral for c in chords if c.roman_numeral],
    )


def _extract_citations_from_text(text: str, ir: MusicalIR, max_measure: int) -> list[CitationRef]:
    refs: list[CitationRef] = []
    seen: set[str] = set()
    for match in CITATION_RE.finditer(text):
        token = match.group(0)
        if token in seen:
            continue
        seen.add(token)
        s_m = int(match.group(1))
        e_m = int(match.group(2)) if match.group(2) else s_m
        refs.append(_validate_citation(token, s_m, e_m, ir, max_measure))
    return refs


def _split_markdown_sections(markdown: str) -> list[tuple[str, int, str]]:
    """Split essay Markdown into (title, level, body_markdown) sections by ## headings."""
    lines = markdown.splitlines()
    sections: list[tuple[str, int, str]] = []
    cur_title = "Overview"
    cur_level = 2
    cur_body: list[str] = []

    for line in lines:
        m = HEADING_RE.match(line)
        if m and len(m.group(1)) == 2:
            if cur_body and any(ln.strip() for ln in cur_body):
                sections.append((cur_title, cur_level, "\n".join(cur_body).strip()))
            cur_title = m.group(2).strip()
            cur_level = 2
            cur_body = []
        elif m and len(m.group(1)) == 1 and not sections and not cur_body:
            # Skip top-level H1 title line (displayed in header)
            continue
        else:
            cur_body.append(line)

    if cur_body and any(ln.strip() for ln in cur_body):
        sections.append((cur_title, cur_level, "\n".join(cur_body).strip()))
    return sections


def validate_and_hydrate_essay(
    markdown: str,
    ir: MusicalIR,
    *,
    project_id: str,
    depth: str = "intermediate",
    provider: str = "antigravity",
    language: str = "en",
    excerpt_format: NotationFormat = "jianpu",
    max_excerpts: int = 3,
) -> HydratedEssay:
    """Validate all [[m.X]] citations against Canonical IR and embed mini SVG score excerpts."""
    max_measure = max(
        (m.number for m in ir.timeline.measures),
        default=max((c.measure for c in ir.harmony), default=1),
    )

    all_citations = _extract_citations_from_text(markdown, ir, max_measure)
    valid_cites = [c for c in all_citations if c.valid]
    invalid_cites = [c for c in all_citations if not c.valid]

    warnings = [c.reason for c in invalid_cites if c.reason]
    total = len(all_citations)
    grounded_ratio = round(len(valid_cites) / total, 3) if total > 0 else 1.0
    validation = CitationValidationReport(
        total_citations=total,
        valid_count=len(valid_cites),
        invalid_count=len(invalid_cites),
        grounded_ratio=grounded_ratio,
        warnings=warnings,
    )

    # Render up to max_excerpts crisp mini SVG score excerpts for distinct valid cited passages
    excerpts: list[ScoreExcerpt] = []
    excerpt_by_range: dict[tuple[int, int], ScoreExcerpt] = {}
    safe_fmt: NotationFormat = excerpt_format if excerpt_format in {"western", "jianpu", "guitar_tab"} else "jianpu"

    raw_sections = _split_markdown_sections(markdown)
    sections: list[EssaySection] = []
    used_slugs: set[str] = set()

    for idx, (sec_title, level, body) in enumerate(raw_sections):
        base_slug = re.sub(r"[^a-z0-9]+", "-", sec_title.lower()).strip("-") or f"sec-{idx + 1}"
        sec_slug = base_slug if base_slug not in used_slugs else f"{base_slug}-{idx + 1}"
        used_slugs.add(sec_slug)
        sec_cites = _extract_citations_from_text(body, ir, max_measure)
        sec_excerpt_id: str | None = None

        # Attach an inline SVG score excerpt to harmonic, melodic, vocal, or guided listening sections
        first_valid = next((c for c in sec_cites if c.valid), None)
        if first_valid and len(excerpts) < max_excerpts:
            key = (first_valid.start_measure, min(first_valid.end_measure, first_valid.start_measure + 3))
            if key not in excerpt_by_range:
                sub_ir = slice_ir_for_measures(ir, key[0], key[1])
                rendered = render_sheet_music(sub_ir, safe_fmt)
                ex_id = f"excerpt_{len(excerpts) + 1}"
                chords_str = " → ".join(first_valid.chords[:4])
                romans_str = " → ".join(first_valid.roman_numerals[:4])
                caption = (
                    f"m.{key[0]}–{key[1]}" if key[1] > key[0] else f"m.{key[0]}"
                ) + (f" · {chords_str} ({romans_str})" if chords_str else "")
                ex = ScoreExcerpt(
                    id=ex_id,
                    title=sub_ir.metadata.title,
                    start_measure=key[0],
                    end_measure=key[1],
                    start_sec=first_valid.start_sec,
                    end_sec=first_valid.end_sec,
                    notation_format=safe_fmt,
                    svg=rendered.svg,
                    caption=caption,
                )
                excerpts.append(ex)
                excerpt_by_range[key] = ex
            sec_excerpt_id = excerpt_by_range[key].id

        sections.append(
            EssaySection(
                id=sec_slug,
                title=sec_title,
                level=level,
                body_markdown=body,
                citations=sec_cites,
                excerpt_id=sec_excerpt_id,
            )
        )

    return HydratedEssay(
        project_id=project_id,
        title=ir.metadata.title,
        genre_profile=ir.metadata.genre_profile,
        depth=depth,
        provider=provider,
        language=language,
        markdown=markdown,
        sections=sections,
        citations=all_citations,
        excerpts=excerpts,
        validation=validation,
    )
