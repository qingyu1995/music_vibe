"""Anthropic Claude LLMProvider adapter for grounded theory essays and Q&A comparisons."""

from __future__ import annotations

import asyncio
import json
import uuid

from music_vibe.llm.base import GroundedTemplateProvider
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
        language: str = "en",
        style: str = "listening",
    ) -> str:
        from music_vibe.essay.rubrics import build_essay_prompt

        prompt = build_essay_prompt(
            ir, profile, depth=depth, custom_focus=custom_focus, language=language, style=style
        )
        client = self._get_client()

        def _call() -> str:
            msg = client.messages.create(
                model=self.model,
                max_tokens=2400,
                messages=[{"role": "user", "content": prompt}],
            )
            parts = [b.text for b in msg.content if getattr(b, "type", "") == "text"]
            return "\n".join(parts)

        text = await asyncio.to_thread(_call)
        return text.strip() or await GroundedTemplateProvider(self.provider_name).generate_essay(
            ir, profile, depth=depth, custom_focus=custom_focus, language=language, style=style
        )

    async def answer_draft_qa(
        self,
        ir: MusicalIR,
        *,
        anchor_measure: int,
        question: str,
        alternative_chord: str | None = None,
        language: str = "en",
        what_if_type: str | None = None,
        voicing_style: str | None = None,
        bass_pattern: str | None = None,
        rhythm_style: str | None = None,
        arrangement_mode: str | None = None,
        pedal_bass: str | None = None,
    ) -> QAComparisonSegment:
        is_zh = language.strip().lower().startswith("zh") or any("\u4e00" <= ch <= "\u9fff" for ch in question)
        chord = next((c for c in ir.harmony if c.measure == anchor_measure), ir.harmony[0] if ir.harmony else None)
        orig_symbol = chord.symbol if chord else "I"
        alt_symbol = alternative_chord or "V7"
        client = self._get_client()
        lang_hint = "Write `explanation` in natural Simplified Chinese. " if is_zh else ""
        prompt = (
            "Return ONLY valid JSON with keys `explanation`, `alternative_chord`, and `alternative_pitch_classes`. "
            f"{lang_hint}"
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
                ir,
                anchor_measure=anchor_measure,
                question=question,
                alternative_chord=alternative_chord,
                language="zh" if is_zh else language,
            )

        resolved_alt = str(data.get("alternative_chord", alt_symbol))
        return QAComparisonSegment(
            id=f"qa_{uuid.uuid4().hex[:8]}",
            anchor_measure=anchor_measure,
            trigger_sec=chord.start_sec if chord else 0.0,
            question=question,
            explanation=str(data.get("explanation", "")),
            original=QAComparisonOption(
                label=f"{'原版 (A)' if is_zh else 'Original (A)'}: {orig_symbol}",
                chord_symbol=orig_symbol,
                pitch_classes=chord.pitch_classes if chord else [],
            ),
            alternative=QAComparisonOption(
                label=f"{'对比方案 (B)' if is_zh else 'Alternative (B)'}: {resolved_alt}",
                chord_symbol=resolved_alt,
                pitch_classes=list(data.get("alternative_pitch_classes", [])),
            ),
        )
