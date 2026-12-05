"""Pydantic request and response models for the FastAPI REST API (Phase R1)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from src.schemas import GroundingStats, PriorityLevel, TranscriptSegment

JobStatus = Literal["queued", "running", "done", "failed"]
JobStage = Literal["Transcribing", "Analyzing", "Saving"]


class ErrorResponse(BaseModel):
    """Canonical error response body."""

    code: str
    message: str


class HealthResponse(BaseModel):
    """Health check payload."""

    ok: bool = True
    api_key_configured: bool
    max_audio_mb: int
    version: str


class AuthLoginRequest(BaseModel):
    """JSON body accepted by `POST /api/auth/login`."""

    passcode: str


class AuthStatusResponse(BaseModel):
    """Authentication and deployment mode status (never leaks secrets)."""

    auth_required: bool
    authenticated: bool
    demo_readonly: bool
    deployed_mode: bool = False


class TextJobJsonRequest(BaseModel):
    """JSON body accepted by `POST /api/jobs/text`."""

    text: str
    source_name: str = "pasted_transcript"


class JobCreatedResponse(BaseModel):
    """Response returned when an async processing job is accepted."""

    job_id: str


class JobStatusResponse(BaseModel):
    """Current state of an asynchronous transcription/analysis job."""

    job_id: str
    status: JobStatus
    stage: JobStage | None = None
    meeting_id: int | None = None
    error: ErrorResponse | None = None


class EvidenceSpan(BaseModel):
    """Character slice `[start, end)` inside `transcript.full_text`."""

    start: int = Field(..., ge=0)
    end: int = Field(..., gt=0)


class DecisionResponse(BaseModel):
    """Decision record enriched with server-computed transcript span."""

    text: str
    evidence_quote: str
    grounded: bool
    evidence_span: EvidenceSpan | None = None


class ActionItemResponse(BaseModel):
    """Action item record enriched with server-computed transcript span."""

    task: str
    owner: str | None = None
    deadline_text: str | None = None
    priority: PriorityLevel = "not_stated"
    evidence_quote: str
    grounded: bool
    owner_verified: bool
    owner_cleared: bool = False
    user_edited: bool = False
    evidence_span: EvidenceSpan | None = None


class MeetingAnalysisResponse(BaseModel):
    """Analysis section returned inside `MeetingDetailResponse`."""

    title: str | None = None
    summary: str
    key_points: list[str]
    decisions: list[DecisionResponse]
    action_items: list[ActionItemResponse]
    open_questions: list[str]
    next_meeting: str | None = None
    grounding_stats: GroundingStats


class TranscriptResponse(BaseModel):
    """Transcript section including `full_text` alongside segments."""

    segments: list[TranscriptSegment]
    source_type: str
    source_name: str
    full_text: str


class MeetingSummaryResponse(BaseModel):
    """Lightweight meeting item returned by `GET /api/meetings`."""

    id: int
    title: str
    created_at: str
    source_type: str
    source_name: str
    updated_at: str


class MeetingDetailResponse(BaseModel):
    """Full meeting payload returned by `GET /api/meetings/{id}` and action-item updates."""

    id: int
    title: str
    created_at: str
    source_type: str
    source_name: str
    transcript: TranscriptResponse
    analysis: MeetingAnalysisResponse
    llm_model: str
    transcribe_model: str
    updated_at: str


class ActionItemEditInput(BaseModel):
    """Single item in `PUT /api/meetings/{id}/action-items` replacement payload."""

    source_index: int | None = None
    task: str
    owner: str | None = None
    deadline_text: str | None = None
    priority: PriorityLevel = "not_stated"


class ActionItemsUpdateRequest(BaseModel):
    """Replacement action-items list submitted from the React UI."""

    items: list[ActionItemEditInput]


class DeleteMeetingResponse(BaseModel):
    """Confirmation payload returned by `DELETE /api/meetings/{id}`."""

    deleted: bool = True
    id: int
