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
        "key_confidence": ir.metadata.global_key.confidence,
        "bpm": ir.metadata.bpm_global,
        "time_signature": ir.metadata.time_signature,
        "pickup_beats": ir.timeline.pickup_beats,
        "meter_confidence": ir.timeline.meter_confidence,
        "key_regions": [
            {
                "start_measure": r.start_measure,
                "end_measure": r.end_measure,
                "key": r.label,
                "confidence": r.confidence,
            }
            for r in ir.key_regions
        ],
        "feel": ir.metadata.feel.model_dump(),
        "has_vocals": ir.vocal_analysis.present,
        "sections": [s.model_dump() for s in ir.sections],
        "progressions": [p.model_dump() for p in ir.progressions],
        "motifs": [m.model_dump() for m in ir.motifs],
        "harmony": [
            {
                "measure": c.measure,
                "beat": c.beat,
                "duration_beats": c.duration_beats,
                "symbol": c.symbol,
                "bass": c.bass,
                "inversion": c.inversion,
                "roman_numeral": c.roman_numeral,
                "function": c.function,
                "secondary_target": c.secondary_target,
                "key_context": c.key_context,
                "recommended_scale": c.recommended_scale,
                "confidence": c.confidence,
            }
            for c in ir.harmonic_events()
        ],
        "vocal_analysis": ir.vocal_analysis.model_dump() if ir.vocal_analysis.present else None,
        "arrangement": (
            {
                "source": ir.arrangement.source,
                "detected_roles": ir.arrangement.detected_roles,
                "energy_arc": ir.arrangement.energy_arc,
                "sections": [
                    {
                        "section_label": s.section_label,
                        "measure_range": list(s.measure_range),
                        "active_layers": s.active_layers,
                        "entered_layers": s.entered_layers,
                        "exited_layers": s.exited_layers,
                        "density_score": s.density_score,
                        "texture": s.texture,
                        "layer_roles": {
                            ly.role: ly.pattern_role for ly in s.layers if ly.active and ly.pattern_role
                        },
                    }
                    for s in ir.arrangement.sections
                ],
            }
            if ir.arrangement.source != "none"
            else None
        ),
        "theory_findings": [f.model_dump() for f in ir.theory_findings],
        "essay_focus_points": list(profile.essay_focus_points),
    }
    return json.dumps(payload, indent=2)


def _contains_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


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
        language: str = "en",
    ) -> str:
        """Synthesize a grounded Markdown music theory & vocal analysis essay."""

    async def answer_draft_qa(
        self,
        ir: MusicalIR,
        *,
        anchor_measure: int,
        question: str,
        alternative_chord: str | None = None,
        language: str = "en",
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
        language: str = "en",
    ) -> str:
        from music_vibe.essay.rubrics import render_grounded_template_essay

        return render_grounded_template_essay(
            ir,
            profile,
            depth=depth,
            custom_focus=custom_focus,
            generator_name=self.provider_name,
            language=language,
        )

    async def answer_draft_qa(
        self,
        ir: MusicalIR,
        *,
        anchor_measure: int,
        question: str,
        alternative_chord: str | None = None,
        language: str = "en",
    ) -> QAComparisonSegment:
        from music_vibe.synth.voicings import describe_harmonic_contrast, parse_chord_symbol

        is_zh = language.strip().lower().startswith("zh") or _contains_cjk(question)
        effective_lang = "zh" if is_zh else "en"

        chord = next((c for c in ir.harmony if c.measure == anchor_measure), ir.harmony[0] if ir.harmony else None)
        orig_symbol = chord.symbol if chord else "C"
        _, parsed_orig_pcs, _ = parse_chord_symbol(orig_symbol)
        orig_pcs = chord.pitch_classes if chord and chord.pitch_classes else parsed_orig_pcs
        trigger_sec = chord.start_sec if chord else 0.0

        # Pick a sensible musical alternative when user didn't specify one
        if alternative_chord and alternative_chord.strip():
            alt_symbol = alternative_chord.strip()
        elif "7" in orig_symbol and "maj7" not in orig_symbol.lower():
            alt_symbol = f"{ir.metadata.global_key.tonic}maj7"
        elif orig_symbol.endswith("m") or "m7" in orig_symbol:
            alt_symbol = orig_symbol.replace("m7", "7").replace("m", "")
        else:
            alt_symbol = f"{ir.metadata.global_key.tonic}m7"

        _, alt_pcs, _ = parse_chord_symbol(alt_symbol)
        contrast = describe_harmonic_contrast(
            orig_symbol, orig_pcs, alt_symbol, alt_pcs, language=effective_lang
        )
        roman_note = f" ({chord.roman_numeral})" if chord and chord.roman_numeral else ""

        if is_zh:
            explanation = (
                f"在第 {anchor_measure} 小节，{ir.metadata.global_key.label} 调性下的原版和弦 {orig_symbol}{roman_note} "
                f"与替换方案 {alt_symbol} 会带来明显不同的色彩走向。{contrast} 请连续对比试听原版 (A) 与对比方案 (B)。"
            )
            orig_label = f"原版 (A): {orig_symbol}"
            alt_label = f"对比方案 (B): {alt_symbol}"
        else:
            explanation = (
                f"At measure {anchor_measure}, {orig_symbol}{roman_note} shapes the phrase in {ir.metadata.global_key.label} "
                f"differently than {alt_symbol}. {contrast} Listen to Original (A) then Alternative (B) back-to-back."
            )
            orig_label = f"Original (A): {orig_symbol}"
            alt_label = f"Alternative (B): {alt_symbol}"

        return QAComparisonSegment(
            id=f"qa_{uuid.uuid4().hex[:8]}",
            anchor_measure=anchor_measure,
            trigger_sec=trigger_sec,
            question=question,
            explanation=explanation,
            original=QAComparisonOption(
                label=orig_label,
                chord_symbol=orig_symbol,
                pitch_classes=orig_pcs,
            ),
            alternative=QAComparisonOption(
                label=alt_label,
                chord_symbol=alt_symbol,
                pitch_classes=alt_pcs,
            ),
            duration_sec=12.0,
        )
