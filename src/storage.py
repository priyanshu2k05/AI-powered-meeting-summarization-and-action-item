"""SQLite meeting history persistence layer (Phase 4).

Uses Python's standard-library `sqlite3` with parameterized queries,
context-managed connections, and Pydantic re-validation on read.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from pydantic import BaseModel, ValidationError

from src.config import get_settings
from src.logger import get_logger
from src.schemas import MeetingAnalysis, Transcript

logger = get_logger(__name__)


class StorageError(Exception):
    """User-facing error raised for database read/write or corrupted-row issues."""


class MeetingSummaryRow(BaseModel):
    """Lightweight metadata row returned by `list_meetings()`."""

    id: int
    title: str
    created_at: str
    source_type: str
    source_name: str
    updated_at: str


class MeetingRecord(BaseModel):
    """Full stored meeting record with validated `Transcript` and `MeetingAnalysis`."""

    id: int
    title: str
    created_at: str
    source_type: str
    source_name: str
    transcript: Transcript
    analysis: MeetingAnalysis
    llm_model: str
    transcribe_model: str
    updated_at: str


def _resolve_db_path(db_path: Path | None) -> Path:
    return db_path if db_path is not None else get_settings().db_path


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _connect(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    resolved = _resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved))
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    """Create the `meetings` table if it does not already exist."""
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meetings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_name TEXT NOT NULL,
                transcript_json TEXT NOT NULL,
                analysis_json TEXT NOT NULL,
                llm_model TEXT NOT NULL,
                transcribe_model TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )


def save_meeting(
    *,
    transcript: Transcript,
    analysis: MeetingAnalysis,
    llm_model: str,
    transcribe_model: str,
    title: str | None = None,
    db_path: Path | None = None,
) -> int:
    """Persist a processed meeting and return its autoincrement row ID."""
    init_db(db_path)
    now = _utc_now_iso()
    resolved_title = (title or analysis.title or transcript.source_name or "Untitled Meeting").strip()
    transcript_json = transcript.model_dump_json()
    analysis_json = analysis.model_dump_json()

    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO meetings (
                title,
                created_at,
                source_type,
                source_name,
                transcript_json,
                analysis_json,
                llm_model,
                transcribe_model,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                resolved_title,
                now,
                transcript.source_type,
                transcript.source_name,
                transcript_json,
                analysis_json,
                llm_model,
                transcribe_model,
                now,
            ),
        )
        row_id = int(cursor.lastrowid)

    logger.info("Saved meeting id=%d source_type=%s", row_id, transcript.source_type)
    return row_id


def list_meetings(db_path: Path | None = None) -> list[MeetingSummaryRow]:
    """List saved meetings newest-first using lightweight metadata columns only."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, title, created_at, source_type, source_name, updated_at
            FROM meetings
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()

    return [
        MeetingSummaryRow(
            id=int(row["id"]),
            title=str(row["title"]),
            created_at=str(row["created_at"]),
            source_type=str(row["source_type"]),
            source_name=str(row["source_name"]),
            updated_at=str(row["updated_at"]),
        )
        for row in rows
    ]


def get_meeting(meeting_id: int, db_path: Path | None = None) -> MeetingRecord:
    """Load a single meeting by ID and re-validate its stored JSON with Pydantic."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                id,
                title,
                created_at,
                source_type,
                source_name,
                transcript_json,
                analysis_json,
                llm_model,
                transcribe_model,
                updated_at
            FROM meetings
            WHERE id = ?
            """,
            (meeting_id,),
        ).fetchone()

    if row is None:
        raise StorageError(f"Meeting #{meeting_id} was not found.")

    try:
        transcript = Transcript.model_validate_json(row["transcript_json"])
        analysis = MeetingAnalysis.model_validate_json(row["analysis_json"])
    except (ValidationError, ValueError, TypeError) as exc:
        logger.warning("Corrupted JSON encountered when loading meeting id=%d", meeting_id)
        raise StorageError(
            f"Meeting #{meeting_id} could not be loaded because its stored data is corrupted."
        ) from exc

    return MeetingRecord(
        id=int(row["id"]),
        title=str(row["title"]),
        created_at=str(row["created_at"]),
        source_type=str(row["source_type"]),
        source_name=str(row["source_name"]),
        transcript=transcript,
        analysis=analysis,
        llm_model=str(row["llm_model"]),
        transcribe_model=str(row["transcribe_model"]),
        updated_at=str(row["updated_at"]),
    )


def update_analysis(
    meeting_id: int,
    analysis_json: str | MeetingAnalysis,
    db_path: Path | None = None,
) -> None:
    """Validate and update `analysis_json` (and `updated_at`) for an existing meeting."""
    init_db(db_path)
    try:
        validated = (
            analysis_json
            if isinstance(analysis_json, MeetingAnalysis)
            else MeetingAnalysis.model_validate_json(analysis_json)
        )
    except (ValidationError, ValueError, TypeError) as exc:
        raise StorageError("Updated analysis failed schema validation.") from exc

    now = _utc_now_iso()
    serialized = validated.model_dump_json()

    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE meetings
            SET analysis_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (serialized, now, meeting_id),
        )
        if cursor.rowcount == 0:
            raise StorageError(f"Meeting #{meeting_id} was not found.")

    logger.info("Updated analysis for meeting id=%d", meeting_id)


def delete_meeting(meeting_id: int, db_path: Path | None = None) -> bool:
    """Delete a meeting by ID. Returns True if a row was deleted."""
    init_db(db_path)
    with _connect(db_path) as conn:
        cursor = conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
        deleted = cursor.rowcount > 0

    if deleted:
        logger.info("Deleted meeting id=%d", meeting_id)
    return deleted
