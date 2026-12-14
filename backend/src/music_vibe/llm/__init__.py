"""Factory for resolving the active LLMProvider (Antigravity handoff, Gemini, Claude, or mock)."""

from __future__ import annotations

from music_vibe.config import Settings
from music_vibe.llm.base import GroundedTemplateProvider, LLMProvider
from music_vibe.llm.claude import ClaudeProvider
from music_vibe.llm.gemini import GeminiProvider


def create_llm_provider(settings: Settings, *, override_mode: str | None = None) -> LLMProvider:
    mode = (override_mode or settings.ai_mode).lower()
    if mode == "gemini" and settings.gemini_api_key:
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)
    if mode == "claude" and settings.anthropic_api_key:
        return ClaudeProvider(api_key=settings.anthropic_api_key, model=settings.claude_model)
    if mode == "antigravity":
        return GroundedTemplateProvider(provider_name="antigravity_mcp_ready")
    return GroundedTemplateProvider(provider_name=f"{mode}_offline_fallback")


__all__ = [
    "ClaudeProvider",
    "GeminiProvider",
    "GroundedTemplateProvider",
    "LLMProvider",
    "create_llm_provider",
]
