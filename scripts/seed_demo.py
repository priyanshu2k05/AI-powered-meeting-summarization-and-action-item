"""Seed SQLite history with a pre-saved real sample meeting (offline demo backup).

Usage:
    python scripts/seed_demo.py
    python scripts/seed_demo.py --db-path path/to/custom.db
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure project root is importable when invoked as `python scripts/seed_demo.py`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import get_settings
from src.schemas import MeetingAnalysis, Transcript
from src.storage import get_meeting, save_meeting

DEFAULT_FIXTURE_PATH = PROJECT_ROOT / "samples" / "demo_seed_meeting.json"


def seed_demo_meeting(
    *,
    fixture_path: Path = DEFAULT_FIXTURE_PATH,
    db_path: Path | None = None,
) -> int:
    """Load `fixture_path`, validate via Pydantic, save to SQLite, and return meeting ID."""
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    transcript = Transcript.model_validate(payload["transcript"])
    analysis = MeetingAnalysis.model_validate(payload["analysis"])
    llm_model = str(payload.get("llm_model") or "gemini-2.5-flash")
    transcribe_model = str(payload.get("transcribe_model") or "gemini-2.5-flash")

    meeting_id = save_meeting(
        transcript=transcript,
        analysis=analysis,
        llm_model=llm_model,
        transcribe_model=transcribe_model,
        title=analysis.title or transcript.source_name,
        db_path=db_path,
    )
    return meeting_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed SQLite with a pre-saved demo meeting.")
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Optional SQLite DB path (defaults to settings.db_path: data/meetings.db).",
    )
    parser.add_argument(
        "--fixture",
        type=Path,
        default=DEFAULT_FIXTURE_PATH,
        help="Path to demo seed JSON fixture.",
    )
    args = parser.parse_args(argv)

    target_db = args.db_path if args.db_path is not None else get_settings().db_path
    meeting_id = seed_demo_meeting(fixture_path=args.fixture, db_path=target_db)
    record = get_meeting(meeting_id, db_path=target_db)

    print(f"Seeded demo meeting id={record.id}")
    print(f"Title: {record.title}")
    print(f"Decisions: {len(record.analysis.decisions)}")
    print(f"Action items: {len(record.analysis.action_items)}")
    print(f"Database: {target_db.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
