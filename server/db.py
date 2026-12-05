"""Database startup, SQLite WAL configuration, and demo seeding helpers (Phase D2)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from src.config import PROJECT_ROOT
from src.logger import get_logger
from src.schemas import MeetingAnalysis, Transcript
from src.storage import init_db, list_meetings, save_meeting

logger = get_logger(__name__)

DEFAULT_DEMO_FIXTURE = PROJECT_ROOT / "samples" / "demo_seed_meeting.json"


def prepare_database(
    db_path: Path,
    *,
    seed_demo: bool = False,
    fixture_path: Path = DEFAULT_DEMO_FIXTURE,
) -> None:
    """Initialize SQLite folder/table, apply WAL + busy_timeout, and optionally seed demo row."""
    init_db(db_path=db_path)

    with sqlite3.connect(str(db_path), timeout=5.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")

    if not seed_demo:
        return

    if len(list_meetings(db_path=db_path)) > 0:
        return

    if not fixture_path.is_file():
        logger.warning("SEED_DEMO enabled, but demo fixture file was not found.")
        return

    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    transcript = Transcript.model_validate(payload["transcript"])
    analysis = MeetingAnalysis.model_validate(payload["analysis"])
    llm_model = str(payload.get("llm_model") or "gemini-2.5-flash")
    transcribe_model = str(payload.get("transcribe_model") or "gemini-2.5-flash")
    save_meeting(
        transcript=transcript,
        analysis=analysis,
        llm_model=llm_model,
        transcribe_model=transcribe_model,
        title=analysis.title or transcript.source_name,
        db_path=db_path,
    )
    logger.info("Seeded empty SQLite database with the sample demo meeting.")
