"""Typed schemas for validated, citation-hydrated essays with embedded SVG score excerpts."""

from __future__ import annotations

from pydantic import BaseModel, Field

from music_vibe.theory.ir import NotationFormat


class CitationRef(BaseModel):
    token: str  # Raw token, e.g. "[[m.1-4]]"
    start_measure: int
    end_measure: int
    start_sec: float
    end_sec: float
    valid: bool = True
    chords: list[str] = Field(default_factory=list)
    roman_numerals: list[str] = Field(default_factory=list)
    reason: str | None = None


class ScoreExcerpt(BaseModel):
    id: str
    title: str
    start_measure: int
    end_measure: int
    start_sec: float
    end_sec: float
    notation_format: NotationFormat
    svg: str
    caption: str


class EssaySection(BaseModel):
    id: str
    title: str
    level: int = 2
    body_markdown: str
    citations: list[CitationRef] = Field(default_factory=list)
    excerpt_id: str | None = None


class CitationValidationReport(BaseModel):
    total_citations: int = 0
    valid_count: int = 0
    invalid_count: int = 0
    grounded_ratio: float = 1.0
    warnings: list[str] = Field(default_factory=list)


class HydratedEssay(BaseModel):
    project_id: str
    title: str
    genre_profile: str
    depth: str = "intermediate"
    provider: str = "antigravity"
    language: str = "en"
    markdown: str
    sections: list[EssaySection] = Field(default_factory=list)
    citations: list[CitationRef] = Field(default_factory=list)
    excerpts: list[ScoreExcerpt] = Field(default_factory=list)
    validation: CitationValidationReport = Field(default_factory=CitationValidationReport)
