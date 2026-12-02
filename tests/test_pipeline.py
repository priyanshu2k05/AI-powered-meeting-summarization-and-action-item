"""Unit tests for UI-independent `MeetingPipeline` (Phase 4)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.config import Settings
from src.pipeline import MeetingPipeline, PipelineError, sanitize_filename
from src.schemas import (
    ActionItem,
    Decision,
    GroundingStats,
    MeetingAnalysis,
    Transcript,
    TranscriptSegment,
)
from src.storage import get_meeting
from src.summarizer import SummarizationError
from src.transcriber import TranscriptionError, get_transcriber


def _settings(db_path: Path, api_key: str = "test-key") -> Settings:
    return Settings(
        gemini_api_key=api_key,
        llm_model="gemini-2.5-flash",
        transcribe_model="gemini-2.5-flash",
        db_path=db_path,
    )


def _sample_transcript(source_type: str = "audio", source_name: str = "call.mp3") -> Transcript:
    return Transcript(
        segments=[TranscriptSegment(speaker="Rahul", text="I will fix the bug by Wednesday.")],
        source_type=source_type,  # type: ignore[arg-type]
        source_name=source_name,
    )


def _sample_analysis() -> MeetingAnalysis:
    return MeetingAnalysis(
        title="Weekly Sync",
        summary="Rahul will fix the bug by Wednesday.",
        decisions=[
            Decision(
                text="Fix bug before release",
                evidence_quote="I will fix the bug by Wednesday.",
                grounded=True,
            )
        ],
        action_items=[
            ActionItem(
                task="Fix the bug",
                owner="Rahul",
                deadline_text="Wednesday",
                priority="not_stated",
                evidence_quote="I will fix the bug by Wednesday.",
                grounded=True,
                owner_verified=True,
            )
        ],
        grounding_stats=GroundingStats(
            decisions_grounded=1,
            action_items_grounded=1,
            owners_verified=1,
        ),
    )


def test_pipeline_success_and_progress_stages(tmp_path: Path) -> None:
    db_path = tmp_path / "pipeline.db"
    audio_file = tmp_path / "sample.mp3"
    audio_file.write_bytes(b"ID3" + b"\x00" * 64)

    mock_transcriber = MagicMock()
    mock_transcriber.transcribe.return_value = _sample_transcript()
    mock_summarizer = MagicMock()
    mock_summarizer.summarize.return_value = _sample_analysis()

    stages: list[str] = []
    pipeline = MeetingPipeline(
        settings=_settings(db_path),
        db_path=db_path,
        transcriber_factory=lambda source_type, **kwargs: mock_transcriber,
        summarizer=mock_summarizer,
    )

    meeting_id = pipeline.process_audio(audio_file, on_progress=stages.append)
    assert stages == ["Transcribing", "Analyzing", "Saving"]

    record = get_meeting(meeting_id, db_path=db_path)
    assert record.title == "Weekly Sync"
    assert record.analysis.action_items[0].owner == "Rahul"


@pytest.mark.parametrize(
    ("exc_factory", "expected_substr"),
    [
        (lambda: TranscriptionError("Audio file is too big for inline upload limit."), "inline upload limit"),
        (lambda: TranscriptionError("Unsupported audio format '.xyz'."), "Unsupported audio format"),
        (lambda: SummarizationError("Could not reach the Gemini API. Check your internet connection."), "internet connection"),
        (lambda: SummarizationError("Gemini API rate limit / quota exceeded (HTTP 429)."), "429"),
        (lambda: SummarizationError("Gemini blocked the summarization request (SAFETY)."), "blocked"),
        (lambda: SummarizationError("Model output failed JSON schema validation after 3 attempts."), "validation"),
    ],
)
def test_pipeline_maps_known_errors_to_pipeline_error(
    tmp_path: Path,
    exc_factory,
    expected_substr: str,
) -> None:
    db_path = tmp_path / "err.db"
    mock_summarizer = MagicMock()
    mock_summarizer.summarize.side_effect = exc_factory()

    pipeline = MeetingPipeline(
        settings=_settings(db_path),
        db_path=db_path,
        transcriber_factory=get_transcriber,
        summarizer=mock_summarizer,
    )

    with pytest.raises(PipelineError) as exc_info:
        pipeline.process_text("Rahul will fix the bug by Wednesday.", "pasted")

    assert expected_substr in exc_info.value.user_message


def test_pipeline_rejects_oversized_and_unsupported_audio(tmp_path: Path) -> None:
    db_path = tmp_path / "audio_err.db"
    bad_file = tmp_path / "bad.xyz"
    bad_file.write_bytes(b"123")

    big_file = tmp_path / "big.mp3"
    big_file.write_bytes(b"ID3" + b"\x00" * 200)

    def _small_cap_factory(source_type: str, **kwargs):
        if source_type == "audio":
            from src.transcriber import GeminiAudioTranscriber

            return GeminiAudioTranscriber(
                settings=_settings(db_path),
                client=MagicMock(),
                max_audio_bytes=100,
            )
        return get_transcriber(source_type)

    pipeline = MeetingPipeline(
        settings=_settings(db_path),
        db_path=db_path,
        transcriber_factory=_small_cap_factory,
        summarizer=MagicMock(),
    )

    with pytest.raises(PipelineError, match="Unsupported audio format"):
        pipeline.process_audio(bad_file)

    with pytest.raises(PipelineError, match="inline upload limit"):
        pipeline.process_audio(big_file)


def test_pipeline_rejects_missing_api_key_and_empty_input(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    mock_summarizer = MagicMock()

    pipeline_no_key = MeetingPipeline(
        settings=_settings(db_path, api_key=""),
        db_path=db_path,
        summarizer=mock_summarizer,
    )

    with pytest.raises(PipelineError, match="empty"):
        pipeline_no_key.process_text("   \n\t ", "pasted")

    with pytest.raises(PipelineError, match="GEMINI_API_KEY is missing"):
        pipeline_no_key.process_text("Alice: Valid text.", "pasted")

    mock_summarizer.summarize.assert_not_called()


def test_pipeline_deletes_temp_uploaded_file_even_on_failure(tmp_path: Path) -> None:
    db_path = tmp_path / "cleanup.db"
    captured_paths: list[Path] = []

    class FailingAudioTranscriber:
        def transcribe(self, source: str | Path) -> Transcript:
            p = Path(source)
            captured_paths.append(p)
            assert p.exists()
            raise TranscriptionError("Simulated transcription failure.")

    pipeline = MeetingPipeline(
        settings=_settings(db_path),
        db_path=db_path,
        transcriber_factory=lambda source_type, **kwargs: FailingAudioTranscriber(),
    )

    with pytest.raises(PipelineError, match="Simulated transcription failure"):
        pipeline.process_uploaded_bytes(
            b"ID3" + b"\x00" * 32,
            "../../secret path/weird?.mp3",
        )

    assert len(captured_paths) == 1
    assert not captured_paths[0].exists()
    assert not captured_paths[0].parent.exists()
    # Confirm no leftover user-supplied path segments were used.
    assert captured_paths[0].name == "upload.mp3"
    assert sanitize_filename("../../evil name?.mp3") == "evil_name_.mp3"
    # Ensure standard temp dir isn't leaking `meeting_upload_` directories from this test.
    assert not any(
        captured_paths[0].parent == p for p in Path(tempfile.gettempdir()).glob("meeting_upload_*")
    )
