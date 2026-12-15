"""Portable .mvibe.zip stage-cache bundler for exporting and re-importing projects."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from music_vibe import __version__
from music_vibe.core.database import ProjectRecord
from music_vibe.core.storage import ProjectWorkspace

BUNDLE_SCHEMA_VERSION = "1.0"


class BundleManifest(BaseModel):
    bundle_schema_version: str = BUNDLE_SCHEMA_VERSION
    app_version: str = __version__
    exported_at: str
    title: str
    audio_filename: str | None = None
    score_filename: str | None = None
    genre_profile: str = "modern_pop"
    ai_mode: str = "antigravity"
    language: str = "en"
    include_audio: bool = True
    completed_stages: list[str] = Field(default_factory=list)
    file_checksums: dict[str, str] = Field(default_factory=dict)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def export_bundle_bytes(
    project: ProjectRecord,
    workspace: ProjectWorkspace,
    *,
    include_audio: bool = True,
) -> bytes:
    """Package a project's cached stages into a portable .mvibe.zip archive."""
    buf = io.BytesIO()
    checksums: dict[str, str] = {}

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        if workspace.root.exists():
            for path in sorted(workspace.root.rglob("*")):
                if not path.is_file():
                    continue
                rel = path.relative_to(workspace.root).as_posix()
                if rel == "manifest.json":
                    continue
                if not include_audio and rel.startswith("audio/"):
                    continue
                data = path.read_bytes()
                checksums[rel] = _sha256_bytes(data)
                zf.writestr(rel, data)

        manifest = BundleManifest(
            exported_at=datetime.now(UTC).isoformat(),
            title=project.title,
            audio_filename=project.audio_filename if include_audio else None,
            score_filename=project.score_filename,
            genre_profile=project.genre_profile,
            ai_mode=project.ai_mode,
            language=project.language,
            include_audio=include_audio,
            completed_stages=workspace.detected_cached_stages(),
            file_checksums=checksums,
        )
        zf.writestr("manifest.json", manifest.model_dump_json(indent=2))

    return buf.getvalue()


def import_bundle_bytes(
    bundle_bytes: bytes,
    target_workspace: ProjectWorkspace,
) -> BundleManifest:
    """Safely extract and verify a .mvibe.zip bundle into target_workspace."""
    target_workspace.ensure_dirs()
    root_resolved = target_workspace.root.resolve()

    with zipfile.ZipFile(io.BytesIO(bundle_bytes), mode="r") as zf:
        names = zf.namelist()
        if "manifest.json" not in names:
            raise ValueError("Invalid .mvibe.zip bundle: missing manifest.json")

        manifest = BundleManifest.model_validate(json.loads(zf.read("manifest.json").decode("utf-8")))

        for info in zf.infolist():
            if info.is_dir() or info.filename == "manifest.json":
                continue
            rel_path = Path(info.filename)
            if rel_path.is_absolute() or ".." in rel_path.parts:
                raise ValueError(f"Unsafe archive entry rejected: {info.filename}")

            dest = (target_workspace.root / rel_path).resolve()
            if root_resolved not in dest.parents:
                raise ValueError(f"Archive path escapes workspace: {info.filename}")

            data = zf.read(info.filename)
            expected_hash = manifest.file_checksums.get(info.filename)
            if expected_hash and _sha256_bytes(data) != expected_hash:
                raise ValueError(f"Checksum mismatch for archive entry: {info.filename}")

            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

    return manifest


def inspect_bundle_manifest(bundle_bytes: bytes) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(bundle_bytes), mode="r") as zf:
        return json.loads(zf.read("manifest.json").decode("utf-8"))
