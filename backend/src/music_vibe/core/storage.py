"""Local filesystem workspace manager for cached project artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from music_vibe.storyboard.schema import StoryboardDraft
from music_vibe.theory.ir import MusicalIR, OverridesPatch


class ProjectWorkspace:
    """Typed helper for reading and writing stage artifacts under data/projects/<id>/."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.audio_dir = root / "audio"
        self.score_dir = root / "score"
        self.mir_dir = root / "mir"
        self.raw_ir_path = self.mir_dir / "raw_analysis.json"
        self.analysis_path = root / "analysis.json"
        self.overrides_path = root / "overrides.json"
        self.essay_path = root / "essay.md"
        self.storyboard_path = root / "storyboard.json"

    def ensure_dirs(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        self.score_dir.mkdir(parents=True, exist_ok=True)
        self.mir_dir.mkdir(parents=True, exist_ok=True)

    def save_audio(self, filename: str, content: bytes) -> Path:
        self.ensure_dirs()
        safe_name = Path(filename).name
        dest = self.audio_dir / safe_name
        dest.write_bytes(content)
        return dest

    def get_audio_path(self, filename: str | None) -> Path | None:
        if not filename:
            return None
        path = self.audio_dir / Path(filename).name
        return path if path.exists() else None

    def save_score(self, filename: str, content: bytes) -> Path:
        self.ensure_dirs()
        safe_name = Path(filename).name
        dest = self.score_dir / safe_name
        dest.write_bytes(content)
        return dest

    def get_score_path(self, filename: str | None) -> Path | None:
        if not filename:
            return None
        path = self.score_dir / Path(filename).name
        return path if path.exists() else None

    def save_raw_ir(self, ir: MusicalIR) -> None:
        self.ensure_dirs()
        self.raw_ir_path.write_text(ir.model_dump_json(indent=2), encoding="utf-8")

    def load_raw_ir(self) -> MusicalIR | None:
        if not self.raw_ir_path.exists():
            return None
        return MusicalIR.model_validate_json(self.raw_ir_path.read_text(encoding="utf-8"))

    def save_analysis(self, ir: MusicalIR) -> None:
        self.ensure_dirs()
        self.analysis_path.write_text(ir.model_dump_json(indent=2), encoding="utf-8")

    def load_analysis(self) -> MusicalIR | None:
        if not self.analysis_path.exists():
            return None
        return MusicalIR.model_validate_json(self.analysis_path.read_text(encoding="utf-8"))

    def save_overrides(self, overrides: OverridesPatch) -> None:
        self.ensure_dirs()
        self.overrides_path.write_text(overrides.model_dump_json(indent=2), encoding="utf-8")

    def load_overrides(self) -> OverridesPatch | None:
        if not self.overrides_path.exists():
            return None
        return OverridesPatch.model_validate_json(self.overrides_path.read_text(encoding="utf-8"))

    def save_essay(
        self,
        markdown: str,
        *,
        depth: str | None = None,
        provider: str | None = None,
        language: str | None = None,
        style: str | None = None,
    ) -> None:
        self.ensure_dirs()
        self.essay_path.write_text(markdown, encoding="utf-8")
        if depth or provider or language or style:
            meta = self.load_essay_meta()
            if depth:
                meta["depth"] = depth
            if provider:
                meta["provider"] = provider
            if language:
                meta["language"] = language
            if style:
                meta["style"] = style
            (self.root / "essay_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def load_essay(self) -> str | None:
        if not self.essay_path.exists():
            return None
        return self.essay_path.read_text(encoding="utf-8")

    def load_essay_meta(self) -> dict[str, str]:
        meta_path = self.root / "essay_meta.json"
        if not meta_path.exists():
            return {"depth": "intermediate", "provider": "antigravity", "language": "en"}
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta.setdefault("language", "en")
        return meta

    def save_storyboard(self, draft: StoryboardDraft) -> None:
        self.ensure_dirs()
        self.storyboard_path.write_text(draft.model_dump_json(indent=2), encoding="utf-8")

    def load_storyboard(self) -> StoryboardDraft | None:
        if not self.storyboard_path.exists():
            return None
        return StoryboardDraft.model_validate_json(self.storyboard_path.read_text(encoding="utf-8"))

    @property
    def notation_dir(self) -> Path:
        return self.root / "notation"

    @property
    def qa_audio_dir(self) -> Path:
        return self.root / "qa_audio"

    @property
    def excerpts_dir(self) -> Path:
        return self.root / "excerpts"

    @property
    def video_dir(self) -> Path:
        return self.root / "video"

    def qa_audio_path(self, qa_id: str, variant: str) -> Path | None:
        safe_id = Path(qa_id).name
        v = variant.lower()
        if v not in {"a", "b"}:
            return None
        path = self.qa_audio_dir / f"{safe_id}_{v}.wav"
        return path if path.exists() else None

    def video_output_path(self) -> Path:
        return self.video_dir / "music_vibe_output.mp4"

    def save_render_status(self, status: object) -> None:
        self.video_dir.mkdir(parents=True, exist_ok=True)
        if hasattr(status, "model_dump_json"):
            content = status.model_dump_json(indent=2)
        else:
            content = json.dumps(status, indent=2)
        dest = self.video_dir / "render_status.json"
        tmp = self.video_dir / f".render_status.{id(status)}.tmp"
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(dest)

    def load_render_status(self) -> dict | None:
        p = self.video_dir / "render_status.json"
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def clear_notation_cache(self) -> None:
        if self.notation_dir.exists():
            for f in self.notation_dir.glob("*.json"):
                f.unlink(missing_ok=True)

    def detected_cached_stages(self) -> list[str]:
        stages: list[str] = []
        if self.raw_ir_path.exists():
            stages.append("mir")
        if self.analysis_path.exists():
            stages.append("theory")
        if self.essay_path.exists():
            stages.append("essay")
        if self.storyboard_path.exists():
            stages.append("storyboard")
        return stages

    def save_manifest_meta(self, meta: dict) -> None:
        self.ensure_dirs()
        (self.root / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
