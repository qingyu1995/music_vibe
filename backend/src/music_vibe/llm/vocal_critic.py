"""Tier 2 pluggable multimodal vocal critique backends (Gemini Audio & optional remote VocalCritic vLLM)."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
from typing import Protocol, runtime_checkable

import httpx

from music_vibe.config import Settings
from music_vibe.theory.ir import VocalAnalysis, VocalEvent


@runtime_checkable
class VocalCriticBackend(Protocol):
    """Enriches Tier 1 local acoustic vocal metrics with expressive singing-technique critique."""

    name: str

    async def enrich(
        self,
        vocals_path: Path,
        vocal_analysis: VocalAnalysis,
        *,
        genre_name: str,
    ) -> VocalAnalysis:
        """Return enriched VocalAnalysis."""


class LocalAcousticsVocalCritic:
    """Zero-API-key laptop default returning Tier 1 deterministic acoustic analysis."""

    name = "local_acoustics"

    async def enrich(
        self,
        vocals_path: Path,
        vocal_analysis: VocalAnalysis,
        *,
        genre_name: str,
    ) -> VocalAnalysis:
        return vocal_analysis


class GeminiMultimodalVocalCritic:
    """Laptop-friendly Cloud Multimodal Audio vocal critic via Google Gemini (zero local VRAM)."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-pro") -> None:
        self.api_key = api_key
        self.model = model
        self.name = f"gemini_audio:{model}"

    async def enrich(
        self,
        vocals_path: Path,
        vocal_analysis: VocalAnalysis,
        *,
        genre_name: str,
    ) -> VocalAnalysis:
        if not vocal_analysis.present or not vocals_path.exists():
            return vocal_analysis
        try:
            from google import genai  # type: ignore[import-not-found]
            from google.genai import types  # type: ignore[import-not-found]
        except ImportError:
            return vocal_analysis

        client = genai.Client(api_key=self.api_key)
        audio_bytes = vocals_path.read_bytes()
        metrics_json = vocal_analysis.model_dump_json(indent=2)
        prompt = (
            f"You are a vocal coach analyzing a {genre_name} isolated vocal track. "
            "Given the audio and verified acoustic measurements below, return ONLY valid JSON with a "
            "single key `critique_note` (2-3 crisp sentences describing register transitions, breath control, "
            "vibrato/ornaments, and emotional delivery grounded in the metrics).\n\n"
            f"METRICS:\n{metrics_json}"
        )

        def _call() -> str:
            resp = client.models.generate_content(
                model=self.model,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
                    prompt,
                ],
            )
            return resp.text or "{}"

        try:
            raw = await asyncio.to_thread(_call)
            data = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
            note = str(data.get("critique_note", "")).strip()
        except (json.JSONDecodeError, ValueError, TypeError, RuntimeError):
            return vocal_analysis

        if note:
            if vocal_analysis.overall_summary:
                vocal_analysis.overall_summary.critic_backend = self.name
            vocal_analysis.events.append(
                VocalEvent(
                    id="voc_gemini_critique",
                    measure_range=(1, 1),
                    time_range=(0.0, 0.0),
                    technique="multimodal_vocal_appraisal",
                    metrics={"backend": self.name},
                    critique=note,
                )
            )
        return vocal_analysis


class VocalCriticVLLMRunner:
    """Optional adapter for `opendilab/VocalCritic` (Qwen2.5-Omni served on a remote vLLM GPU endpoint).

    Because VocalCritic requires high GPU VRAM unsuitable for most laptops, this adapter calls
    a remote OpenAI-compatible vLLM chat/completions endpoint configured via MUSIC_VIBE_VOCAL_CRITIC_URL.
    """

    def __init__(self, endpoint_url: str, model: str = "xiaoyi1734/Multimodal-Reaction-Model") -> None:
        self.endpoint_url = endpoint_url.rstrip("/")
        self.model = model
        self.name = "vocal_critic_vllm"

    async def enrich(
        self,
        vocals_path: Path,
        vocal_analysis: VocalAnalysis,
        *,
        genre_name: str,
    ) -> VocalAnalysis:
        if not vocal_analysis.present or not vocals_path.exists():
            return vocal_analysis

        b64_audio = base64.b64encode(vocals_path.read_bytes()).decode("ascii")
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a professional music critic with expertise in vocal performance, "
                        "technique, expression, and control."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {"data": b64_audio, "format": "wav"},
                        },
                        {
                            "type": "text",
                            "text": (
                                f"Provide a concise technical appraisal of this {genre_name} vocal performance "
                                "covering pitch control, vibrato, register transitions, phrasing, and emotion."
                            ),
                        },
                    ],
                },
            ],
            "max_tokens": 512,
            "temperature": 0.4,
        }

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(f"{self.endpoint_url}/v1/chat/completions", json=payload)
                resp.raise_for_status()
                body = resp.json()
                critique = body["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            return vocal_analysis

        if critique:
            if vocal_analysis.overall_summary:
                vocal_analysis.overall_summary.critic_backend = self.name
            vocal_analysis.events.append(
                VocalEvent(
                    id="voc_vocalcritic_appraisal",
                    measure_range=(1, 1),
                    time_range=(0.0, 0.0),
                    technique="vocal_critic_appraisal",
                    metrics={"backend": self.name, "endpoint": self.endpoint_url},
                    critique=critique,
                )
            )
        return vocal_analysis


def create_vocal_critic(settings: Settings) -> VocalCriticBackend:
    mode = settings.vocal_critic_backend
    if mode == "vocal_critic_vllm" and settings.vocal_critic_url:
        return VocalCriticVLLMRunner(settings.vocal_critic_url)
    if mode == "gemini_audio" and settings.gemini_api_key:
        return GeminiMultimodalVocalCritic(settings.gemini_api_key, model=settings.gemini_model)
    if mode == "auto":
        if settings.vocal_critic_url:
            return VocalCriticVLLMRunner(settings.vocal_critic_url)
        if settings.gemini_api_key and settings.ai_mode == "gemini":
            return GeminiMultimodalVocalCritic(settings.gemini_api_key, model=settings.gemini_model)
    return LocalAcousticsVocalCritic()
