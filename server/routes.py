"""FastAPI endpoint definitions wrapping `src/` services (Phase R1)."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, File, Query, Request, Response, UploadFile, status
from starlette.datastructures import UploadFile as StarletteUploadFile

from server.errors import ApiError
from server.evidence import find_evidence_span
from server.jobs import JobManager
from server.schemas import (
    ActionItemResponse,
    ActionItemsUpdateRequest,
    DecisionResponse,
    DeleteMeetingResponse,
    HealthResponse,
    JobCreatedResponse,
    JobStatusResponse,
    MeetingAnalysisResponse,
    MeetingDetailResponse,
    MeetingSummaryResponse,
    TextJobJsonRequest,
    TranscriptResponse,
)
from src.config import Settings, get_settings
from src.exporter import to_json, to_markdown, to_pdf_bytes
from src.pipeline import MeetingPipeline, sanitize_filename
from src.schemas import ActionItem, MeetingAnalysis
from src.storage import (
    MeetingRecord,
    StorageError,
    apply_action_item_edits,
    delete_meeting,
    get_meeting,
    list_meetings,
    update_analysis,
)
from src.transcriber import (
    DEFAULT_MAX_AUDIO_BYTES,
    SUPPORTED_AUDIO_MIME_TYPES,
    TEXT_EXTENSIONS,
)

API_VERSION = "2.0.0-dev"
_UPLOAD_CHUNK_BYTES = 64 * 1024
_MAX_TEXT_UPLOAD_BYTES = 10 * 1024 * 1024

PipelineFactory = Callable[[Settings, Path], MeetingPipeline]

router = APIRouter(prefix="/api")


def _resolve_settings(request: Request) -> Settings:
    override: Settings | None = getattr(request.app.state, "settings", None)
    if override is not None:
        return override
    return get_settings(require_api_key=False)


def _resolve_db_path(request: Request, settings: Settings) -> Path:
    override: Path | None = getattr(request.app.state, "db_path", None)
    return override if override is not None else settings.db_path


def _create_pipeline(request: Request, settings: Settings, db_path: Path) -> MeetingPipeline:
    factory: PipelineFactory | None = getattr(request.app.state, "pipeline_factory", None)
    if factory is not None:
        return factory(settings, db_path)
    return MeetingPipeline(settings=settings, db_path=db_path)


def _get_job_manager(request: Request) -> JobManager:
    return request.app.state.job_manager


def _require_configured_api_key(settings: Settings) -> None:
    if not settings.gemini_api_key:
        raise ApiError(
            400,
            "missing_api_key",
            "GEMINI_API_KEY is missing. Set it in your local `.env` file and restart the server.",
        )


def _serialize_meeting_detail(record: MeetingRecord) -> MeetingDetailResponse:
    full_text = record.transcript.full_text
    decisions = [
        DecisionResponse(
            text=d.text,
            evidence_quote=d.evidence_quote,
            grounded=d.grounded,
            evidence_span=find_evidence_span(
                d.evidence_quote,
                full_text,
                grounded=d.grounded,
            ),
        )
        for d in record.analysis.decisions
    ]
    action_items = [
        ActionItemResponse(
            task=item.task,
            owner=item.owner,
            deadline_text=item.deadline_text,
            priority=item.priority,
            evidence_quote=item.evidence_quote,
            grounded=item.grounded,
            owner_verified=item.owner_verified,
            owner_cleared=item.owner_cleared,
            user_edited=item.user_edited,
            evidence_span=find_evidence_span(
                item.evidence_quote,
                full_text,
                grounded=item.grounded,
            ),
        )
        for item in record.analysis.action_items
    ]
    return MeetingDetailResponse(
        id=record.id,
        title=record.title,
        created_at=record.created_at,
        source_type=record.source_type,
        source_name=record.source_name,
        transcript=TranscriptResponse(
            segments=record.transcript.segments,
            source_type=record.transcript.source_type,
            source_name=record.transcript.source_name,
            full_text=full_text,
        ),
        analysis=MeetingAnalysisResponse(
            title=record.analysis.title,
            summary=record.analysis.summary,
            key_points=record.analysis.key_points,
            decisions=decisions,
            action_items=action_items,
            open_questions=record.analysis.open_questions,
            next_meeting=record.analysis.next_meeting,
            grounding_stats=record.analysis.grounding_stats,
        ),
        llm_model=record.llm_model,
        transcribe_model=record.transcribe_model,
        updated_at=record.updated_at,
    )


def _load_meeting_or_error(meeting_id: int, db_path: Path) -> MeetingRecord:
    try:
        return get_meeting(meeting_id, db_path=db_path)
    except StorageError as exc:
        msg = str(exc)
        if "was not found" in msg.lower():
            raise ApiError(404, "meeting_not_found", f"Meeting #{meeting_id} was not found.") from exc
        if "corrupted" in msg.lower():
            raise ApiError(
                500,
                "corrupted_record",
                f"Meeting #{meeting_id} could not be loaded because its saved record is invalid.",
            ) from exc
        raise ApiError(500, "storage_error", "Could not read meeting from local database.") from exc


async def _stream_upload_to_temp(
    upload: UploadFile | StarletteUploadFile,
    *,
    suffix: str,
    max_bytes: int,
    too_large_message: str,
    empty_message: str,
) -> tuple[Path, Path]:
    """Stream upload chunks to a private temp directory while enforcing byte cap."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="meeting_api_upload_"))
    dest_path = tmp_dir / f"upload{suffix}"
    total_bytes = 0
    try:
        with dest_path.open("wb") as out:
            while True:
                chunk = await upload.read(_UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise ApiError(413, "file_too_large", too_large_message)
                out.write(chunk)
        if total_bytes == 0:
            raise ApiError(400, "empty_input", empty_message)
        return tmp_dir, dest_path
    except BaseException:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    finally:
        await upload.close()


def _apply_replacement_items(
    existing_analysis: MeetingAnalysis,
    payload: ActionItemsUpdateRequest,
) -> MeetingAnalysis:
    """Validate replacement list and reuse `apply_action_item_edits` without forging grounding."""
    existing_count = len(existing_analysis.action_items)
    seen_indices: set[int] = set()
    by_source_index: dict[int, dict[str, object]] = {}
    ordered_specs: list[tuple[str, int]] = []
    new_items: list[dict[str, object]] = []

    for item in payload.items:
        clean_task = item.task.strip()
        if not clean_task:
            raise ApiError(400, "invalid_request", "Action item task cannot be empty.")

        row_dict: dict[str, object] = {
            "task": clean_task,
            "owner": item.owner,
            "deadline_text": item.deadline_text,
            "priority": item.priority,
            "delete": False,
        }

        if item.source_index is None:
            new_idx = len(new_items)
            new_items.append(row_dict)
            ordered_specs.append(("new", new_idx))
        else:
            if item.source_index < 0 or item.source_index >= existing_count:
                raise ApiError(
                    400,
                    "invalid_request",
                    f"Invalid action item index: {item.source_index}.",
                )
            if item.source_index in seen_indices:
                raise ApiError(
                    400,
                    "invalid_request",
                    f"Duplicate action item index: {item.source_index}.",
                )
            seen_indices.add(item.source_index)
            by_source_index[item.source_index] = row_dict
            ordered_specs.append(("existing", item.source_index))

    edited_rows: list[dict[str, object]] = [
        by_source_index[i] if i in by_source_index else {"delete": True}
        for i in range(existing_count)
    ]

    try:
        first_new = new_items[0] if new_items else None
        updated = apply_action_item_edits(existing_analysis, edited_rows, new_item=first_new)
        for extra_new in new_items[1:]:
            noop_rows: list[dict[str, object]] = [
                {
                    "task": current.task,
                    "owner": current.owner,
                    "deadline_text": current.deadline_text,
                    "priority": current.priority,
                    "delete": False,
                }
                for current in updated.action_items
            ]
            updated = apply_action_item_edits(updated, noop_rows, new_item=extra_new)
    except StorageError as exc:
        raise ApiError(400, "invalid_request", str(exc)) from exc

    kept_sorted = sorted(seen_indices)
    kept_count = len(kept_sorted)
    existing_result_map: dict[int, ActionItem] = {
        src_idx: updated.action_items[pos]
        for pos, src_idx in enumerate(kept_sorted)
    }
    new_result_list = updated.action_items[kept_count:]

    reordered_items: list[ActionItem] = [
        existing_result_map[idx] if kind == "existing" else new_result_list[idx]
        for kind, idx in ordered_specs
    ]
    return updated.model_copy(update={"action_items": reordered_items})


@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request) -> HealthResponse:
    settings = _resolve_settings(request)
    return HealthResponse(
        ok=True,
        api_key_configured=bool(settings.gemini_api_key),
        max_audio_mb=DEFAULT_MAX_AUDIO_BYTES // (1024 * 1024),
        version=API_VERSION,
    )


@router.post(
    "/jobs/audio",
    response_model=JobCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_audio_job(request: Request, file: UploadFile = File(...)) -> JobCreatedResponse:
    settings = _resolve_settings(request)

    raw_filename = file.filename or "upload"
    suffix = Path(sanitize_filename(raw_filename)).suffix.lower()
    if suffix not in SUPPORTED_AUDIO_MIME_TYPES:
        await file.close()
        allowed = ", ".join(sorted(SUPPORTED_AUDIO_MIME_TYPES))
        raise ApiError(
            400,
            "unsupported_file_type",
            f"Unsupported audio format '{suffix or '(none)'}'. Supported: {allowed}",
        )

    _require_configured_api_key(settings)

    jobs = _get_job_manager(request)
    jobs.reserve_slot()
    tmp_dir: Path | None = None
    submitted = False
    try:
        tmp_dir, dest_path = await _stream_upload_to_temp(
            file,
            suffix=suffix,
            max_bytes=DEFAULT_MAX_AUDIO_BYTES,
            too_large_message="Audio file exceeds the 15 MB inline upload limit.",
            empty_message="Uploaded audio file is empty.",
        )
        safe_name = sanitize_filename(raw_filename)
        db_path = _resolve_db_path(request, settings)
        pipeline = _create_pipeline(request, settings, db_path)

        def _run_audio(on_progress: Callable[[str], None]) -> int:
            return pipeline.process_audio(
                dest_path,
                source_name=safe_name,
                on_progress=on_progress,
            )

        job_id = jobs.submit(_run_audio, cleanup_dir=tmp_dir)
        submitted = True
        return JobCreatedResponse(job_id=job_id)
    finally:
        if not submitted:
            jobs.release_slot()
            if tmp_dir is not None:
                shutil.rmtree(tmp_dir, ignore_errors=True)


@router.post(
    "/jobs/text",
    response_model=JobCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_text_job(request: Request) -> JobCreatedResponse:
    settings = _resolve_settings(request)
    content_type = request.headers.get("content-type", "").lower()
    jobs = _get_job_manager(request)
    db_path = _resolve_db_path(request, settings)

    if "application/json" in content_type:
        raw_body = await request.body()
        try:
            payload = TextJobJsonRequest.model_validate_json(raw_body)
        except Exception as exc:
            raise ApiError(400, "invalid_request", "Invalid JSON body for text job.") from exc

        if not payload.text.strip():
            raise ApiError(
                400,
                "empty_input",
                "Transcript text is empty. Please paste meeting text first.",
            )
        _require_configured_api_key(settings)

        jobs.reserve_slot()
        submitted = False
        try:
            safe_name = sanitize_filename(payload.source_name or "pasted_transcript")
            pipeline = _create_pipeline(request, settings, db_path)

            def _run_pasted(on_progress: Callable[[str], None]) -> int:
                return pipeline.process_text(
                    payload.text,
                    kind="pasted",
                    source_name=safe_name,
                    on_progress=on_progress,
                )

            job_id = jobs.submit(_run_pasted)
            submitted = True
            return JobCreatedResponse(job_id=job_id)
        finally:
            if not submitted:
                jobs.release_slot()

    if "multipart/form-data" in content_type:
        form = await request.form()
        tmp_dir: Path | None = None
        submitted = False
        reserved = False
        try:
            uploaded = form.get("file")
            if not isinstance(uploaded, StarletteUploadFile):
                raise ApiError(400, "invalid_request", "Missing uploaded transcript file.")

            raw_filename = uploaded.filename or "transcript.txt"
            safe_name = sanitize_filename(raw_filename)
            suffix = Path(safe_name).suffix.lower()
            if suffix not in TEXT_EXTENSIONS:
                raise ApiError(
                    400,
                    "unsupported_file_type",
                    f"Unsupported transcript file type '{suffix or '(none)'}'. Supported: .txt, .vtt, .srt",
                )

            _require_configured_api_key(settings)
            jobs.reserve_slot()
            reserved = True

            tmp_dir, dest_path = await _stream_upload_to_temp(
                uploaded,
                suffix=suffix,
                max_bytes=_MAX_TEXT_UPLOAD_BYTES,
                too_large_message="Transcript file exceeds the 10 MB upload limit.",
                empty_message="Uploaded transcript file is empty.",
            )
            try:
                decoded = dest_path.read_bytes().decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise ApiError(
                    400,
                    "invalid_request",
                    "Transcript file must be valid UTF-8 text.",
                ) from exc

            if not decoded.strip():
                raise ApiError(400, "empty_input", "Uploaded transcript file is empty.")

            kind = "text" if suffix == ".txt" else suffix.lstrip(".")
            pipeline = _create_pipeline(request, settings, db_path)

            def _run_text_file(on_progress: Callable[[str], None]) -> int:
                return pipeline.process_text(
                    dest_path,
                    kind=kind,
                    source_name=safe_name,
                    on_progress=on_progress,
                )

            job_id = jobs.submit(_run_text_file, cleanup_dir=tmp_dir)
            submitted = True
            return JobCreatedResponse(job_id=job_id)
        finally:
            await form.close()
            if reserved and not submitted:
                jobs.release_slot()
            if not submitted and tmp_dir is not None:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    raise ApiError(
        415,
        "unsupported_media_type",
        "Send application/json for pasted text or multipart/form-data for transcript files.",
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(request: Request, job_id: str) -> JobStatusResponse:
    return _get_job_manager(request).get_status(job_id)


@router.get("/meetings", response_model=list[MeetingSummaryResponse])
async def get_meetings_list(request: Request) -> list[MeetingSummaryResponse]:
    settings = _resolve_settings(request)
    db_path = _resolve_db_path(request, settings)
    rows = list_meetings(db_path=db_path)
    return [
        MeetingSummaryResponse(
            id=row.id,
            title=row.title,
            created_at=row.created_at,
            source_type=row.source_type,
            source_name=row.source_name,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@router.get("/meetings/{meeting_id}", response_model=MeetingDetailResponse)
async def get_meeting_detail(request: Request, meeting_id: int) -> MeetingDetailResponse:
    settings = _resolve_settings(request)
    db_path = _resolve_db_path(request, settings)
    record = _load_meeting_or_error(meeting_id, db_path)
    return _serialize_meeting_detail(record)


@router.delete("/meetings/{meeting_id}", response_model=DeleteMeetingResponse)
async def remove_meeting(request: Request, meeting_id: int) -> DeleteMeetingResponse:
    settings = _resolve_settings(request)
    db_path = _resolve_db_path(request, settings)
    if not delete_meeting(meeting_id, db_path=db_path):
        raise ApiError(404, "meeting_not_found", f"Meeting #{meeting_id} was not found.")
    return DeleteMeetingResponse(deleted=True, id=meeting_id)


@router.put("/meetings/{meeting_id}/action-items", response_model=MeetingDetailResponse)
async def replace_action_items(
    request: Request,
    meeting_id: int,
    payload: ActionItemsUpdateRequest,
) -> MeetingDetailResponse:
    settings = _resolve_settings(request)
    db_path = _resolve_db_path(request, settings)
    record = _load_meeting_or_error(meeting_id, db_path)
    updated_analysis = _apply_replacement_items(record.analysis, payload)
    try:
        update_analysis(meeting_id, updated_analysis, db_path=db_path)
    except StorageError as exc:
        raise ApiError(400, "invalid_request", str(exc)) from exc
    refreshed = _load_meeting_or_error(meeting_id, db_path)
    return _serialize_meeting_detail(refreshed)


@router.get("/meetings/{meeting_id}/export")
async def export_meeting(
    request: Request,
    meeting_id: int,
    export_format: str = Query(..., alias="format"),
) -> Response:
    fmt = export_format.strip().lower()
    if fmt not in {"md", "pdf", "json"}:
        raise ApiError(
            400,
            "invalid_export_format",
            f"Unsupported export format '{export_format}'. Choose md, pdf, or json.",
        )

    settings = _resolve_settings(request)
    db_path = _resolve_db_path(request, settings)
    record = _load_meeting_or_error(meeting_id, db_path)
    safe_stem = sanitize_filename(record.title or f"meeting_{meeting_id}")

    if fmt == "md":
        content = to_markdown(record).encode("utf-8")
        media_type = "text/markdown; charset=utf-8"
        filename = f"{safe_stem}.md"
    elif fmt == "pdf":
        content = to_pdf_bytes(record)
        media_type = "application/pdf"
        filename = f"{safe_stem}.pdf"
    else:
        content = to_json(record).encode("utf-8")
        media_type = "application/json; charset=utf-8"
        filename = f"{safe_stem}.json"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
