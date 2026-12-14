"""Pluggable LLMProvider interface (Gemini, Claude, Antigravity handoff, and local grounded fallback)."""

from __future__ import annotations

import json
import uuid
from typing import Protocol, runtime_checkable

from music_vibe.profiles.base import GenreProfile
from music_vibe.storyboard.schema import QAComparisonOption, QAComparisonSegment
from music_vibe.theory.ir import MusicalIR


def build_fact_pack(ir: MusicalIR, profile: GenreProfile) -> str:
    """Create a compact, strictly verified ground-truth JSON summary for LLM prompting."""
    payload = {
        "title": ir.metadata.title,
        "genre_profile": profile.display_name,
        "key": ir.metadata.global_key.label,
        "bpm": ir.metadata.bpm_global,
        "time_signature": ir.metadata.time_signature,
        "feel": ir.metadata.feel.model_dump(),
        "has_vocals": ir.vocal_analysis.present,
        "sections": [s.model_dump() for s in ir.sections],
        "progressions": [p.model_dump() for p in ir.progressions],
        "harmony": [
            {
                "measure": c.measure,
                "symbol": c.symbol,
                "roman_numeral": c.roman_numeral,
                "function": c.function,
                "recommended_scale": c.recommended_scale,
            }
            for c in ir.harmony
        ],
        "vocal_analysis": ir.vocal_analysis.model_dump() if ir.vocal_analysis.present else None,
        "theory_findings": [f.model_dump() for f in ir.theory_findings],
        "essay_focus_points": list(profile.essay_focus_points),
    }
    return json.dumps(payload, indent=2)


@runtime_checkable
class LLMProvider(Protocol):
    """Provider-agnostic interface for grounded theory essays and video draft Q&A."""

    provider_name: str

    async def generate_essay(
        self,
        ir: MusicalIR,
        profile: GenreProfile,
        *,
        depth: str = "intermediate",
        custom_focus: str | None = None,
    ) -> str:
        """Synthesize a grounded Markdown music theory & vocal analysis essay."""

    async def answer_draft_qa(
        self,
        ir: MusicalIR,
        *,
        anchor_measure: int,
        question: str,
        alternative_chord: str | None = None,
    ) -> QAComparisonSegment:
        """Generate a Pause-and-Compare Q&A segment for the video timeline."""


class GroundedTemplateProvider:
    """Deterministic zero-key provider used in offline/test or Antigravity handoff mode.

    In Antigravity Plugin mode, this generates an immediate grounded draft that the
    Antigravity agent can then enrich directly via the `save_essay` / `save_storyboard`
    MCP tools with zero separate Cloud LLM API keys.
    """

    def __init__(self, provider_name: str = "antigravity_local_draft") -> None:
        self.provider_name = provider_name

    async def generate_essay(
        self,
        ir: MusicalIR,
        profile: GenreProfile,
        *,
        depth: str = "intermediate",
        custom_focus: str | None = None,
    ) -> str:
        prog_lines = "\n".join(
            f"- **m.{p.measure_range[0]}–{p.measure_range[1]}**: *{p.label}* (`{' → '.join(p.roman_sequence)}`)"
            for p in ir.progressions
        ) or "- Harmony extracted across all measures."

        section_lines = "\n".join(
            f"- **{s.label}** (`m.{s.start_measure}–{s.end_measure}`, `{s.start_sec:.1f}s–{s.end_sec:.1f}s`) — Visual focus: `{s.recommended_visual_focus}`"
            for s in ir.sections
        )

        vocal_block = ""
        if ir.vocal_analysis.present:
            vrange = ir.vocal_analysis.range
            vsum = ir.vocal_analysis.overall_summary
            event_lines = "\n".join(
                f"- **m.{e.measure_range[0]}–{e.measure_range[1]}** (`{e.technique}`): {e.critique}"
                for e in ir.vocal_analysis.events
            )
            vocal_block = (
                "\n## 4. Vocal Performance Analysis\n"
                f"- **Vocal Range**: {vrange.low}–{vrange.high} (tessitura {vrange.tessitura})\n"
                f"- **Pitch Accuracy**: {int((vsum.pitch_accuracy_score if vsum else 0.0) * 100)}% | "
                f"**Avg Vibrato**: {vsum.vibrato_avg_rate_hz if vsum else 0.0:.1f} Hz | "
                f"**Dynamic Range**: {vsum.dynamic_range_db if vsum else 0.0:.1f} dB\n\n"
                f"{event_lines}\n"
            )

        focus_note = f"\n> **Custom Focus**: {custom_focus}\n" if custom_focus else ""

        return (
            f"# {ir.metadata.title} — Music Theory Analysis\n\n"
            f"*Profile: **{profile.display_name}** | Depth: **{depth}** | Generator: `{self.provider_name}`*\n"
            f"{focus_note}\n"
            "## 1. At-a-Glance Musical Profile\n"
            f"- **Key Center**: {ir.metadata.global_key.label}\n"
            f"- **Tempo & Feel**: {ir.metadata.bpm_global:.0f} BPM ({ir.metadata.time_signature}, {ir.metadata.feel.type})\n"
            f"- **Vocals Detected**: {'Yes (Vocal Performance Pass active)' if ir.vocal_analysis.present else 'No (Instrumental)'}\n\n"
            "## 2. Form & Structural Arc\n"
            f"{section_lines}\n\n"
            "## 3. Harmonic & Progression Analysis\n"
            f"{prog_lines}\n"
            f"{vocal_block}"
        )

    async def answer_draft_qa(
        self,
        ir: MusicalIR,
        *,
        anchor_measure: int,
        question: str,
        alternative_chord: str | None = None,
    ) -> QAComparisonSegment:
        chord = next((c for c in ir.harmony if c.measure == anchor_measure), ir.harmony[0] if ir.harmony else None)
        orig_symbol = chord.symbol if chord else "I"
        orig_pcs = chord.pitch_classes if chord else ["C", "E", "G"]
        trigger_sec = chord.start_sec if chord else 0.0
        alt_symbol = alternative_chord or ("F7" if "B7" in orig_symbol else "IV")

        return QAComparisonSegment(
            id=f"qa_{uuid.uuid4().hex[:8]}",
            anchor_measure=anchor_measure,
            trigger_sec=trigger_sec,
            question=question,
            explanation=(
                f"At measure {anchor_measure}, {orig_symbol} creates distinct voice-leading tension and color "
                f"compared with {alt_symbol}. Listen to Original (A) vs. Alternative (B) back-to-back to hear the contrast."
            ),
            original=QAComparisonOption(
                label=f"Original (A): {orig_symbol}",
                chord_symbol=orig_symbol,
                pitch_classes=orig_pcs,
            ),
            alternative=QAComparisonOption(
                label=f"Alternative (B): {alt_symbol}",
                chord_symbol=alt_symbol,
                pitch_classes=[],
            ),
            duration_sec=12.0,
        )
