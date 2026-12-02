"""Unit and integration tests for schemas and transcription (Phase 2).

All offline tests use synthetic fixtures in `tests/fixtures/` and mocked
Gemini API clients. The `@pytest.mark.integration` test calls the real
Gemini API only when explicitly selected and skipped if key/audio is absent.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2
import pytest
from google.genai import errors as genai_errors
from pydantic import ValidationError

from src.config import PROJECT_ROOT, Settings, get_settings
from src.schemas import Transcript, TranscriptSegment
from src.transcriber import (
    GeminiAudioTranscriber,
    PlainTextTranscriber,
    SrtTranscriber,
    TranscriptionError,
    VttTranscriber,
    _GeminiSegmentSchema,
    _GeminiTranscriptPayload,
    get_transcriber,
    infer_source_type,
)

FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures"
SAMPLES_DIR = PROJECT_ROOT / "samples"


# ---------------------------------------------------------------------------
# Schema validation tests
# ---------------------------------------------------------------------------


def test_transcript_segment_rejects_empty_text() -> None:
    with pytest.raises(ValidationError):
        TranscriptSegment(text="   ")


def test_transcript_segment_rejects_inverted_timestamps() -> None:
    with pytest.raises(ValidationError):
        TranscriptSegment(start=10.0, end=5.0, text="Invalid timing.")


def test_transcript_full_text_and_empty_segments_rejected() -> None:
    transcript = Transcript(
        segments=[
            TranscriptSegment(speaker="Alice", text="Hello team."),
            TranscriptSegment(text="Let's begin."),
        ],
        source_type="pasted",
        source_name="pasted_transcript",
    )
    assert transcript.full_text == "Alice: Hello team.\nLet's begin."

    with pytest.raises(ValidationError):
        Transcript(segments=[], source_type="pasted", source_name="empty")


# ---------------------------------------------------------------------------
# Offline text / VTT / SRT parser tests (synthetic fixtures)
# ---------------------------------------------------------------------------


def test_pasted_transcriber_parses_speakers_without_inventing() -> None:
    raw = "\ufeffAlice: Let's ship on Friday.\nUnattributed remark here.\nhttps://example.com check\n"
    t = get_transcriber("pasted").transcribe(raw)
    assert t.source_type == "pasted"
    assert len(t.segments) == 3
    assert t.segments[0].speaker == "Alice"
    assert t.segments[0].text == "Let's ship on Friday."
    assert t.segments[0].start is None and t.segments[0].end is None
    assert t.segments[1].speaker is None
    assert t.segments[2].speaker is None


def test_pasted_transcriber_rejects_empty_input() -> None:
    with pytest.raises(TranscriptionError):
        PlainTextTranscriber(source_type="pasted").transcribe("   \n\t  ")


def test_txt_parser_synthetic_fixture() -> None:
    t = get_transcriber("text").transcribe(FIXTURES_DIR / "synthetic_meeting.txt")
    assert t.source_type == "text"
    assert t.source_name == "synthetic_meeting.txt"
    assert len(t.segments) == 4
    assert t.segments[0].speaker == "Alice"
    assert t.segments[2].speaker is None
    assert t.segments[3].speaker == "Dr. Patel"
    assert all(seg.start is None and seg.end is None for seg in t.segments)


def test_txt_parser_handles_utf8_bom_and_unicode() -> None:
    t = PlainTextTranscriber(source_type="text").transcribe(
        FIXTURES_DIR / "synthetic_meeting_bom.txt"
    )
    assert len(t.segments) == 2
    assert t.segments[0].speaker == "Priya"
    assert "€1,200" in t.segments[0].text
    assert "Café" in t.segments[0].text
    assert "naïve" in t.segments[1].text


def test_txt_parser_rejects_empty_file() -> None:
    with pytest.raises(TranscriptionError, match="empty"):
        PlainTextTranscriber(source_type="text").transcribe(
            FIXTURES_DIR / "synthetic_empty.txt"
        )


def test_vtt_parser_strips_headers_cues_and_keeps_timestamps() -> None:
    t = get_transcriber("vtt").transcribe(FIXTURES_DIR / "synthetic_meeting.vtt")
    assert t.source_type == "vtt"
    assert len(t.segments) == 3

    assert t.segments[0].speaker == "Alice"
    assert t.segments[0].start == 1.5
    assert t.segments[0].end == 4.25
    assert "synthetic standup" in t.segments[0].text

    assert t.segments[1].speaker == "Bob"
    assert "€500" in t.segments[1].text
    assert t.segments[1].start == 5.0
    assert t.segments[1].end == 8.0

    assert t.segments[2].speaker is None
    assert t.segments[2].start == 10.0
    assert t.segments[2].end == 12.5


def test_srt_parser_strips_numbers_tags_and_keeps_timestamps() -> None:
    t = get_transcriber("srt").transcribe(FIXTURES_DIR / "synthetic_meeting.srt")
    assert t.source_type == "srt"
    assert len(t.segments) == 3

    assert t.segments[0].speaker == "Alice"
    assert t.segments[0].start == 0.5
    assert t.segments[0].end == 3.2
    assert "naïve café" in t.segments[0].text

    assert t.segments[1].speaker == "Bob"
    assert "<i>" not in t.segments[1].text
    assert t.segments[1].start == 4.0
    assert t.segments[1].end == 7.5

    assert t.segments[2].speaker is None


def test_malformed_timestamps_do_not_crash_or_invent_numbers() -> None:
    vtt = VttTranscriber().transcribe(FIXTURES_DIR / "synthetic_malformed.vtt")
    assert len(vtt.segments) == 2
    assert vtt.segments[0].start is None and vtt.segments[0].end is None
    assert vtt.segments[0].speaker == "Alice"
    assert vtt.segments[1].start == 6.0 and vtt.segments[1].end == 9.0

    srt = SrtTranscriber().transcribe(FIXTURES_DIR / "synthetic_malformed.srt")
    assert len(srt.segments) == 2
    assert srt.segments[0].start is None and srt.segments[0].end is None
    assert srt.segments[1].start == 3.0 and srt.segments[1].end == 6.5


def test_infer_source_type_and_factory() -> None:
    assert infer_source_type(Path("call.mpeg")) == "audio"
    assert infer_source_type(Path("notes.vtt")) == "vtt"
    assert infer_source_type(Path("subs.srt")) == "srt"
    assert infer_source_type(Path("plain.txt")) == "text"
    assert infer_source_type("plain pasted string") == "pasted"

    with pytest.raises(ValueError):
        get_transcriber("unknown_backend")


# ---------------------------------------------------------------------------
# Mocked GeminiAudioTranscriber unit tests
# ---------------------------------------------------------------------------


def _make_dummy_settings(model: str = "gemini-2.5-flash") -> Settings:
    return Settings(
        gemini_api_key="test-placeholder-key",
        llm_model=model,
        transcribe_model=model,
        db_path=Path("data/meetings.db"),
    )


def test_gemini_transcriber_success_mocked(tmp_path: Path) -> None:
    audio_file = tmp_path / "synthetic_audio.mpeg"
    audio_file.write_bytes(b"\xff\xfb\xe4\x64" + b"\x00" * 128)

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        prompt_feedback=None,
        parsed=_GeminiTranscriptPayload(
            segments=[
                _GeminiSegmentSchema(
                    start=0.0,
                    end=3.5,
                    speaker="Speaker 1",
                    text="Welcome to the meeting.",
                ),
                _GeminiSegmentSchema(
                    start=3.5,
                    end=6.0,
                    speaker=None,
                    text="[inaudible]",
                ),
            ]
        ),
        text='{"segments": []}',
    )

    transcriber = GeminiAudioTranscriber(
        settings=_make_dummy_settings(),
        client=mock_client,
    )
    result = transcriber.transcribe(audio_file)

    assert result.source_type == "audio"
    assert result.source_name == "synthetic_audio.mpeg"
    assert len(result.segments) == 2
    assert result.segments[0].speaker == "Speaker 1"
    assert result.segments[1].text == "[inaudible]"

    # Confirm `.mpeg` sent as `audio/mpeg` rather than `video/mpeg`.
    call_kwargs = mock_client.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-2.5-flash"
    audio_part = call_kwargs["contents"][1]
    assert audio_part.inline_data.mime_type == "audio/mpeg"


def test_gemini_transcriber_retries_on_429_then_succeeds(tmp_path: Path) -> None:
    audio_file = tmp_path / "synthetic_retry.mp3"
    audio_file.write_bytes(b"ID3" + b"\x00" * 64)

    rate_limit_err = genai_errors.APIError(
        code=429,
        response_json={"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
    )
    ok_response = SimpleNamespace(
        prompt_feedback=None,
        parsed=_GeminiTranscriptPayload(
            segments=[_GeminiSegmentSchema(text="Retry worked cleanly.")]
        ),
        text="",
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [rate_limit_err, ok_response]
    sleeps: list[float] = []

    transcriber = GeminiAudioTranscriber(
        settings=_make_dummy_settings(),
        client=mock_client,
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    result = transcriber.transcribe(audio_file)

    assert len(result.segments) == 1
    assert result.segments[0].text == "Retry worked cleanly."
    assert mock_client.models.generate_content.call_count == 2
    assert sleeps == [1.0]


def test_gemini_transcriber_empty_response_raises(tmp_path: Path) -> None:
    audio_file = tmp_path / "synthetic_empty_resp.wav"
    audio_file.write_bytes(b"RIFF" + b"\x00" * 64)

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        prompt_feedback=None,
        parsed=None,
        text="   ",
    )

    transcriber = GeminiAudioTranscriber(
        settings=_make_dummy_settings(),
        client=mock_client,
    )
    with pytest.raises(TranscriptionError, match="empty or blocked"):
        transcriber.transcribe(audio_file)


def test_gemini_transcriber_rejects_bad_file_type_and_oversized_file(tmp_path: Path) -> None:
    bad_file = tmp_path / "not_audio.exe"
    bad_file.write_bytes(b"MZ" + b"\x00" * 32)

    oversized_file = tmp_path / "too_big.mp3"
    oversized_file.write_bytes(b"ID3" + b"\x00" * 200)

    mock_client = MagicMock()
    transcriber = GeminiAudioTranscriber(
        settings=_make_dummy_settings(),
        client=mock_client,
        max_audio_bytes=100,
    )

    with pytest.raises(TranscriptionError, match="Unsupported audio format"):
        transcriber.transcribe(bad_file)

    with pytest.raises(TranscriptionError, match="inline upload limit"):
        transcriber.transcribe(oversized_file)

    mock_client.models.generate_content.assert_not_called()


def test_gemini_transcriber_retries_on_network_error_then_succeeds(tmp_path: Path) -> None:
    audio_file = tmp_path / "synthetic_net_retry.mp3"
    audio_file.write_bytes(b"ID3" + b"\x00" * 64)

    ok_response = SimpleNamespace(
        prompt_feedback=None,
        parsed=_GeminiTranscriptPayload(
            segments=[_GeminiSegmentSchema(text="Recovered after network blip.")]
        ),
        text="",
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        httpx2.ConnectError("DNS lookup failed"),
        ok_response,
    ]
    sleeps: list[float] = []

    transcriber = GeminiAudioTranscriber(
        settings=_make_dummy_settings(),
        client=mock_client,
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    result = transcriber.transcribe(audio_file)

    assert len(result.segments) == 1
    assert result.segments[0].text == "Recovered after network blip."
    assert mock_client.models.generate_content.call_count == 2
    assert sleeps == [1.0]


def test_gemini_transcriber_network_error_exhausted_raises_clear_message(tmp_path: Path) -> None:
    audio_file = tmp_path / "synthetic_net_fail.mp3"
    audio_file.write_bytes(b"ID3" + b"\x00" * 64)

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = httpx2.ReadTimeout("Timed out")
    sleeps: list[float] = []

    transcriber = GeminiAudioTranscriber(
        settings=_make_dummy_settings(),
        client=mock_client,
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    with pytest.raises(
        TranscriptionError,
        match="Could not reach the Gemini API. Check your internet connection.",
    ):
        transcriber.transcribe(audio_file)

    assert mock_client.models.generate_content.call_count == 3
    assert sleeps == [1.0, 2.0]


# ---------------------------------------------------------------------------
# Live Gemini API integration test (skipped if key or sample audio missing)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_gemini_audio_integration_sample_meeting() -> None:
    sample_files = sorted(SAMPLES_DIR.glob("sample_meeting.*"))
    if not sample_files:
        pytest.skip("No samples/sample_meeting.* file present.")

    settings = get_settings(require_api_key=False)
    if not settings.gemini_api_key:
        pytest.skip("GEMINI_API_KEY not configured in environment.")

    transcriber = get_transcriber("audio", settings=settings)
    transcript = transcriber.transcribe(sample_files[0])
    assert transcript.source_type == "audio"
    assert len(transcript.segments) >= 1
    assert len(transcript.full_text.strip()) > 0
