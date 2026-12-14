"""Grounded music theory & vocal performance essay engine."""

from music_vibe.essay.exporter import export_essay_markdown, export_essay_print_html
from music_vibe.essay.hydrator import slice_ir_for_measures, validate_and_hydrate_essay
from music_vibe.essay.models import (
    CitationRef,
    CitationValidationReport,
    EssaySection,
    HydratedEssay,
    ScoreExcerpt,
)
from music_vibe.essay.rubrics import (
    DEPTH_GUIDANCE,
    build_essay_prompt,
    build_essay_rubric,
    build_verified_fact_pack,
    render_grounded_template_essay,
)

__all__ = [
    "DEPTH_GUIDANCE",
    "CitationRef",
    "CitationValidationReport",
    "EssaySection",
    "HydratedEssay",
    "ScoreExcerpt",
    "build_essay_prompt",
    "build_essay_rubric",
    "build_verified_fact_pack",
    "export_essay_markdown",
    "export_essay_print_html",
    "render_grounded_template_essay",
    "slice_ir_for_measures",
    "validate_and_hydrate_essay",
]
