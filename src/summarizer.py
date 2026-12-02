"""LLM meeting summarization, action-item extraction, grounding checks, and chunking (Phase 3)."""

from __future__ import annotations

import difflib
import json
import re
import time
from typing import Any, Callable, TypeVar

import httpcore2
import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from src.config import DEFAULT_GEMINI_MODEL, Settings, get_settings
from src.logger import get_logger
from src.prompts import (
    CHUNK_MERGE_PROMPT_TEMPLATE,
    CHUNK_MERGE_SYSTEM_INSTRUCTION,
    EXTRACTION_PROMPT_TEMPLATE,
    RETRY_VALIDATION_FEEDBACK_TEMPLATE,
    SUMMARIZATION_SYSTEM_INSTRUCTION,
)
from src.schemas import (
    ActionItem,
    Decision,
    GroundingStats,
    MeetingAnalysis,
    RawActionItem,
    RawDecision,
    RawMeetingAnalysis,
    RawSummarySynthesis,
    Transcript,
)
from src.transcriber import PlainTextTranscriber, TranscriptionError

logger = get_logger(__name__)

# Fuzzy matching threshold for quote grounding over a sliding word window.
# Case, punctuation, and whitespace are normalized first; 0.9 tolerates minor
# transcription punctuation/contraction drift without accepting fabricated quotes.
FUZZY_GROUNDING_THRESHOLD = 0.90

# Similarity threshold for deterministic deduplication across chunk overlaps.
DEDUPE_SIMILARITY_THRESHOLD = 0.85

DEFAULT_TEMPERATURE = 0.1
DEFAULT_TIMEOUT_MS = 120_000
DEFAULT_MAX_RETRIES = 3

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class SummarizationError(Exception):
    """User-facing error raised when summarization or JSON validation fails."""


def normalize_for_matching(text: str) -> str:
    """Normalize text by lowercasing, replacing punctuation with spaces, and collapsing whitespace."""
    no_punct = re.sub(r"[^\w\s]", " ", text.lower())
    return " ".join(no_punct.split())


def is_quote_grounded(
    evidence_quote: str,
    transcript_text: str,
    threshold: float = FUZZY_GROUNDING_THRESHOLD,
) -> bool:
    """Return True if `evidence_quote` appears verbatim or fuzzily (>= threshold) in transcript.

    Checks exact normalized substring first, then a sliding word window of size
    `n-1 .. n+1` using `difflib.SequenceMatcher`.
    """
    quote_norm = normalize_for_matching(evidence_quote)
    transcript_norm = normalize_for_matching(transcript_text)
    if not quote_norm or not transcript_norm:
        return False

    if quote_norm in transcript_norm:
        return True

    q_words = quote_norm.split()
    t_words = transcript_norm.split()
    n = len(q_words)
    if len(t_words) <= n:
        return difflib.SequenceMatcher(None, quote_norm, transcript_norm).ratio() >= threshold

    min_win = max(1, n - 1)
    max_win = min(len(t_words), n + 1)
    for win_size in range(min_win, max_win + 1):
        for idx in range(0, len(t_words) - win_size + 1):
            window = " ".join(t_words[idx : idx + win_size])
            if difflib.SequenceMatcher(None, quote_norm, window).ratio() >= threshold:
                return True
    return False


def verify_owner_in_transcript(
    owner: str | None,
    transcript_text: str,
) -> tuple[str | None, bool]:
    """Verify that `owner` appears in `transcript_text` (case-insensitive).

    If `owner` is provided by the LLM but does not appear in the transcript,
    clear it to `None` and log a warning without logging transcript text.
    """
    if owner is None or not owner.strip():
        return None, False

    cleaned_owner = owner.strip()
    pattern = rf"(?<!\w){re.escape(cleaned_owner.lower())}(?!\w)"
    if re.search(pattern, transcript_text.lower()):
        return cleaned_owner, True

    logger.warning("Owner cleared by verification check: name not found in transcript.")
    return None, False


def _ground_raw_analysis(raw: RawMeetingAnalysis, transcript_text: str) -> MeetingAnalysis:
    """Convert raw LLM output to verified `MeetingAnalysis` using deterministic checks."""
    decisions: list[Decision] = []
    for d in raw.decisions:
        grounded = is_quote_grounded(d.evidence_quote, transcript_text)
        decisions.append(Decision(text=d.text, evidence_quote=d.evidence_quote, grounded=grounded))

    action_items: list[ActionItem] = []
    owners_verified = 0
    owners_cleared = 0
    for item in raw.action_items:
        grounded = is_quote_grounded(item.evidence_quote, transcript_text)
        verified_owner, owner_ok = verify_owner_in_transcript(item.owner, transcript_text)
        was_cleared = False
        if item.owner is not None:
            if owner_ok:
                owners_verified += 1
            else:
                owners_cleared += 1
                was_cleared = True
        action_items.append(
            ActionItem(
                task=item.task,
                owner=verified_owner,
                deadline_text=item.deadline_text,
                priority=item.priority,
                evidence_quote=item.evidence_quote,
                grounded=grounded,
                owner_verified=owner_ok,
                owner_cleared=was_cleared,
            )
        )

    stats = _compute_grounding_stats(decisions, action_items, owners_verified, owners_cleared)
    return MeetingAnalysis(
        title=raw.title,
        summary=raw.summary,
        key_points=raw.key_points,
        decisions=decisions,
        action_items=action_items,
        open_questions=raw.open_questions,
        next_meeting=raw.next_meeting,
        grounding_stats=stats,
    )


def _compute_grounding_stats(
    decisions: list[Decision],
    action_items: list[ActionItem],
    owners_verified: int,
    owners_cleared: int,
) -> GroundingStats:
    decisions_grounded = sum(1 for d in decisions if d.grounded)
    action_items_grounded = sum(1 for a in action_items if a.grounded)
    return GroundingStats(
        decisions_grounded=decisions_grounded,
        decisions_ungrounded=len(decisions) - decisions_grounded,
        action_items_grounded=action_items_grounded,
        action_items_ungrounded=len(action_items) - action_items_grounded,
        owners_verified=owners_verified,
        owners_cleared=owners_cleared,
    )


def _split_oversized_line(line: str, limit: int) -> list[str]:
    """Split a single long line on word boundaries so each piece fits within `limit`."""
    if len(line) <= limit:
        return [line]
    words = line.split()
    pieces: list[str] = []
    current: list[str] = []
    current_len = 0
    for word in words:
        if len(word) > limit:
            if current:
                pieces.append(" ".join(current))
                current = []
                current_len = 0
            for i in range(0, len(word), limit):
                pieces.append(word[i : i + limit])
            continue
        added = len(word) if not current else len(word) + 1
        if current_len + added > limit:
            pieces.append(" ".join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += added
    if current:
        pieces.append(" ".join(current))
    return pieces


def chunk_transcript(
    transcript: Transcript,
    chunk_char_limit: int,
    overlap_segments: int = 1,
) -> list[str]:
    """Split a transcript into segment-aligned text chunks with small overlap."""
    full_text = transcript.full_text.strip()
    if len(full_text) <= chunk_char_limit:
        return [full_text]

    lines: list[str] = []
    for seg in transcript.segments:
        formatted = f"{seg.speaker}: {seg.text}" if seg.speaker else seg.text
        lines.extend(_split_oversized_line(formatted, chunk_char_limit))

    chunks: list[str] = []
    idx = 0
    while idx < len(lines):
        current_lines: list[str] = []
        current_chars = 0
        start_idx = idx
        while idx < len(lines):
            line = lines[idx]
            added = len(line) if not current_lines else len(line) + 1
            if current_lines and current_chars + added > chunk_char_limit:
                break
            current_lines.append(line)
            current_chars += added
            idx += 1

        chunks.append("\n".join(current_lines))
        if idx >= len(lines):
            break

        # Step back by `overlap_segments` while guaranteeing forward progress.
        if overlap_segments > 0:
            candidate_next = max(start_idx + 1, idx - overlap_segments)
            idx = candidate_next

    return chunks


def _are_similar(a: str, b: str, threshold: float = DEDUPE_SIMILARITY_THRESHOLD) -> bool:
    norm_a = normalize_for_matching(a)
    norm_b = normalize_for_matching(b)
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True
    return difflib.SequenceMatcher(None, norm_a, norm_b).ratio() >= threshold


def _dedupe_strings(items: list[str]) -> list[str]:
    unique: list[str] = []
    for item in items:
        if not any(_are_similar(item, existing) for existing in unique):
            unique.append(item)
    return unique


def _dedupe_decisions(decisions: list[Decision]) -> list[Decision]:
    unique: list[Decision] = []
    for item in decisions:
        match_idx = next(
            (i for i, existing in enumerate(unique) if _are_similar(item.text, existing.text)),
            None,
        )
        if match_idx is None:
            unique.append(item)
        elif item.grounded and not unique[match_idx].grounded:
            unique[match_idx] = item
    return unique


def _action_item_score(item: ActionItem) -> tuple[bool, bool, bool]:
    return (item.grounded, item.owner_verified, item.deadline_text is not None)


def _dedupe_action_items(items: list[ActionItem]) -> list[ActionItem]:
    unique: list[ActionItem] = []
    for item in items:
        match_idx = next(
            (i for i, existing in enumerate(unique) if _are_similar(item.task, existing.task)),
            None,
        )
        if match_idx is None:
            unique.append(item)
        elif _action_item_score(item) > _action_item_score(unique[match_idx]):
            unique[match_idx] = item
    return unique


class MeetingSummarizer:
    """Extracts structured meeting summaries, decisions, and action items via Gemini."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
        temperature: float = DEFAULT_TEMPERATURE,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings(require_api_key=False)
        self._client = client
        self.temperature = temperature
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

    def summarize(self, transcript: Transcript | str) -> MeetingAnalysis:
        """Analyze a `Transcript` (or raw text string) and return verified `MeetingAnalysis`."""
        normalized = self._coerce_transcript(transcript)
        full_text = normalized.full_text
        if not full_text.strip():
            raise SummarizationError("Transcript text cannot be empty.")

        chunks = chunk_transcript(normalized, chunk_char_limit=self.settings.chunk_char_limit)
        model_name = self.settings.llm_model or DEFAULT_GEMINI_MODEL

        logger.info(
            "Starting meeting summarization: source=%s chars=%d chunks=%d model=%s",
            normalized.source_name,
            len(full_text),
            len(chunks),
            model_name,
        )

        if len(chunks) == 1:
            raw = self._extract_chunk(chunks[0], model_name=model_name)
            analysis = _ground_raw_analysis(raw, full_text)
        else:
            analysis = self._summarize_chunked(chunks, full_text, model_name=model_name)

        logger.info(
            "Completed meeting summarization: decisions=%d action_items=%d grounded=%d ungrounded=%d",
            len(analysis.decisions),
            len(analysis.action_items),
            analysis.grounding_stats.total_grounded,
            analysis.grounding_stats.total_ungrounded,
        )
        return analysis

    @staticmethod
    def _coerce_transcript(transcript: Transcript | str) -> Transcript:
        if isinstance(transcript, Transcript):
            if not transcript.full_text.strip():
                raise SummarizationError("Transcript text cannot be empty.")
            return transcript
        raw_str = str(transcript)
        if not raw_str.strip():
            raise SummarizationError("Transcript text cannot be empty.")
        try:
            return PlainTextTranscriber(source_type="pasted").transcribe(raw_str)
        except TranscriptionError as exc:
            raise SummarizationError(str(exc)) from exc

    def _extract_chunk(self, chunk_text: str, model_name: str) -> RawMeetingAnalysis:
        base_prompt = EXTRACTION_PROMPT_TEMPLATE.format(transcript_text=chunk_text)
        return self._call_with_validation_retry(
            model_name=model_name,
            system_instruction=SUMMARIZATION_SYSTEM_INSTRUCTION,
            base_prompt=base_prompt,
            schema_cls=RawMeetingAnalysis,
        )

    def _summarize_chunked(
        self,
        chunks: list[str],
        full_text: str,
        model_name: str,
    ) -> MeetingAnalysis:
        chunk_analyses: list[MeetingAnalysis] = []
        chunk_summaries: list[str] = []
        all_key_points: list[str] = []
        all_decisions: list[Decision] = []
        all_action_items: list[ActionItem] = []
        all_questions: list[str] = []
        candidate_title: str | None = None
        candidate_next_meeting: str | None = None

        for idx, chunk_text in enumerate(chunks, start=1):
            raw_chunk = self._extract_chunk(chunk_text, model_name=model_name)
            grounded_chunk = _ground_raw_analysis(raw_chunk, full_text)
            chunk_analyses.append(grounded_chunk)
            chunk_summaries.append(f"Chunk {idx}: {grounded_chunk.summary}")
            all_key_points.extend(grounded_chunk.key_points)
            all_decisions.extend(grounded_chunk.decisions)
            all_action_items.extend(grounded_chunk.action_items)
            all_questions.extend(grounded_chunk.open_questions)
            if not candidate_title and grounded_chunk.title:
                candidate_title = grounded_chunk.title
            if grounded_chunk.next_meeting:
                candidate_next_meeting = grounded_chunk.next_meeting

        # ONE extra call over the sequential chunk summaries to synthesize the final summary.
        merge_prompt = CHUNK_MERGE_PROMPT_TEMPLATE.format(
            chunk_summaries_text="\n\n".join(chunk_summaries)
        )
        merged = self._call_with_validation_retry(
            model_name=model_name,
            system_instruction=CHUNK_MERGE_SYSTEM_INSTRUCTION,
            base_prompt=merge_prompt,
            schema_cls=RawSummarySynthesis,
        )

        deduped_decisions = _dedupe_decisions(all_decisions)
        deduped_actions = _dedupe_action_items(all_action_items)
        owners_verified = sum(1 for item in deduped_actions if item.owner_verified)
        # Recompute cleared count conservatively from chunks when item kept without verified owner.
        owners_cleared = sum(c.grounding_stats.owners_cleared for c in chunk_analyses)
        stats = _compute_grounding_stats(
            deduped_decisions,
            deduped_actions,
            owners_verified=owners_verified,
            owners_cleared=owners_cleared,
        )

        return MeetingAnalysis(
            title=merged.title or candidate_title,
            summary=merged.summary,
            key_points=_dedupe_strings(merged.key_points or all_key_points),
            decisions=deduped_decisions,
            action_items=deduped_actions,
            open_questions=_dedupe_strings(merged.open_questions or all_questions),
            next_meeting=merged.next_meeting or candidate_next_meeting,
            grounding_stats=stats,
        )

    def _call_with_validation_retry(
        self,
        model_name: str,
        system_instruction: str,
        base_prompt: str,
        schema_cls: type[SchemaT],
    ) -> SchemaT:
        prompt = base_prompt
        last_validation_error: Exception | None = None

        for val_attempt in range(1, self.max_retries + 1):
            response = self._call_api_with_backoff(
                model_name=model_name,
                system_instruction=system_instruction,
                prompt=prompt,
                schema_cls=schema_cls,
            )
            try:
                return self._parse_response(response, schema_cls)
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_validation_error = exc
                logger.warning(
                    "LLM output validation failed on attempt %d/%d: %s",
                    val_attempt,
                    self.max_retries,
                    type(exc).__name__,
                )
                if val_attempt == self.max_retries:
                    break
                prompt = base_prompt + RETRY_VALIDATION_FEEDBACK_TEMPLATE.format(
                    validation_error=str(exc)
                )

        raise SummarizationError(
            f"Model output failed JSON schema validation after {self.max_retries} attempts: "
            f"{last_validation_error}"
        ) from last_validation_error

    def _call_api_with_backoff(
        self,
        model_name: str,
        system_instruction: str,
        prompt: str,
        schema_cls: type[BaseModel],
    ) -> Any:
        client = self._get_client()
        config = genai_types.GenerateContentConfig(
            temperature=self.temperature,
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=schema_cls,
        )

        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
            except genai_errors.APIError as exc:
                last_error = exc
                status_code = getattr(exc, "code", None)
                is_retryable = status_code == 429 or (
                    isinstance(status_code, int) and 500 <= status_code < 600
                )
                logger.warning(
                    "Gemini APIError during summarization attempt %d/%d (code=%s, retryable=%s)",
                    attempt,
                    self.max_retries,
                    status_code,
                    is_retryable,
                )
                if not is_retryable or attempt == self.max_retries:
                    raise SummarizationError(self._format_api_error(status_code)) from exc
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
                    "Network/timeout error during summarization attempt %d/%d: %s",
                    attempt,
                    self.max_retries,
                    type(exc).__name__,
                )
                if attempt == self.max_retries:
                    raise SummarizationError(
                        "Could not reach the Gemini API. Check your internet connection."
                    ) from exc
                self._sleep(float(2 ** (attempt - 1)))
            except Exception as exc:
                raise SummarizationError(
                    f"Unexpected summarization error ({type(exc).__name__})."
                ) from exc

        raise SummarizationError("Gemini API call failed without a response.") from last_error

    @staticmethod
    def _parse_response(response: Any, schema_cls: type[SchemaT]) -> SchemaT:
        prompt_feedback = getattr(response, "prompt_feedback", None)
        block_reason = getattr(prompt_feedback, "block_reason", None)
        if block_reason:
            raise SummarizationError(
                f"Gemini blocked the summarization request ({block_reason})."
            )

        parsed = getattr(response, "parsed", None)
        if parsed is not None:
            if isinstance(parsed, schema_cls):
                return parsed
            if isinstance(parsed, BaseModel):
                return schema_cls.model_validate(parsed.model_dump())
            if isinstance(parsed, dict):
                return schema_cls.model_validate(parsed)

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise ValueError("Gemini returned an empty response.")

        data = json.loads(raw_text)
        return schema_cls.model_validate(data)

    @staticmethod
    def _format_api_error(status_code: int | None) -> str:
        if status_code == 429:
            return "Gemini API rate limit / quota exceeded (HTTP 429). Please wait and retry."
        if isinstance(status_code, int) and 500 <= status_code < 600:
            return f"Gemini API server error (HTTP {status_code}). Please retry shortly."
        if status_code in (401, 403):
            return "Gemini API authentication failed. Please check GEMINI_API_KEY in `.env`."
        if status_code == 400:
            return "Gemini API rejected the summarization request (HTTP 400)."
        return f"Gemini API request failed (HTTP {status_code or 'unknown'})."
