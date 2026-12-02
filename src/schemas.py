"""Pydantic data schemas for transcripts (Phase 2) and meeting analyses (Phase 3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

TranscriptSourceType = Literal["audio", "text", "vtt", "srt", "pasted"]
PriorityLevel = Literal["high", "medium", "low", "not_stated"]


def _clean_optional_str(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned or cleaned.lower() in {"null", "none", "n/a"}:
        return None
    return cleaned


class TranscriptSegment(BaseModel):
    """Single segment of a meeting transcript with optional timestamps and speaker."""

    start: float | None = Field(default=None, ge=0.0, description="Start time in seconds.")
    end: float | None = Field(default=None, ge=0.0, description="End time in seconds.")
    speaker: str | None = Field(default=None, description="Optional speaker label if present.")
    text: str = Field(..., description="Non-empty spoken text for this segment.")

    @field_validator("speaker", mode="before")
    @classmethod
    def _clean_speaker(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("text")
    @classmethod
    def _validate_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("TranscriptSegment.text cannot be empty.")
        return cleaned

    @model_validator(mode="after")
    def _validate_time_order(self) -> "TranscriptSegment":
        if self.start is not None and self.end is not None and self.end < self.start:
            raise ValueError(
                f"Segment end time ({self.end}) cannot be earlier than start time ({self.start})."
            )
        return self


class Transcript(BaseModel):
    """Normalized transcript produced from audio or text/subtitle inputs."""

    segments: list[TranscriptSegment]
    source_type: TranscriptSourceType
    source_name: str = Field(..., min_length=1)

    @field_validator("source_name")
    @classmethod
    def _clean_source_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("source_name cannot be empty.")
        return cleaned

    @model_validator(mode="after")
    def _validate_non_empty_transcript(self) -> "Transcript":
        if not self.segments:
            raise ValueError("Transcript must contain at least one non-empty segment.")
        if not self.full_text.strip():
            raise ValueError("Transcript full_text cannot be empty.")
        return self

    @property
    def full_text(self) -> str:
        """Join all segments into a clean plain-text transcript."""
        lines: list[str] = []
        for seg in self.segments:
            if seg.speaker:
                lines.append(f"{seg.speaker}: {seg.text}")
            else:
                lines.append(seg.text)
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# LLM-facing raw schemas (NO code-set grounding/verification fields)
# ---------------------------------------------------------------------------


class RawActionItem(BaseModel):
    """Action item structure requested directly from the LLM."""

    task: str = Field(..., min_length=1)
    owner: str | None = Field(default=None)
    deadline_text: str | None = Field(default=None)
    priority: PriorityLevel = Field(default="not_stated")
    evidence_quote: str = Field(..., min_length=1)

    @field_validator("task", "evidence_quote")
    @classmethod
    def _require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("owner", "deadline_text", mode="before")
    @classmethod
    def _clean_opt(cls, value: str | None) -> str | None:
        return _clean_optional_str(value)


class RawDecision(BaseModel):
    """Decision structure requested directly from the LLM."""

    text: str = Field(..., min_length=1)
    evidence_quote: str = Field(..., min_length=1)

    @field_validator("text", "evidence_quote")
    @classmethod
    def _require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class RawMeetingAnalysis(BaseModel):
    """Full LLM extraction schema before deterministic code-side grounding checks."""

    title: str | None = Field(default=None)
    summary: str = Field(..., min_length=1)
    key_points: list[str] = Field(default_factory=list)
    decisions: list[RawDecision] = Field(default_factory=list)
    action_items: list[RawActionItem] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    next_meeting: str | None = Field(default=None)

    @field_validator("summary")
    @classmethod
    def _require_summary(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("summary cannot be empty.")
        return cleaned

    @field_validator("title", "next_meeting", mode="before")
    @classmethod
    def _clean_opt(cls, value: str | None) -> str | None:
        return _clean_optional_str(value)

    @field_validator("key_points", "open_questions", mode="before")
    @classmethod
    def _clean_str_list(cls, value: list[str] | None) -> list[str]:
        if not value:
            return []
        return [str(item).strip() for item in value if str(item).strip()]


class RawSummarySynthesis(BaseModel):
    """Schema used for the single merge-summary call when combining chunked transcripts."""

    title: str | None = Field(default=None)
    summary: str = Field(..., min_length=1)
    key_points: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    next_meeting: str | None = Field(default=None)

    @field_validator("summary")
    @classmethod
    def _require_summary(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("summary cannot be empty.")
        return cleaned

    @field_validator("title", "next_meeting", mode="before")
    @classmethod
    def _clean_opt(cls, value: str | None) -> str | None:
        return _clean_optional_str(value)

    @field_validator("key_points", "open_questions", mode="before")
    @classmethod
    def _clean_str_list(cls, value: list[str] | None) -> list[str]:
        if not value:
            return []
        return [str(item).strip() for item in value if str(item).strip()]


# ---------------------------------------------------------------------------
# Final verified schemas (with code-set grounding and owner verification flags)
# ---------------------------------------------------------------------------


class ActionItem(BaseModel):
    """Verified action item with deterministic grounding and owner flags."""

    task: str
    owner: str | None = None
    deadline_text: str | None = None
    priority: PriorityLevel = "not_stated"
    evidence_quote: str
    grounded: bool
    owner_verified: bool
    owner_cleared: bool = False
    user_edited: bool = False


class Decision(BaseModel):
    """Verified decision with deterministic grounding flag."""

    text: str
    evidence_quote: str
    grounded: bool


class GroundingStats(BaseModel):
    """Counts of deterministically grounded/ungrounded items and owner checks."""

    decisions_grounded: int = 0
    decisions_ungrounded: int = 0
    action_items_grounded: int = 0
    action_items_ungrounded: int = 0
    owners_verified: int = 0
    owners_cleared: int = 0

    @property
    def total_grounded(self) -> int:
        return self.decisions_grounded + self.action_items_grounded

    @property
    def total_ungrounded(self) -> int:
        return self.decisions_ungrounded + self.action_items_ungrounded


class MeetingAnalysis(BaseModel):
    """Final verified meeting analysis returned by `MeetingSummarizer`."""

    title: str | None = None
    summary: str
    key_points: list[str] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    next_meeting: str | None = None
    grounding_stats: GroundingStats = Field(default_factory=GroundingStats)
