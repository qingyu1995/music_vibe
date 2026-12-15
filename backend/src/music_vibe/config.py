"""Application settings for laptop-first local deployment."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or defaults."""

    model_config = SettingsConfigDict(
        env_prefix="MUSIC_VIBE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 8000
    frontend_url: str = "http://localhost:3000"

    # Storage paths (defaults to repo-local ./data for zero-config laptop runs)
    data_dir: Path = Field(default_factory=lambda: Path.cwd() / "data")

    # AI Mode & Cloud LLM providers (Gemini & Claude)
    ai_mode: Literal["antigravity", "gemini", "claude", "mock"] = "antigravity"
    language: Literal["en", "zh"] = "en"
    gemini_api_key: str | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    gemini_model: str = "gemini-2.5-pro"
    anthropic_api_key: str | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    claude_model: str = "claude-sonnet-4-20250514"

    # Optional remote VocalCritic vLLM endpoint (for high-VRAM remote GPU)
    vocal_critic_url: str | None = None
    vocal_critic_backend: Literal["auto", "local_acoustics", "gemini_audio", "vocal_critic_vllm"] = "auto"

    # Local MIR defaults (laptop memory-safe)
    stem_backend: Literal["auto", "demucs", "lightweight_hpss"] = "auto"
    transcription_backend: Literal["auto", "muscriptor", "basic_pitch", "lightweight_f0"] = "auto"
    muscriptor_model_size: Literal["small", "medium", "large"] = "small"
    max_concurrent_jobs: int = 1  # Sequential execution keeps laptop peak RAM <= 4-6 GB

    @property
    def db_path(self) -> Path:
        return self.data_dir / "music_vibe.db"

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.projects_dir.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
