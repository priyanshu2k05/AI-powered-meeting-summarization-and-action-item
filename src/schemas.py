"""Pydantic data schemas for transcripts (Phase 2) and extractions (Phase 3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

TranscriptSourceType = Literal["audio", "text", "vtt", "srt", "pasted"]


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
