"""Anthropic Claude LLMProvider adapter for grounded theory essays and Q&A comparisons."""

from __future__ import annotations

import asyncio
import json
import uuid

from music_vibe.llm.base import GroundedTemplateProvider, build_fact_pack
from music_vibe.profiles.base import GenreProfile
from music_vibe.storyboard.schema import QAComparisonOption, QAComparisonSegment
from music_vibe.theory.ir import MusicalIR


class ClaudeProvider:
    """Grounded Claude adapter using the official anthropic SDK."""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514") -> None:
        self.api_key = api_key
        self.model = model
        self.provider_name = f"claude:{model}"

    def _get_client(self):
        try:
            import anthropic  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "anthropic is not installed. Run `uv sync --extra llm` to enable Claude API mode."
            ) from exc
        return anthropic.Anthropic(api_key=self.api_key)

    async def generate_essay(
        self,
        ir: MusicalIR,
        profile: GenreProfile,
        *,
        depth: str = "intermediate",
        custom_focus: str | None = None,
    ) -> str:
        fact_pack = build_fact_pack(ir, profile)
        prompt = (
            "Write a clear, insightful Markdown music theory analysis essay "
            f"(depth={depth}) strictly grounded in the verified JSON below. "
            "Never hallucinate chords, keys, or bar numbers not present in the JSON. "
            "Include a Vocal Performance Analysis section whenever has_vocals is true.\n"
            f"Custom focus: {custom_focus or 'None'}\n\n"
            f"VERIFIED ANALYSIS JSON:\n{fact_pack}"
        )
        client = self._get_client()

        def _call() -> str:
            msg = client.messages.create(
                model=self.model,
                max_tokens=2048,
                messages=[{"role": "user", "content": prompt}],
            )
            parts = [b.text for b in msg.content if getattr(b, "type", "") == "text"]
            return "\n".join(parts)

        text = await asyncio.to_thread(_call)
        return text.strip() or await GroundedTemplateProvider(self.provider_name).generate_essay(
            ir, profile, depth=depth, custom_focus=custom_focus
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
        alt_symbol = alternative_chord or "V7"
        client = self._get_client()
        prompt = (
            "Return ONLY valid JSON with keys `explanation`, `alternative_chord`, and `alternative_pitch_classes`. "
            f"Context: Key={ir.metadata.global_key.label}, Measure={anchor_measure}, Original Chord={orig_symbol}. "
            f"User question: {question}"
        )

        def _call() -> str:
            msg = client.messages.create(
                model=self.model,
                max_tokens=512,
                messages=[{"role": "user", "content": prompt}],
            )
            parts = [b.text for b in msg.content if getattr(b, "type", "") == "text"]
            return "\n".join(parts)

        raw = await asyncio.to_thread(_call)
        try:
            data = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
        except (json.JSONDecodeError, ValueError, TypeError):
            return await GroundedTemplateProvider(self.provider_name).answer_draft_qa(
                ir, anchor_measure=anchor_measure, question=question, alternative_chord=alternative_chord
            )

        return QAComparisonSegment(
            id=f"qa_{uuid.uuid4().hex[:8]}",
            anchor_measure=anchor_measure,
            trigger_sec=chord.start_sec if chord else 0.0,
            question=question,
            explanation=str(data.get("explanation", "")),
            original=QAComparisonOption(
                label=f"Original (A): {orig_symbol}",
                chord_symbol=orig_symbol,
                pitch_classes=chord.pitch_classes if chord else [],
            ),
            alternative=QAComparisonOption(
                label=f"Alternative (B): {data.get('alternative_chord', alt_symbol)}",
                chord_symbol=str(data.get("alternative_chord", alt_symbol)),
                pitch_classes=list(data.get("alternative_pitch_classes", [])),
            ),
        )
