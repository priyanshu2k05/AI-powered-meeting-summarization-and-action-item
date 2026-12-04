"""In-memory background job registry with single-active lock and TTL cleanup (Phase R1)."""

from __future__ import annotations

import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from server.errors import ApiError
from server.schemas import ErrorResponse, JobStage, JobStatus, JobStatusResponse
from src.logger import get_logger
from src.pipeline import PipelineError

logger = get_logger(__name__)

DEFAULT_JOB_TTL_SECONDS = 3600.0

JobRunner = Callable[[Callable[[str], None]], int]


@dataclass
class _JobEntry:
    job_id: str
    status: JobStatus
    stage: JobStage | None = None
    meeting_id: int | None = None
    error: ErrorResponse | None = None
    finished_at: float | None = None


def map_pipeline_error(exc: Exception) -> ErrorResponse:
    """Convert `PipelineError` or unexpected exceptions into safe `ErrorResponse`."""
    if not isinstance(exc, PipelineError):
        logger.exception("Background job failed unexpectedly: %s", type(exc).__name__)
        return ErrorResponse(
            code="processing_failed",
            message="Could not finish processing this meeting. Please try again.",
        )

    msg = exc.user_message
    lower = msg.lower()
    if "gemini_api_key" in lower or "api key" in lower:
        code = "missing_api_key"
    elif "empty" in lower or "no readable text" in lower:
        code = "empty_input"
    elif "inline upload limit" in lower or "too large" in lower or "15 mb" in lower:
        code = "file_too_large"
    elif "unsupported audio format" in lower or "unsupported transcript file type" in lower:
        code = "unsupported_file_type"
    elif "internet connection" in lower or "reach the gemini api" in lower:
        code = "network_error"
    elif "429" in lower or "rate limit" in lower or "quota" in lower:
        code = "rate_limited"
    elif "blocked" in lower:
        code = "content_blocked"
    elif "validation" in lower or "json" in lower:
        code = "invalid_llm_output"
    else:
        code = "processing_failed"

    return ErrorResponse(code=code, message=msg)


class JobManager:
    """Coordinates single-job execution and TTL-bounded job status polling."""

    def __init__(self, ttl_seconds: float = DEFAULT_JOB_TTL_SECONDS) -> None:
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._jobs: dict[str, _JobEntry] = {}
        self._active_job_id: str | None = None
        self._upload_reserved: bool = False

    def _prune_expired_locked(self, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        expired_ids = [
            job_id
            for job_id, entry in self._jobs.items()
            if entry.finished_at is not None and (current - entry.finished_at) >= self._ttl_seconds
        ]
        for job_id in expired_ids:
            self._jobs.pop(job_id, None)

    def reserve_slot(self) -> None:
        """Reserve the active processing slot before streaming an upload.

        Raises HTTP 409 if another job or upload is already in progress.
        """
        with self._lock:
            self._prune_expired_locked()
            if self._upload_reserved or self._active_job_id is not None:
                raise ApiError(
                    409,
                    "job_in_progress",
                    "Another meeting is already processing. Wait for it to finish before starting a new one.",
                )
            self._upload_reserved = True

    def release_slot(self) -> None:
        """Release a pre-submit upload reservation if validation fails early."""
        with self._lock:
            self._upload_reserved = False

    def submit(self, runner: JobRunner, *, cleanup_dir: Path | None = None) -> str:
        """Queue and start a background processing job, returning its UUID."""
        job_id = str(uuid.uuid4())
        entry = _JobEntry(job_id=job_id, status="queued", stage=None)

        with self._lock:
            self._prune_expired_locked()
            if self._active_job_id is not None:
                raise ApiError(
                    409,
                    "job_in_progress",
                    "Another meeting is already processing. Wait for it to finish before starting a new one.",
                )
            self._upload_reserved = False
            self._active_job_id = job_id
            self._jobs[job_id] = entry

        thread = threading.Thread(
            target=self._run_job,
            args=(job_id, runner, cleanup_dir),
            daemon=True,
            name=f"meeting-job-{job_id[:8]}",
        )
        thread.start()
        return job_id

    def _run_job(self, job_id: str, runner: JobRunner, cleanup_dir: Path | None) -> None:
        def _on_progress(stage: str) -> None:
            normalized: JobStage | None = (
                stage if stage in ("Transcribing", "Analyzing", "Saving") else None  # type: ignore[assignment]
            )
            with self._lock:
                job = self._jobs.get(job_id)
                if job is not None:
                    job.status = "running"
                    job.stage = normalized

        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.status = "running"

        try:
            meeting_id = runner(_on_progress)
            with self._lock:
                job = self._jobs.get(job_id)
                if job is not None:
                    job.status = "done"
                    job.meeting_id = meeting_id
                    job.finished_at = time.monotonic()
        except Exception as exc:
            error = map_pipeline_error(exc)
            with self._lock:
                job = self._jobs.get(job_id)
                if job is not None:
                    job.status = "failed"
                    job.error = error
                    job.finished_at = time.monotonic()
        finally:
            with self._lock:
                if self._active_job_id == job_id:
                    self._active_job_id = None
            if cleanup_dir is not None:
                shutil.rmtree(cleanup_dir, ignore_errors=True)

    def get_status(self, job_id: str) -> JobStatusResponse:
        """Fetch current status for `job_id`, or raise 404 if unknown/expired."""
        with self._lock:
            self._prune_expired_locked()
            entry = self._jobs.get(job_id)
            if entry is None:
                raise ApiError(404, "job_not_found", "Processing job was not found or has expired.")
            return JobStatusResponse(
                job_id=entry.job_id,
                status=entry.status,
                stage=entry.stage,
                meeting_id=entry.meeting_id,
                error=entry.error,
            )
