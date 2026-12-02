"""Unit tests for SQLite meeting storage (Phase 4)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.schemas import (
    ActionItem,
    Decision,
    GroundingStats,
    MeetingAnalysis,
    Transcript,
    TranscriptSegment,
)
from src.storage import (
    StorageError,
    apply_action_item_edits,
    delete_meeting,
    get_meeting,
    init_db,
    list_meetings,
    save_meeting,
    update_analysis,
)


def _sample_transcript() -> Transcript:
    return Transcript(
        segments=[TranscriptSegment(speaker="Alice", text="Launch beta on Friday.")],
        source_type="pasted",
        source_name="pasted_transcript",
    )


def _sample_analysis(title: str = "Sprint Sync") -> MeetingAnalysis:
    return MeetingAnalysis(
        title=title,
        summary="Team agreed to launch beta on Friday.",
        key_points=["Launch beta on Friday"],
        decisions=[
            Decision(
                text="Launch beta on Friday",
                evidence_quote="Launch beta on Friday.",
                grounded=True,
            )
        ],
        action_items=[
            ActionItem(
                task="Prepare release notes",
                owner="Alice",
                deadline_text="Friday",
                priority="medium",
                evidence_quote="Launch beta on Friday.",
                grounded=True,
                owner_verified=True,
            )
        ],
        open_questions=[],
        next_meeting="Monday at 10",
        grounding_stats=GroundingStats(
            decisions_grounded=1,
            action_items_grounded=1,
            owners_verified=1,
        ),
    )


def test_storage_save_list_get_update_delete_round_trip(tmp_path: Path) -> None:
    db_path = tmp_path / "meetings_test.db"
    init_db(db_path)

    id1 = save_meeting(
        transcript=_sample_transcript(),
        analysis=_sample_analysis("First Meeting"),
        llm_model="gemini-2.5-flash",
        transcribe_model="offline-pasted",
        db_path=db_path,
    )
    id2 = save_meeting(
        transcript=_sample_transcript(),
        analysis=_sample_analysis("Second Meeting"),
        llm_model="gemini-2.5-flash",
        transcribe_model="offline-pasted",
        db_path=db_path,
    )

    rows = list_meetings(db_path=db_path)
    assert [r.id for r in rows] == [id2, id1]
    assert rows[0].title == "Second Meeting"

    loaded = get_meeting(id1, db_path=db_path)
    assert loaded.title == "First Meeting"
    assert loaded.analysis.action_items[0].owner == "Alice"
    assert loaded.transcript.full_text == "Alice: Launch beta on Friday."

    updated = _sample_analysis("First Meeting")
    updated.action_items[0].owner = "Bob"
    update_analysis(id1, updated, db_path=db_path)

    reloaded = get_meeting(id1, db_path=db_path)
    assert reloaded.analysis.action_items[0].owner == "Bob"

    assert delete_meeting(id1, db_path=db_path) is True
    assert delete_meeting(id1, db_path=db_path) is False
    with pytest.raises(StorageError, match="not found"):
        get_meeting(id1, db_path=db_path)


def test_storage_handles_corrupted_json_row(tmp_path: Path) -> None:
    db_path = tmp_path / "corrupt.db"
    init_db(db_path)

    meeting_id = save_meeting(
        transcript=_sample_transcript(),
        analysis=_sample_analysis(),
        llm_model="gemini-2.5-flash",
        transcribe_model="offline-pasted",
        db_path=db_path,
    )

    conn = sqlite3.connect(str(db_path))
    try:
        with conn:
            conn.execute(
                "UPDATE meetings SET analysis_json = ? WHERE id = ?",
                ("{corrupted-json", meeting_id),
            )
    finally:
        conn.close()

    with pytest.raises(StorageError, match="corrupted"):
        get_meeting(meeting_id, db_path=db_path)


def test_storage_stores_sql_injection_style_title_safely(tmp_path: Path) -> None:
    db_path = tmp_path / "sqli.db"
    evil_title = "'; DROP TABLE meetings; --"

    meeting_id = save_meeting(
        transcript=_sample_transcript(),
        analysis=_sample_analysis(title=evil_title),
        llm_model="gemini-2.5-flash",
        transcribe_model="offline-pasted",
        title=evil_title,
        db_path=db_path,
    )

    rows = list_meetings(db_path=db_path)
    assert len(rows) == 1
    assert rows[0].title == evil_title

    record = get_meeting(meeting_id, db_path=db_path)
    assert record.title == evil_title


def test_apply_action_item_edits_preserves_grounded_and_tracks_user_edited(tmp_path: Path) -> None:
    db_path = tmp_path / "edit.db"
    analysis = _sample_analysis("Editable Meeting")
    analysis.action_items[0].grounded = False
    analysis.action_items[0].evidence_quote = "Original quote must stay."
    analysis.action_items.append(
        ActionItem(
            task="Item to delete",
            owner=None,
            deadline_text=None,
            priority="low",
            evidence_quote="Delete me.",
            grounded=True,
            owner_verified=False,
        )
    )

    meeting_id = save_meeting(
        transcript=_sample_transcript(),
        analysis=analysis,
        llm_model="gemini-2.5-flash",
        transcribe_model="offline-pasted",
        db_path=db_path,
    )

    # Validation rejects empty task
    with pytest.raises(StorageError, match="cannot be empty"):
        apply_action_item_edits(
            analysis,
            [
                {"task": "   ", "owner": "Alice", "deadline_text": "Friday", "priority": "medium", "delete": False},
                {"task": "Item to delete", "owner": "", "deadline_text": "", "priority": "low", "delete": False},
            ],
        )

    # Edit first item, delete second item, add one new item
    updated = apply_action_item_edits(
        analysis,
        [
            {"task": "Publish release notes", "owner": "Bob", "deadline_text": "Monday", "priority": "high", "delete": False},
            {"task": "Item to delete", "owner": "", "deadline_text": "", "priority": "low", "delete": True},
        ],
        new_item={"task": "Send announcement", "owner": "", "deadline_text": "Tuesday", "priority": "medium"},
    )

    assert len(updated.action_items) == 2
    assert updated.action_items[0].task == "Publish release notes"
    assert updated.action_items[0].owner == "Bob"
    assert updated.action_items[0].user_edited is True
    # Grounded and evidence_quote must NEVER change on edit
    assert updated.action_items[0].grounded is False
    assert updated.action_items[0].evidence_quote == "Original quote must stay."

    assert updated.action_items[1].task == "Send announcement"
    assert updated.action_items[1].owner is None
    assert updated.action_items[1].user_edited is True
    assert updated.action_items[1].grounded is False

    update_analysis(meeting_id, updated, db_path=db_path)
    reloaded = get_meeting(meeting_id, db_path=db_path)
    assert len(reloaded.analysis.action_items) == 2
    assert reloaded.analysis.action_items[0].user_edited is True
    assert reloaded.analysis.action_items[0].grounded is False
