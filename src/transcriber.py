"""Transcription interfaces, offline text/subtitle parsers, and Gemini audio transcriber."""

from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

import httpcore2
import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from src.config import DEFAULT_GEMINI_MODEL, Settings, get_settings
from src.logger import get_logger
from src.schemas import Transcript, TranscriptSegment

logger = get_logger(__name__)

# Supported audio file extensions and explicit MIME types for Gemini audio API.
# Note: `.mpeg` is mapped explicitly to `audio/mpeg` because Python's `mimetypes`
# defaults `.mpeg` to `video/mpeg`, even for MP3 audio streams.
SUPPORTED_AUDIO_MIME_TYPES: dict[str, str] = {
    ".wav": "audio/wav",
    ".mp3": "audio/mp3",
    ".mpeg": "audio/mpeg",
    ".mpga": "audio/mpeg",
    ".aac": "audio/aac",
    ".aiff": "audio/aiff",
    ".aif": "audio/aiff",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".flac": "audio/flac",
    ".m4a": "audio/m4a",
    ".opus": "audio/opus",
    ".webm": "audio/webm",
}

TEXT_EXTENSIONS = {".txt", ".vtt", ".srt"}

# 15 MB raw cap keeps base64-encoded inline JSON requests safely below Gemini's 20 MB limit.
DEFAULT_MAX_AUDIO_BYTES = 15 * 1024 * 1024
DEFAULT_TIMEOUT_MS = 120_000
DEFAULT_MAX_RETRIES = 3

# Speaker pattern: starts with a letter, up to 40 chars, followed by `:` and text.
_SPEAKER_LINE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 .'\-]{0,39}):\s+(.+)$")
_VTT_VOICE_TAG_RE = re.compile(r"^<v(?:\s+([^>]+))?>(.+?)(?:</v>)?$", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_TIMESTAMP_RANGE_RE = re.compile(
    r"^\s*([0-9:.]+,[0-9]+|[0-9:.]+)\s*-->\s*([0-9:.]+,[0-9]+|[0-9:.]+)(?:\s+.*)?$"
)


class TranscriptionError(Exception):
    """User-facing error raised when transcription or input parsing fails."""


class _GeminiSegmentSchema(BaseModel):
    """Internal schema passed to Gemini structured output for audio transcription."""

    start: float | None = None
    end: float | None = None
    speaker: str | None = None
    text: str


class _GeminiTranscriptPayload(BaseModel):
    """Internal container schema for Gemini structured audio transcription."""

    segments: list[_GeminiSegmentSchema]


class Transcriber(ABC):
    """Abstract interface for transcript ingestion and audio transcription backends."""

    @abstractmethod
    def transcribe(self, source: str | Path) -> Transcript:
        """Transcribe or parse `source` into a normalized `Transcript`."""


def _read_utf8_file(path: Path) -> str:
    """Read a UTF-8 (or UTF-8 with BOM) text file, validating existence and non-emptiness."""
    if not path.exists() or not path.is_file():
        raise TranscriptionError(f"Input file not found: {path}")
    if path.stat().st_size == 0:
        raise TranscriptionError(f"Input file is empty: {path.name}")
    try:
        content = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TranscriptionError(
            f"Could not decode '{path.name}' as UTF-8 text."
        ) from exc
    if not content.strip():
        raise TranscriptionError(f"Input file contains only whitespace: {path.name}")
    return content


def _split_speaker_and_text(raw_line: str) -> tuple[str | None, str]:
    """Extract an explicit `Speaker: text` prefix or WebVTT `<v Name>` tag if present."""
    stripped = raw_line.strip()
    if not stripped:
        return None, ""

    vtt_match = _VTT_VOICE_TAG_RE.match(stripped)
    if vtt_match:
        speaker = (vtt_match.group(1) or "").strip() or None
        inner = _HTML_TAG_RE.sub("", vtt_match.group(2)).strip()
        return speaker, inner

    cleaned = _HTML_TAG_RE.sub("", stripped).strip()
    speaker_match = _SPEAKER_LINE_RE.match(cleaned)
    if speaker_match:
        speaker_candidate = speaker_match.group(1).strip()
        body = speaker_match.group(2).strip()
        # Avoid false positives on URL schemes or overly long prefixes.
        if speaker_candidate.lower() not in {"http", "https", "ftp"} and len(speaker_candidate.split()) <= 4:
            return speaker_candidate, body

    return None, cleaned


def _parse_timestamp_seconds(raw_ts: str) -> float | None:
    """Parse `HH:MM:SS.mmm`, `HH:MM:SS,mmm`, or `MM:SS.mmm` into seconds.

    Returns None when the timestamp is malformed instead of inventing a value.
    """
    token = raw_ts.strip().replace(",", ".")
    parts = token.split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        if len(parts) == 2:
            minutes_str, seconds_str = parts
            hours = 0
            minutes = int(minutes_str)
        else:
            hours_str, minutes_str, seconds_str = parts
            hours = int(hours_str)
            minutes = int(minutes_str)
        seconds = float(seconds_str)
    except ValueError:
        return None

    if hours < 0 or minutes < 0 or minutes >= 60 or seconds < 0 or seconds >= 60:
        return None
    return round(hours * 3600 + minutes * 60 + seconds, 3)


def _parse_timestamp_range(line: str) -> tuple[float | None, float | None, bool]:
    """Check whether `line` is a cue timing line and parse `(start, end, is_timing_line)`."""
    if "-->" not in line:
        return None, None, False
    match = _TIMESTAMP_RANGE_RE.match(line)
    if not match:
        return None, None, True
    start = _parse_timestamp_seconds(match.group(1))
    end = _parse_timestamp_seconds(match.group(2))
    if start is None or end is None or end < start:
        # Malformed or inverted timestamps: do not invent values.
        return None, None, True
    return start, end, True


def _build_segments_from_lines(
    lines: list[str],
    start: float | None = None,
    end: float | None = None,
) -> list[TranscriptSegment]:
    """Create `TranscriptSegment` items from non-empty text lines."""
    segments: list[TranscriptSegment] = []
    for line in lines:
        speaker, text = _split_speaker_and_text(line)
        if not text:
            continue
        segments.append(
            TranscriptSegment(
                start=start,
                end=end,
                speaker=speaker,
                text=text,
            )
        )
    return segments


class PlainTextTranscriber(Transcriber):
    """Parser for pasted plain text and `.txt` transcript files (offline)."""

    def __init__(self, source_type: str = "text") -> None:
        if source_type not in ("text", "pasted"):
            raise ValueError(f"Unsupported PlainTextTranscriber source_type: {source_type}")
        self.source_type = source_type

    def transcribe(self, source: str | Path) -> Transcript:
        if self.source_type == "pasted":
            if isinstance(source, Path):
                raw_text = _read_utf8_file(source)
                source_name = source.name
            else:
                raw_text = str(source).lstrip("\ufeff")
                source_name = "pasted_transcript"
        else:
            path = Path(source)
            if path.suffix.lower() != ".txt":
                raise TranscriptionError(f"Expected a .txt file, got: {path.name}")
            raw_text = _read_utf8_file(path)
            source_name = path.name

        if not raw_text.strip():
            raise TranscriptionError("Transcript text is empty.")

        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        segments = _build_segments_from_lines(lines)
        if not segments:
            raise TranscriptionError("Transcript contains no readable text.")

        return Transcript(
            segments=segments,
            source_type=self.source_type,  # type: ignore[arg-type]
            source_name=source_name,
        )


class VttTranscriber(Transcriber):
    """Offline parser for WebVTT (`.vtt`) subtitle/transcript files."""

    def transcribe(self, source: str | Path) -> Transcript:
        path = Path(source)
        if path.suffix.lower() != ".vtt":
            raise TranscriptionError(f"Expected a .vtt file, got: {path.name}")

        raw_text = _read_utf8_file(path)
        blocks = re.split(r"\r?\n\s*\r?\n", raw_text.strip())

        segments: list[TranscriptSegment] = []
        for block in blocks:
            raw_lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not raw_lines:
                continue

            first_upper = raw_lines[0].upper()
            if first_upper.startswith("WEBVTT") or first_upper.startswith(("NOTE", "STYLE", "REGION")):
                # Header or metadata block; skip header lines unless a cue timing line appears inside.
                timing_idx = next((i for i, ln in enumerate(raw_lines) if "-->" in ln), None)
                if timing_idx is None:
                    continue
                raw_lines = raw_lines[timing_idx:]

            timing_idx = next((i for i, ln in enumerate(raw_lines) if "-->" in ln), None)
            if timing_idx is not None:
                start, end, _ = _parse_timestamp_range(raw_lines[timing_idx])
                text_lines = raw_lines[timing_idx + 1 :]
                if not text_lines:
                    continue
                # Join multi-line cue text or preserve per-speaker lines if distinct speakers exist.
                cue_segments = _build_cue_segments(text_lines, start=start, end=end)
                segments.extend(cue_segments)
            else:
                # Plain non-header lines without timing arrow: preserve text without inventing timestamps.
                # Skip single-line numeric cue IDs if isolated.
                filtered = [ln for ln in raw_lines if not ln.isdigit()]
                segments.extend(_build_segments_from_lines(filtered, start=None, end=None))

        if not segments:
            raise TranscriptionError(f"WebVTT file '{path.name}' contains no transcript cues.")

        return Transcript(segments=segments, source_type="vtt", source_name=path.name)


class SrtTranscriber(Transcriber):
    """Offline parser for SubRip (`.srt`) subtitle/transcript files."""

    def transcribe(self, source: str | Path) -> Transcript:
        path = Path(source)
        if path.suffix.lower() != ".srt":
            raise TranscriptionError(f"Expected a .srt file, got: {path.name}")

        raw_text = _read_utf8_file(path)
        blocks = re.split(r"\r?\n\s*\r?\n", raw_text.strip())

        segments: list[TranscriptSegment] = []
        for block in blocks:
            raw_lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not raw_lines:
                continue

            timing_idx = next((i for i, ln in enumerate(raw_lines) if "-->" in ln), None)
            if timing_idx is not None:
                start, end, _ = _parse_timestamp_range(raw_lines[timing_idx])
                text_lines = raw_lines[timing_idx + 1 :]
                if not text_lines:
                    continue
                segments.extend(_build_cue_segments(text_lines, start=start, end=end))
            else:
                # Strip bare numeric cue indices when timing line is absent/corrupt.
                filtered = [ln for ln in raw_lines if not ln.isdigit()]
                segments.extend(_build_segments_from_lines(filtered, start=None, end=None))

        if not segments:
            raise TranscriptionError(f"SRT file '{path.name}' contains no transcript cues.")

        return Transcript(segments=segments, source_type="srt", source_name=path.name)


def _build_cue_segments(
    text_lines: list[str],
    start: float | None,
    end: float | None,
) -> list[TranscriptSegment]:
    """Build one segment per cue, or split if multiple lines explicitly label speakers."""
    parsed_lines = [_split_speaker_and_text(ln) for ln in text_lines]
    parsed_lines = [(spk, txt) for spk, txt in parsed_lines if txt]
    if not parsed_lines:
        return []

    has_multiple_speakers = len({spk for spk, _ in parsed_lines if spk}) > 1 or (
        len(parsed_lines) > 1 and any(spk is not None for spk, _ in parsed_lines[1:])
    )
    if has_multiple_speakers:
        return [
            TranscriptSegment(start=start, end=end, speaker=spk, text=txt)
            for spk, txt in parsed_lines
        ]

    speaker = parsed_lines[0][0]
    combined_text = " ".join(txt for _, txt in parsed_lines)
    return [TranscriptSegment(start=start, end=end, speaker=speaker, text=combined_text)]


class GeminiAudioTranscriber(Transcriber):
    """Audio transcriber backed by Gemini API multimodal audio understanding."""

    TRANSCRIPTION_PROMPT = (
        "Transcribe the spoken audio verbatim in its original language.\n"
        "Strict rules:\n"
        "1. Do NOT summarize, translate, paraphrase, or add any words not spoken.\n"
        "2. Use [inaudible] for any unclear or unintelligible speech.\n"
        "3. Only set 'speaker' (e.g., 'Speaker 1', 'Speaker 2') if multiple distinct "
        "voices are clearly distinguishable; otherwise set 'speaker' to null.\n"
        "4. Only set 'start' and 'end' (in seconds) if timestamps are reliably "
        "determinable from the audio; otherwise set them to null.\n"
        "Return JSON matching the provided schema."
    )

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
        max_audio_bytes: int = DEFAULT_MAX_AUDIO_BYTES,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings(require_api_key=False)
        self._client = client
        self.max_audio_bytes = max_audio_bytes
        self.timeout_ms = timeout_ms
        self.max_retries = max(1, max_retries)
        self._sleep = sleep_fn

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        api_key = self.settings.require_api_key()
        self._client = genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=self.timeout_ms),
        )
        return self._client

    def _validate_audio_file(self, path: Path) -> tuple[bytes, str]:
        if not path.exists() or not path.is_file():
            raise TranscriptionError(f"Audio file not found: {path}")

        suffix = path.suffix.lower()
        mime_type = SUPPORTED_AUDIO_MIME_TYPES.get(suffix)
        if not mime_type:
            allowed = ", ".join(sorted(SUPPORTED_AUDIO_MIME_TYPES.keys()))
            raise TranscriptionError(
                f"Unsupported audio format '{suffix or '(none)'}'. Supported formats: {allowed}"
            )

        file_size = path.stat().st_size
        if file_size == 0:
            raise TranscriptionError(f"Audio file is empty: {path.name}")

        if file_size > self.max_audio_bytes:
            limit_mb = self.max_audio_bytes / (1024 * 1024)
            actual_mb = file_size / (1024 * 1024)
            raise TranscriptionError(
                f"Audio file '{path.name}' is {actual_mb:.2f} MB, exceeding the "
                f"{limit_mb:.1f} MB inline upload limit. Please trim or compress the audio."
            )

        return path.read_bytes(), mime_type

    def transcribe(self, source: str | Path) -> Transcript:
        path = Path(source)
        audio_bytes, mime_type = self._validate_audio_file(path)
        model_name = self.settings.transcribe_model or DEFAULT_GEMINI_MODEL

        logger.info(
            "Starting Gemini audio transcription: file=%s mime=%s size_bytes=%d model=%s",
            path.name,
            mime_type,
            len(audio_bytes),
            model_name,
        )

        client = self._get_client()
        audio_part = genai_types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
        config = genai_types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=_GeminiTranscriptPayload,
        )

        last_error: Exception | None = None
        response: Any | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=[self.TRANSCRIPTION_PROMPT, audio_part],
                    config=config,
                )
                break
            except genai_errors.APIError as exc:
                last_error = exc
                status_code = getattr(exc, "code", None)
                is_retryable = status_code == 429 or (
                    isinstance(status_code, int) and 500 <= status_code < 600
                )
                logger.warning(
                    "Gemini APIError on attempt %d/%d (code=%s, retryable=%s)",
                    attempt,
                    self.max_retries,
                    status_code,
                    is_retryable,
                )
                if not is_retryable or attempt == self.max_retries:
                    raise TranscriptionError(
                        self._format_api_error(status_code)
                    ) from exc
                self._sleep(float(2 ** (attempt - 1)))
            except (
                TimeoutError,
                OSError,
                httpx2.TransportError,
                httpcore2.NetworkError,
                httpcore2.TimeoutException,
            ) as exc:
                last_error = exc
                logger.warning(
                    "Network/timeout error on attempt %d/%d: %s",
                    attempt,
                    self.max_retries,
                    type(exc).__name__,
                )
                if attempt == self.max_retries:
                    raise TranscriptionError(
                        "Could not reach the Gemini API. Check your internet connection."
                    ) from exc
                self._sleep(float(2 ** (attempt - 1)))
            except Exception as exc:
                raise TranscriptionError(
                    f"Unexpected transcription error ({type(exc).__name__})."
                ) from exc

        if response is None:
            raise TranscriptionError("Audio transcription failed without a response.") from last_error

        payload = self._extract_payload(response)
        segments: list[TranscriptSegment] = []
        for item in payload.segments:
            cleaned_text = item.text.strip()
            if not cleaned_text:
                continue
            start = item.start
            end = item.end
            # Never pass inverted timestamps into TranscriptSegment validation.
            if start is not None and end is not None and end < start:
                start, end = None, None
            segments.append(
                TranscriptSegment(
                    start=start,
                    end=end,
                    speaker=item.speaker,
                    text=cleaned_text,
                )
            )

        if not segments:
            raise TranscriptionError(
                "Transcription completed but returned no spoken content."
            )

        logger.info(
            "Completed Gemini audio transcription: file=%s segments=%d",
            path.name,
            len(segments),
        )
        return Transcript(segments=segments, source_type="audio", source_name=path.name)

    @staticmethod
    def _format_api_error(status_code: int | None) -> str:
        if status_code == 429:
            return "Gemini API rate limit / quota exceeded (HTTP 429). Please wait and retry."
        if isinstance(status_code, int) and 500 <= status_code < 600:
            return f"Gemini API server error (HTTP {status_code}). Please retry shortly."
        if status_code in (401, 403):
            return "Gemini API authentication failed. Please check GEMINI_API_KEY in `.env`."
        if status_code == 400:
            return "Gemini API rejected the audio request (HTTP 400). Check the audio format."
        return f"Gemini API request failed (HTTP {status_code or 'unknown'})."

    @staticmethod
    def _extract_payload(response: Any) -> _GeminiTranscriptPayload:
        # Check for safety/prompt blocking first.
        prompt_feedback = getattr(response, "prompt_feedback", None)
        block_reason = getattr(prompt_feedback, "block_reason", None)
        if block_reason:
            raise TranscriptionError(
                f"Gemini blocked the audio transcription request ({block_reason})."
            )

        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, _GeminiTranscriptPayload):
            return parsed
        if isinstance(parsed, dict):
            try:
                return _GeminiTranscriptPayload.model_validate(parsed)
            except ValidationError as exc:
                raise TranscriptionError("Gemini returned an invalid transcription structure.") from exc

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise TranscriptionError(
                "Gemini returned an empty or blocked transcription response."
            )

        try:
            data = json.loads(raw_text)
            return _GeminiTranscriptPayload.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise TranscriptionError(
                "Gemini response could not be parsed as valid transcription JSON."
            ) from exc


def infer_source_type(source: str | Path) -> str:
    """Infer transcriber source type from a file path extension or treat string as pasted."""
    if isinstance(source, Path):
        suffix = source.suffix.lower()
    else:
        candidate = Path(source)
        if not candidate.suffix:
            return "pasted"
        suffix = candidate.suffix.lower()

    if suffix == ".txt":
        return "text"
    if suffix == ".vtt":
        return "vtt"
    if suffix == ".srt":
        return "srt"
    if suffix in SUPPORTED_AUDIO_MIME_TYPES:
        return "audio"
    raise TranscriptionError(
        f"Unsupported file extension '{suffix}'. Supported: .txt, .vtt, .srt, or audio "
        f"({', '.join(sorted(SUPPORTED_AUDIO_MIME_TYPES))})."
    )


def get_transcriber(source_type: str, **kwargs: Any) -> Transcriber:
    """Factory returning the appropriate `Transcriber` implementation for `source_type`."""
    normalized = source_type.strip().lower()
    if normalized == "audio":
        return GeminiAudioTranscriber(**kwargs)
    if normalized in ("text", "txt"):
        return PlainTextTranscriber(source_type="text")
    if normalized == "pasted":
        return PlainTextTranscriber(source_type="pasted")
    if normalized == "vtt":
        return VttTranscriber()
    if normalized == "srt":
        return SrtTranscriber()
    raise ValueError(f"Unknown transcriber source_type: '{source_type}'")
