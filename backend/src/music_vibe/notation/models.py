"""Typed geometry and rendered SVG payload models for synchronized sheet music."""

from __future__ import annotations

from pydantic import BaseModel, Field

from music_vibe.theory.ir import NotationFormat


class MeasureBox(BaseModel):
    measure: int
    start_sec: float
    end_sec: float
    x: float
    y: float
    width: float
    height: float
    system_index: int = 0


class NoteBox(BaseModel):
    note_id: str
    measure: int
    start_sec: float
    end_sec: float
    x: float
    y: float
    width: float
    height: float


class ScoreGeometry(BaseModel):
    width: float
    height: float
    measures: list[MeasureBox] = Field(default_factory=list)
    notes: list[NoteBox] = Field(default_factory=list)


class SheetMusicResult(BaseModel):
    format: NotationFormat
    engine: str
    svg: str
    geometry: ScoreGeometry
    chord_diagrams_count: int = 0
