"""Offline unit tests for Markdown, PDF, and JSON export (Phase 5)."""

from __future__ import annotations

from pathlib import Path

from src.exporter import to_json, to_markdown, to_pdf_bytes
from src.schemas import (
    ActionItem,
    Decision,
    GroundingStats,
    MeetingAnalysis,
    Transcript,
    TranscriptSegment,
)
from src.storage import MeetingRecord


def _sample_record(with_non_latin: bool = False) -> MeetingRecord:
    extra = " — café €500 ₹50,000 नमस्ते 🚀" if with_non_latin else ""
    transcript = Transcript(
        segments=[
            TranscriptSegment(
                start=0.0,
                end=5.0,
                speaker="Alice",
                text=f"We decided to launch beta on Friday.{extra}",
            ),
            TranscriptSegment(
                start=5.0,
                end=10.0,
                speaker=None,
                text="Someone needs to email the client.",
            ),
        ],
        source_type="pasted",
        source_name="sample.txt",
    )
    analysis = MeetingAnalysis(
        title=f"Sprint Sync{extra}",
        summary=f"Team agreed to launch beta on Friday.{extra}",
        key_points=["Launch beta on Friday"],
        decisions=[
            Decision(
                text="Launch beta on Friday",
                evidence_quote="We decided to launch beta on Friday.",
                grounded=True,
            ),
            Decision(
                text="Unverified decision",
                evidence_quote="Not in transcript.",
                grounded=False,
            ),
        ],
        action_items=[
            ActionItem(
                task="Email the client",
                owner=None,
                deadline_text=None,
                priority="not_stated",
                evidence_quote="Someone needs to email the client.",
                grounded=True,
                owner_verified=False,
                owner_cleared=True,
                user_edited=True,
            ),
            ActionItem(
                task="Prepare release notes",
                owner="Alice",
                deadline_text="Thursday",
                priority="high",
                evidence_quote="We decided to launch beta on Friday.",
                grounded=False,
                owner_verified=True,
                owner_cleared=False,
                user_edited=False,
            ),
        ],
        open_questions=["Who owns client email?"],
        next_meeting="Monday at 10",
        grounding_stats=GroundingStats(
            decisions_grounded=1,
            decisions_ungrounded=1,
            action_items_grounded=1,
            action_items_ungrounded=1,
            owners_verified=1,
            owners_cleared=1,
        ),
    )
    return MeetingRecord(
        id=1,
        title=analysis.title or "Sprint Sync",
        created_at="2026-12-03T01:00:00+00:00",
        source_type="pasted",
        source_name="sample.txt",
        transcript=transcript,
        analysis=analysis,
        llm_model="gemini-2.5-flash",
        transcribe_model="offline-pasted",
        updated_at="2026-12-03T01:00:00+00:00",
    )


def test_to_markdown_contains_expected_sections_and_markers() -> None:
    md = to_markdown(_sample_record())
    for expected in (
        "# Sprint Sync",
        "## Summary",
        "## Key Points",
        "## Decisions",
        "## Action Items",
        "## Open Questions",
        "## Next Meeting",
        "## Full Transcript",
        "Unassigned",
        "needs verification",
        "edited by you",
        "[needs verification]",
        "Alice: We decided to launch beta on Friday.",
    ):
        assert expected in md


def test_to_json_round_trips_meeting_record() -> None:
    record = _sample_record()
    raw_json = to_json(record)
    reloaded = MeetingRecord.model_validate_json(raw_json)
    assert reloaded.id == record.id
    assert reloaded.analysis.action_items[0].user_edited is True


def test_to_pdf_bytes_valid_pdf_and_handles_non_latin_without_crash(tmp_path: Path) -> None:
    record = _sample_record(with_non_latin=True)

    # 1. Default (uses Windows Arial TTF if present, else core Helvetica)
    pdf_bytes = to_pdf_bytes(record)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 500

    # 2. Explicit missing TTF path forces Latin-1 core Helvetica fallback + safe replacement
    missing_font = tmp_path / "does_not_exist.ttf"
    fallback_bytes = to_pdf_bytes(
        record,
        unicode_ttf_path=missing_font,
        bold_ttf_path=missing_font,
    )
    assert fallback_bytes.startswith(b"%PDF-")
    assert len(fallback_bytes) > 500
