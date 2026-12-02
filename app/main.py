"""Streamlit UI for AI-Powered Meeting Summarization & Action Item Extraction (Phase 4)."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import streamlit as st

# Ensure project root is importable when launched via `streamlit run app/main.py`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import Settings, get_settings
from src.exporter import to_json, to_markdown, to_pdf_bytes
from src.pipeline import MeetingPipeline, PipelineError, sanitize_filename
from src.schemas import MeetingAnalysis, Transcript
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
    SUPPORTED_AUDIO_MIME_TYPES,
    PlainTextTranscriber,
    TranscriptionError,
    get_transcriber,
    infer_source_type,
)

AUDIO_EXTENSIONS = sorted(ext.lstrip(".") for ext in SUPPORTED_AUDIO_MIME_TYPES)
TEXT_EXTENSIONS = ["txt", "vtt", "srt"]


def build_pipeline(settings: Settings) -> MeetingPipeline:
    """Create a `MeetingPipeline` instance (isolated for clean UI testing)."""
    return MeetingPipeline(settings=settings)


def _init_session_state() -> None:
    defaults = {
        "selected_meeting_id": None,
        "confirm_delete_id": None,
        "offline_preview_transcript": None,
        "last_error": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _format_timestamp(seconds: float | None) -> str:
    if seconds is None:
        return ""
    total = int(seconds)
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _format_iso_short(iso_str: str) -> str:
    return iso_str[:16].replace("T", " ") + " UTC" if len(iso_str) >= 16 else iso_str


def _parse_uploaded_text_offline(data: bytes, filename: str) -> Transcript:
    """Parse an uploaded `.txt`/`.vtt`/`.srt` file offline without calling Gemini."""
    safe_name = sanitize_filename(filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in {".txt", ".vtt", ".srt"}:
        raise TranscriptionError("Unsupported transcript file type. Use .txt, .vtt, or .srt.")
    if not data:
        raise TranscriptionError("Uploaded transcript file is empty.")

    source_type = infer_source_type(Path(f"upload{suffix}"))
    with tempfile.TemporaryDirectory(prefix="offline_parse_") as tmp_dir:
        temp_path = Path(tmp_dir) / f"upload{suffix}"
        temp_path.write_bytes(data)
        transcript = get_transcriber(source_type).transcribe(temp_path)
    return transcript.model_copy(update={"source_name": safe_name})


def _render_sidebar(settings: Settings) -> None:
    with st.sidebar:
        st.header("Meeting History")
        try:
            rows = list_meetings(db_path=settings.db_path)
        except Exception:
            st.error("Could not load meeting history from the local database.")
            return

        if not rows:
            st.caption("No saved meetings yet.")
            return

        for row in rows:
            label = f"{row.title} ({_format_iso_short(row.created_at)})"
            col_open, col_del = st.columns([4, 1])
            with col_open:
                if st.button(label, key=f"open_{row.id}", width="stretch"):
                    st.session_state["selected_meeting_id"] = row.id
                    st.session_state["confirm_delete_id"] = None
                    st.session_state["offline_preview_transcript"] = None
                    st.session_state["last_error"] = None
            with col_del:
                if st.button("Del", key=f"del_{row.id}", help="Delete this meeting"):
                    st.session_state["confirm_delete_id"] = row.id

            if st.session_state.get("confirm_delete_id") == row.id:
                st.warning(f"Delete '{row.title}'?")
                c_yes, c_no = st.columns(2)
                with c_yes:
                    if st.button("Confirm", key=f"confirm_del_{row.id}", type="primary"):
                        delete_meeting(row.id, db_path=settings.db_path)
                        if st.session_state.get("selected_meeting_id") == row.id:
                            st.session_state["selected_meeting_id"] = None
                        st.session_state["confirm_delete_id"] = None
                        st.rerun()
                with c_no:
                    if st.button("Cancel", key=f"cancel_del_{row.id}"):
                        st.session_state["confirm_delete_id"] = None
                        st.rerun()


def _render_transcript_view(transcript: Transcript) -> None:
    st.caption(
        f"Source: {transcript.source_name} ({transcript.source_type}) · "
        f"{len(transcript.segments)} segment(s)"
    )
    for seg in transcript.segments:
        ts = ""
        if seg.start is not None:
            start_s = _format_timestamp(seg.start)
            end_s = _format_timestamp(seg.end)
            ts = f"[{start_s} - {end_s}] " if end_s else f"[{start_s}] "
        speaker_prefix = f"**{seg.speaker}:** " if seg.speaker else ""
        st.markdown(f"{ts}{speaker_prefix}{seg.text}")


def _escape_md_cell(value: str) -> str:
    """Escape pipe characters and newlines for safe GFM Markdown table cells."""
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _render_analysis_results(record: MeetingRecord, settings: Settings) -> None:
    analysis: MeetingAnalysis = record.analysis
    transcript: Transcript = record.transcript

    st.subheader(record.title)
    st.caption(
        f"Saved: {_format_iso_short(record.created_at)} · "
        f"Source: {record.source_name} ({record.source_type})"
    )

    safe_stem = sanitize_filename(record.title).replace(" ", "_") or f"meeting_{record.id}"
    dl_col1, dl_col2, dl_col3 = st.columns(3)
    with dl_col1:
        st.download_button(
            "Download Markdown (.md)",
            data=to_markdown(record).encode("utf-8"),
            file_name=f"{safe_stem}.md",
            mime="text/markdown",
            key=f"dl_md_{record.id}",
        )
    with dl_col2:
        st.download_button(
            "Download PDF (.pdf)",
            data=to_pdf_bytes(record),
            file_name=f"{safe_stem}.pdf",
            mime="application/pdf",
            key=f"dl_pdf_{record.id}",
        )
    with dl_col3:
        st.download_button(
            "Download JSON (.json)",
            data=to_json(record).encode("utf-8"),
            file_name=f"{safe_stem}.json",
            mime="application/json",
            key=f"dl_json_{record.id}",
        )

    tab_summary, tab_decisions, tab_actions, tab_transcript = st.tabs(
        ["Summary", "Decisions", "Action items", "Transcript"]
    )

    with tab_summary:
        st.markdown("#### Summary")
        st.write(analysis.summary)

        if analysis.key_points:
            st.markdown("#### Key Points")
            for point in analysis.key_points:
                st.markdown(f"- {point}")

        if analysis.open_questions:
            st.markdown("#### Open Questions")
            for q in analysis.open_questions:
                st.markdown(f"- {q}")

        st.markdown("#### Next Meeting")
        st.write(analysis.next_meeting or "Not mentioned")

        stats = analysis.grounding_stats
        st.caption(
            f"Verification stats — Grounded: {stats.total_grounded} · "
            f"Ungrounded: {stats.total_ungrounded} · "
            f"Owners verified: {stats.owners_verified} · "
            f"Owners cleared: {stats.owners_cleared}"
        )

    with tab_decisions:
        if not analysis.decisions:
            st.info("No explicit decisions were extracted from this meeting.")
        else:
            for idx, dec in enumerate(analysis.decisions, start=1):
                if not dec.grounded:
                    st.warning(f"Decision {idx}: quote could not be verified verbatim in transcript (needs verification).")
                st.markdown(f"**{idx}. {dec.text}**")
                st.caption(f"Evidence: \"{dec.evidence_quote}\"")

    with tab_actions:
        if not analysis.action_items:
            st.info("No action items were extracted from this meeting.")
        else:
            table_lines = [
                "| # | Task | Owner | Deadline | Priority | Status | Evidence Quote |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
            for idx, item in enumerate(analysis.action_items, start=1):
                statuses: list[str] = []
                if not item.grounded:
                    statuses.append("⚠️ Ungrounded (needs verification)")
                if item.owner_cleared:
                    statuses.append("⚠️ Owner cleared (needs verification)")
                if item.user_edited:
                    statuses.append("edited by you")
                status_text = "; ".join(statuses) if statuses else "Verified"
                owner_text = item.owner if item.owner else "Unassigned"
                deadline_text = item.deadline_text if item.deadline_text else "Not stated"
                table_lines.append(
                    "| "
                    + " | ".join(
                        [
                            str(idx),
                            _escape_md_cell(item.task),
                            _escape_md_cell(owner_text),
                            _escape_md_cell(deadline_text),
                            _escape_md_cell(item.priority),
                            _escape_md_cell(status_text),
                            _escape_md_cell(item.evidence_quote),
                        ]
                    )
                    + " |"
                )
            st.markdown("\n".join(table_lines))

            for idx, item in enumerate(analysis.action_items, start=1):
                if not item.grounded or item.owner_cleared:
                    reasons = []
                    if not item.grounded:
                        reasons.append("evidence quote not found verbatim")
                    if item.owner_cleared:
                        reasons.append("suggested owner was not found in transcript and was cleared")
                    st.warning(f"Action item {idx} ({item.task}): {', '.join(reasons)} — needs verification.")

        st.divider()
        st.markdown("#### Edit Action Items")
        priority_options = ["high", "medium", "low", "not_stated"]
        with st.form(key=f"edit_actions_form_{record.id}"):
            edited_rows: list[dict[str, object]] = []
            for idx, item in enumerate(analysis.action_items):
                label_badges: list[str] = []
                if item.user_edited:
                    label_badges.append("edited by you")
                if not item.grounded or item.owner_cleared:
                    label_badges.append("needs verification")
                badge_suffix = f" ({', '.join(label_badges)})" if label_badges else ""
                st.markdown(f"**Item {idx + 1}**{badge_suffix}")
                c1, c2, c3, c4, c5 = st.columns([3, 2, 2, 1.5, 1])
                with c1:
                    t_val = st.text_input(
                        "Task",
                        value=item.task,
                        key=f"edit_task_{record.id}_{idx}",
                    )
                with c2:
                    o_val = st.text_input(
                        "Owner",
                        value=item.owner or "",
                        placeholder="Unassigned",
                        key=f"edit_owner_{record.id}_{idx}",
                    )
                with c3:
                    d_val = st.text_input(
                        "Deadline",
                        value=item.deadline_text or "",
                        placeholder="Not stated",
                        key=f"edit_deadline_{record.id}_{idx}",
                    )
                with c4:
                    p_idx = priority_options.index(item.priority) if item.priority in priority_options else 3
                    p_val = st.selectbox(
                        "Priority",
                        options=priority_options,
                        index=p_idx,
                        key=f"edit_priority_{record.id}_{idx}",
                    )
                with c5:
                    del_val = st.checkbox(
                        "Delete",
                        value=False,
                        key=f"edit_del_{record.id}_{idx}",
                    )
                edited_rows.append(
                    {
                        "task": t_val,
                        "owner": o_val,
                        "deadline_text": d_val,
                        "priority": p_val,
                        "delete": del_val,
                    }
                )

            st.markdown("**Add New Action Item**")
            n1, n2, n3, n4 = st.columns([3, 2, 2, 1.5])
            with n1:
                new_task = st.text_input(
                    "New task",
                    value="",
                    placeholder="Enter new action item task...",
                    key=f"new_task_{record.id}",
                )
            with n2:
                new_owner = st.text_input(
                    "New owner",
                    value="",
                    placeholder="Unassigned",
                    key=f"new_owner_{record.id}",
                )
            with n3:
                new_deadline = st.text_input(
                    "New deadline",
                    value="",
                    placeholder="Not stated",
                    key=f"new_deadline_{record.id}",
                )
            with n4:
                new_priority = st.selectbox(
                    "New priority",
                    options=priority_options,
                    index=3,
                    key=f"new_priority_{record.id}",
                )

            submitted = st.form_submit_button("Save Action Items", type="primary")
            if submitted:
                try:
                    updated_analysis = apply_action_item_edits(
                        analysis,
                        edited_rows,
                        new_item={
                            "task": new_task,
                            "owner": new_owner,
                            "deadline_text": new_deadline,
                            "priority": new_priority,
                        },
                    )
                    update_analysis(record.id, updated_analysis, db_path=settings.db_path)
                    st.session_state["last_error"] = None
                    st.rerun()
                except StorageError as exc:
                    st.error(str(exc))

    with tab_transcript:
        _render_transcript_view(transcript)


def _run_pipeline_with_status(action_fn) -> None:
    st.session_state["last_error"] = None
    st.session_state["offline_preview_transcript"] = None
    with st.status("Processing meeting...", expanded=True) as status:
        def on_progress(stage: str) -> None:
            status.update(label=f"{stage}...")
            st.write(f"Stage: {stage}")

        try:
            meeting_id = action_fn(on_progress)
            status.update(label="Complete", state="complete")
            st.session_state["selected_meeting_id"] = meeting_id
            st.rerun()
        except PipelineError as exc:
            status.update(label="Failed", state="error")
            st.session_state["last_error"] = exc.user_message


def main() -> None:
    st.set_page_config(
        page_title="AI Meeting Summarizer & Action Items",
        layout="wide",
    )
    _init_session_state()

    settings = get_settings(require_api_key=False)
    has_api_key = bool(settings.gemini_api_key)

    st.title("AI-Powered Meeting Summarization & Action Item Extraction")
    st.info("Audio and transcripts are sent to Google's Gemini API for processing.")

    if not has_api_key:
        st.warning(
            "GEMINI_API_KEY is missing in your `.env` file. AI processing is disabled, "
            "though offline text/subtitle parsing remains available."
        )

    _render_sidebar(settings)

    tab_audio, tab_file, tab_paste = st.tabs(
        ["Upload audio", "Upload transcript (.txt/.vtt/.srt)", "Paste text"]
    )

    with tab_audio:
        audio_file = st.file_uploader(
            "Choose a meeting audio file",
            type=AUDIO_EXTENSIONS,
            key="audio_uploader",
        )
        if st.button(
            "Process Audio",
            key="process_audio_btn",
            type="primary",
            disabled=not has_api_key,
        ):
            if audio_file is None:
                st.session_state["last_error"] = "Please select an audio file first."
            else:
                pipeline = build_pipeline(settings)
                _run_pipeline_with_status(
                    lambda cb: pipeline.process_uploaded_bytes(
                        audio_file.getvalue(),
                        audio_file.name,
                        on_progress=cb,
                    )
                )

    with tab_file:
        transcript_file = st.file_uploader(
            "Choose a transcript file (.txt, .vtt, .srt)",
            type=TEXT_EXTENSIONS,
            key="text_file_uploader",
        )
        col_run, col_preview = st.columns(2)
        with col_run:
            if st.button(
                "Process Transcript File",
                key="process_text_file_btn",
                type="primary",
                disabled=not has_api_key,
            ):
                if transcript_file is None:
                    st.session_state["last_error"] = "Please select a transcript file first."
                else:
                    pipeline = build_pipeline(settings)
                    _run_pipeline_with_status(
                        lambda cb: pipeline.process_uploaded_bytes(
                            transcript_file.getvalue(),
                            transcript_file.name,
                            on_progress=cb,
                        )
                    )
        with col_preview:
            if st.button("Parse File Offline", key="parse_file_offline_btn"):
                if transcript_file is None:
                    st.session_state["last_error"] = "Please select a transcript file first."
                else:
                    try:
                        parsed = _parse_uploaded_text_offline(
                            transcript_file.getvalue(),
                            transcript_file.name,
                        )
                        st.session_state["last_error"] = None
                        st.session_state["offline_preview_transcript"] = parsed
                    except TranscriptionError as exc:
                        st.session_state["last_error"] = str(exc)

    with tab_paste:
        pasted_text = st.text_area(
            "Paste meeting transcript",
            height=180,
            key="pasted_transcript_input",
            placeholder="Alice: We decided to launch on Friday...\nRahul: I will fix the bug by Wednesday.",
        )
        col_run_p, col_prev_p = st.columns(2)
        with col_run_p:
            if st.button(
                "Process Pasted Text",
                key="process_pasted_btn",
                type="primary",
                disabled=not has_api_key,
            ):
                pipeline = build_pipeline(settings)
                _run_pipeline_with_status(
                    lambda cb: pipeline.process_text(
                        pasted_text,
                        "pasted",
                        on_progress=cb,
                    )
                )
        with col_prev_p:
            if st.button("Parse Text Offline", key="parse_pasted_offline_btn"):
                try:
                    parsed = PlainTextTranscriber(source_type="pasted").transcribe(pasted_text)
                    st.session_state["last_error"] = None
                    st.session_state["offline_preview_transcript"] = parsed
                except TranscriptionError as exc:
                    st.session_state["last_error"] = str(exc)

    if st.session_state.get("last_error"):
        st.error(st.session_state["last_error"])

    offline_preview: Transcript | None = st.session_state.get("offline_preview_transcript")
    if offline_preview is not None:
        st.divider()
        st.subheader("Offline Parsed Transcript Preview")
        _render_transcript_view(offline_preview)

    selected_id = st.session_state.get("selected_meeting_id")
    if selected_id is not None:
        st.divider()
        try:
            record = get_meeting(selected_id, db_path=settings.db_path)
            _render_analysis_results(record, settings)
        except StorageError as exc:
            st.error(str(exc))


if __name__ == "__main__":
    main()
