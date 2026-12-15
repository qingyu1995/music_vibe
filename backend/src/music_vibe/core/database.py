"""Lightweight SQLite (WAL) store for projects and embedded background jobs."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


class ProjectRecord(BaseModel):
    id: str
    title: str
    audio_filename: str | None = None
    score_filename: str | None = None
    genre_profile: str = "modern_pop"
    ai_mode: str = "antigravity"
    language: str = "en"
    status: str = "created"
    current_stage: str | None = None
    progress: float = 0.0
    error_message: str | None = None
    completed_stages: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class JobRecord(BaseModel):
    id: str
    project_id: str
    job_type: str
    status: str = "queued"
    stage: str | None = None
    progress: float = 0.0
    message: str | None = None
    created_at: str
    updated_at: str


class Database:
    """Zero-daemon SQLite WAL persistence layer for laptop deployment."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    audio_filename TEXT,
                    score_filename TEXT,
                    genre_profile TEXT NOT NULL DEFAULT 'modern_pop',
                    ai_mode TEXT NOT NULL DEFAULT 'antigravity',
                    language TEXT NOT NULL DEFAULT 'en',
                    status TEXT NOT NULL DEFAULT 'created',
                    current_stage TEXT,
                    progress REAL NOT NULL DEFAULT 0.0,
                    error_message TEXT,
                    completed_stages_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    stage TEXT,
                    progress REAL NOT NULL DEFAULT 0.0,
                    message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                """
            )
            # Migrate existing SQLite databases created before language / symbolic score support
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
            if "language" not in columns:
                conn.execute("ALTER TABLE projects ADD COLUMN language TEXT NOT NULL DEFAULT 'en'")
            if "score_filename" not in columns:
                conn.execute("ALTER TABLE projects ADD COLUMN score_filename TEXT")

    @staticmethod
    def _row_to_project(row: sqlite3.Row) -> ProjectRecord:
        keys = row.keys()
        return ProjectRecord(
            id=row["id"],
            title=row["title"],
            audio_filename=row["audio_filename"],
            score_filename=row["score_filename"] if "score_filename" in keys else None,
            genre_profile=row["genre_profile"],
            ai_mode=row["ai_mode"],
            language=row["language"] if "language" in keys and row["language"] else "en",
            status=row["status"],
            current_stage=row["current_stage"],
            progress=row["progress"],
            error_message=row["error_message"],
            completed_stages=json.loads(row["completed_stages_json"] or "[]"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> JobRecord:
        return JobRecord(
            id=row["id"],
            project_id=row["project_id"],
            job_type=row["job_type"],
            status=row["status"],
            stage=row["stage"],
            progress=row["progress"],
            message=row["message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def create_project(
        self,
        *,
        project_id: str,
        title: str,
        audio_filename: str | None = None,
        score_filename: str | None = None,
        genre_profile: str,
        ai_mode: str,
        language: str = "en",
        status: str = "created",
        completed_stages: list[str] | None = None,
    ) -> ProjectRecord:
        now = _utc_now()
        stages_json = json.dumps(completed_stages or [])
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    id, title, audio_filename, score_filename, genre_profile, ai_mode, language,
                    status, progress, completed_stages_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    title,
                    audio_filename,
                    score_filename,
                    genre_profile,
                    ai_mode,
                    language,
                    status,
                    1.0 if status == "draft_ready" else 0.0,
                    stages_json,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            return self._row_to_project(row)

    def get_project(self, project_id: str) -> ProjectRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            return self._row_to_project(row) if row else None

    def list_projects(self) -> list[ProjectRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
            return [self._row_to_project(r) for r in rows]

    def update_project(
        self,
        project_id: str,
        *,
        status: str | None = None,
        current_stage: str | None = None,
        progress: float | None = None,
        error_message: str | None = None,
        completed_stages: list[str] | None = None,
        genre_profile: str | None = None,
        language: str | None = None,
        score_filename: str | None = None,
        audio_filename: str | None = None,
    ) -> ProjectRecord | None:
        existing = self.get_project(project_id)
        if existing is None:
            return None

        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE projects
                SET status = ?,
                    current_stage = ?,
                    progress = ?,
                    error_message = ?,
                    completed_stages_json = ?,
                    genre_profile = ?,
                    language = ?,
                    score_filename = ?,
                    audio_filename = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    status if status is not None else existing.status,
                    current_stage if current_stage is not None else existing.current_stage,
                    progress if progress is not None else existing.progress,
                    error_message if error_message is not None else existing.error_message,
                    json.dumps(completed_stages if completed_stages is not None else existing.completed_stages),
                    genre_profile if genre_profile is not None else existing.genre_profile,
                    language if language is not None else existing.language,
                    score_filename if score_filename is not None else existing.score_filename,
                    audio_filename if audio_filename is not None else existing.audio_filename,
                    now,
                    project_id,
                ),
            )
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            return self._row_to_project(row)

    def create_job(self, *, job_id: str, project_id: str, job_type: str) -> JobRecord:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (id, project_id, job_type, status, progress, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', 0.0, ?, ?)
                """,
                (job_id, project_id, job_type, now, now),
            )
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_job(row)

    def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        stage: str | None = None,
        progress: float | None = None,
        message: str | None = None,
    ) -> JobRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            now = _utc_now()
            conn.execute(
                """
                UPDATE jobs
                SET status = ?, stage = ?, progress = ?, message = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    status if status is not None else row["status"],
                    stage if stage is not None else row["stage"],
                    progress if progress is not None else row["progress"],
                    message if message is not None else row["message"],
                    now,
                    job_id,
                ),
            )
            updated = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_job(updated)
