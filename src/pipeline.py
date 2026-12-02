"""UI-independent meeting processing pipeline service (Phase 4).

Coordinates transcription/parsing, LLM summarization & grounding checks,
temporary upload cleanup, and SQLite persistence.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any, Callable

from src.config import Settings, get_settings
from src.logger import get_logger
from src.schemas import MeetingAnalysis, Transcript
from src.storage import StorageError, save_meeting
from src.summarizer import MeetingSummarizer, SummarizationError
from src.transcriber import (
    SUPPORTED_AUDIO_MIME_TYPES,
    TEXT_EXTENSIONS,
    Transcriber,
    TranscriptionError,
    get_transcriber,
    infer_source_type,
)

logger = get_logger(__name__)

ProgressCallback = Callable[[str], None]


class PipelineError(Exception):
    """Unified user-facing exception raised by the processing pipeline."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


def sanitize_filename(filename: str) -> str:
    """Sanitize a user-supplied filename to safe basename characters only."""
    raw_name = Path(filename or "upload").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name).lstrip(".")
    return cleaned or "upload"


class MeetingPipeline:
    """Orchestrates transcription, summarization, and SQLite storage."""

    def __init__(
        self,
        settings: Settings | None = None,
        db_path: Path | None = None,
        transcriber_factory: Callable[..., Transcriber] = get_transcriber,
        summarizer: MeetingSummarizer | None = None,
    ) -> None:
        self.settings = settings or get_settings(require_api_key=False)
        self.db_path = db_path if db_path is not None else self.settings.db_path
        self._transcriber_factory = transcriber_factory
        self._summarizer = summarizer

    def _get_summarizer(self) -> MeetingSummarizer:
        if self._summarizer is not None:
            return self._summarizer
        return MeetingSummarizer(settings=self.settings)

    def _emit_progress(self, callback: ProgressCallback | None, stage: str) -> None:
        if callback is not None:
            callback(stage)

    def _ensure_api_key(self) -> None:
        try:
            self.settings.require_api_key()
        except ValueError as exc:
            raise PipelineError(str(exc)) from exc

    def process_audio(
        self,
        path: str | Path,
        *,
        source_name: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> int:
        """Transcribe an audio file, summarize it, store in SQLite, and return meeting ID."""
        audio_path = Path(path)
        if not audio_path.exists() or not audio_path.is_file():
            raise PipelineError("Selected audio file could not be found.")
        if audio_path.stat().st_size == 0:
            raise PipelineError("Uploaded audio file is empty.")

        suffix = audio_path.suffix.lower()
        if suffix not in SUPPORTED_AUDIO_MIME_TYPES:
            allowed = ", ".join(sorted(SUPPORTED_AUDIO_MIME_TYPES))
            raise PipelineError(
                f"Unsupported audio format '{suffix or '(none)'}'. Supported: {allowed}"
            )

        self._ensure_api_key()

        try:
            self._emit_progress(on_progress, "Transcribing")
            transcriber = self._transcriber_factory("audio", settings=self.settings)
            transcript = transcriber.transcribe(audio_path)
            if source_name:
                transcript = transcript.model_copy(update={"source_name": sanitize_filename(source_name)})

            return self._analyze_and_save(transcript, on_progress=on_progress)
        except PipelineError:
            raise
        except TranscriptionError as exc:
            raise PipelineError(str(exc)) from exc
        except ValueError as exc:
            raise PipelineError(str(exc)) from exc
        except Exception as exc:
            logger.exception("Unexpected failure in process_audio: %s", type(exc).__name__)
            raise PipelineError("An unexpected error occurred while processing the audio.") from exc

    def process_text(
        self,
        source: str | Path,
        kind: str,
        *,
        source_name: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> int:
        """Parse pasted text or `.txt`/`.vtt`/`.srt` file, analyze with Gemini, and save."""
        normalized_kind = kind.strip().lower()
        if normalized_kind == "txt":
            normalized_kind = "text"
        if normalized_kind not in {"pasted", "text", "vtt", "srt"}:
            raise PipelineError(f"Unsupported text input kind: '{kind}'.")

        if normalized_kind == "pasted" and not isinstance(source, Path):
            if not str(source).strip():
                raise PipelineError("Transcript text is empty. Please paste meeting text first.")
        else:
            file_path = Path(source)
            if not file_path.exists() or not file_path.is_file():
                raise PipelineError("Uploaded transcript file could not be found.")
            if file_path.stat().st_size == 0:
                raise PipelineError("Uploaded transcript file is empty.")
            if file_path.suffix.lower() not in TEXT_EXTENSIONS:
                raise PipelineError(
                    f"Unsupported transcript file type '{file_path.suffix}'. Supported: .txt, .vtt, .srt"
                )

        # Reject empty/unparseable text before requiring or calling the API.
        try:
            self._emit_progress(on_progress, "Transcribing")
            transcriber = self._transcriber_factory(normalized_kind)
            transcript = transcriber.transcribe(source)
            if source_name:
                transcript = transcript.model_copy(update={"source_name": sanitize_filename(source_name)})
        except TranscriptionError as exc:
            raise PipelineError(str(exc)) from exc
        except ValueError as exc:
            raise PipelineError(str(exc)) from exc

        if not transcript.full_text.strip():
            raise PipelineError("Transcript contains no readable text.")

        self._ensure_api_key()
        return self._analyze_and_save(transcript, on_progress=on_progress)

    def process_uploaded_bytes(
        self,
        data: bytes,
        filename: str,
        *,
        on_progress: ProgressCallback | None = None,
    ) -> int:
        """Write uploaded bytes to a private temp directory, process, and always delete temp file."""
        if not data:
            raise PipelineError("Uploaded file is empty.")

        safe_name = sanitize_filename(filename)
        suffix = Path(safe_name).suffix.lower()
        try:
            source_type = infer_source_type(Path(f"upload{suffix}"))
        except TranscriptionError as exc:
            raise PipelineError(str(exc)) from exc

        # Never use the user-supplied filename in the temp filesystem path.
        with tempfile.TemporaryDirectory(prefix="meeting_upload_") as tmp_dir:
            temp_path = Path(tmp_dir) / f"upload{suffix}"
            temp_path.write_bytes(data)
            if source_type == "audio":
                return self.process_audio(
                    temp_path,
                    source_name=safe_name,
                    on_progress=on_progress,
                )
            return self.process_text(
                temp_path,
                kind=source_type,
                source_name=safe_name,
                on_progress=on_progress,
            )

    def _analyze_and_save(
        self,
        transcript: Transcript,
        *,
        on_progress: ProgressCallback | None = None,
    ) -> int:
        try:
            self._emit_progress(on_progress, "Analyzing")
            analysis: MeetingAnalysis = self._get_summarizer().summarize(transcript)

            self._emit_progress(on_progress, "Saving")
            transcribe_label = (
                self.settings.transcribe_model
                if transcript.source_type == "audio"
                else f"offline-{transcript.source_type}"
            )
            return save_meeting(
                transcript=transcript,
                analysis=analysis,
                llm_model=self.settings.llm_model,
                transcribe_model=transcribe_label,
                title=analysis.title or transcript.source_name,
                db_path=self.db_path,
            )
        except PipelineError:
            raise
        except (TranscriptionError, SummarizationError, StorageError) as exc:
            raise PipelineError(str(exc)) from exc
        except ValueError as exc:
            raise PipelineError(str(exc)) from exc
        except Exception as exc:
            logger.exception("Unexpected failure in pipeline: %s", type(exc).__name__)
            raise PipelineError("An unexpected error occurred while processing the meeting.") from exc


def process_audio(
    path: str | Path,
    *,
    on_progress: ProgressCallback | None = None,
    settings: Settings | None = None,
    db_path: Path | None = None,
) -> int:
    """Convenience function to process an audio file using `MeetingPipeline`."""
    return MeetingPipeline(settings=settings, db_path=db_path).process_audio(
        path, on_progress=on_progress
    )


def process_text(
    source: str | Path,
    kind: str,
    *,
    on_progress: ProgressCallback | None = None,
    settings: Settings | None = None,
    db_path: Path | None = None,
) -> int:
    """Convenience function to process pasted text or `.txt`/`.vtt`/`.srt` via `MeetingPipeline`."""
    return MeetingPipeline(settings=settings, db_path=db_path).process_text(
        source, kind, on_progress=on_progress
    )
