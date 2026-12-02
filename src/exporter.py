"""Export meeting records to Markdown, PDF (`fpdf2`), and JSON (Phase 5).

All export functions are pure (no network or database side effects).
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

from src.schemas import ActionItem, Decision
from src.storage import MeetingRecord

# Verified Windows system fonts on this machine; checked dynamically at runtime.
_WINDOWS_ARIAL_REGULAR = Path(r"C:\Windows\Fonts\arial.ttf")
_WINDOWS_ARIAL_BOLD = Path(r"C:\Windows\Fonts\arialbd.ttf")


def _format_date(iso_str: str) -> str:
    return iso_str[:16].replace("T", " ") + " UTC" if len(iso_str) >= 16 else iso_str


def _format_timestamp(seconds: float | None) -> str:
    if seconds is None:
        return ""
    total = int(seconds)
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _escape_md_cell(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("\r", " ")
        .replace("\n", " ")
        .strip()
    )


def _action_notes(item: ActionItem) -> list[str]:
    notes: list[str] = []
    if not item.grounded or item.owner_cleared:
        notes.append("needs verification")
    if item.user_edited:
        notes.append("edited by you")
    return notes


def _decision_note(dec: Decision) -> str:
    return "" if dec.grounded else " [needs verification]"


def to_markdown(meeting: MeetingRecord) -> str:
    """Render a `MeetingRecord` as a clean Markdown report."""
    analysis = meeting.analysis
    transcript = meeting.transcript

    lines: list[str] = [
        f"# {meeting.title}",
        "",
        f"- **Date:** {_format_date(meeting.created_at)}",
        f"- **Source:** {meeting.source_name} ({meeting.source_type})",
        "",
        "## Summary",
        "",
        analysis.summary,
        "",
        "## Key Points",
        "",
    ]
    if analysis.key_points:
        lines.extend(f"- {point}" for point in analysis.key_points)
    else:
        lines.append("- None")

    lines.extend(["", "## Decisions", ""])
    if analysis.decisions:
        for idx, dec in enumerate(analysis.decisions, start=1):
            lines.append(f"{idx}. {dec.text}{_decision_note(dec)}")
            lines.append(f"   - Evidence: \"{dec.evidence_quote}\"")
    else:
        lines.append("- None")

    lines.extend(["", "## Action Items", ""])
    if analysis.action_items:
        lines.append("| # | Task | Owner | Deadline | Priority | Notes |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for idx, item in enumerate(analysis.action_items, start=1):
            owner_str = item.owner if item.owner else "Unassigned"
            deadline_str = item.deadline_text if item.deadline_text else "Not stated"
            notes = _action_notes(item)
            notes_str = ", ".join(notes) if notes else "Verified"
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(idx),
                        _escape_md_cell(item.task),
                        _escape_md_cell(owner_str),
                        _escape_md_cell(deadline_str),
                        _escape_md_cell(item.priority),
                        _escape_md_cell(notes_str),
                    ]
                )
                + " |"
            )
    else:
        lines.append("- None")

    lines.extend(["", "## Open Questions", ""])
    if analysis.open_questions:
        lines.extend(f"- {q}" for q in analysis.open_questions)
    else:
        lines.append("- None")

    lines.extend(
        [
            "",
            "## Next Meeting",
            "",
            analysis.next_meeting or "Not mentioned",
            "",
            "## Full Transcript",
            "",
        ]
    )
    for seg in transcript.segments:
        ts = ""
        if seg.start is not None:
            start_s = _format_timestamp(seg.start)
            end_s = _format_timestamp(seg.end)
            ts = f"[{start_s} - {end_s}] " if end_s else f"[{start_s}] "
        speaker_prefix = f"{seg.speaker}: " if seg.speaker else ""
        lines.append(f"- {ts}{speaker_prefix}{seg.text}")

    return "\n".join(lines).rstrip() + "\n"


def to_json(meeting: MeetingRecord) -> str:
    """Serialize a `MeetingRecord` to formatted JSON."""
    return meeting.model_dump_json(indent=2)


class _SafePdfWriter:
    """Thin wrapper around `FPDF` handling Windows TTF or Latin-1 fallback safely."""

    def __init__(self, unicode_ttf_path: Path | None = None, bold_ttf_path: Path | None = None) -> None:
        self.pdf = FPDF()
        self.pdf.set_auto_page_break(auto=True, margin=15)
        self.pdf.add_page()

        regular_path = unicode_ttf_path if unicode_ttf_path is not None else _WINDOWS_ARIAL_REGULAR
        bold_path = bold_ttf_path if bold_ttf_path is not None else _WINDOWS_ARIAL_BOLD

        self.using_unicode_font = False
        self.has_bold_font = False
        self.font_family = "Helvetica"

        if regular_path.exists() and regular_path.is_file():
            try:
                self.pdf.add_font("AppUnicode", "", str(regular_path))
                self.font_family = "AppUnicode"
                self.using_unicode_font = True
                if bold_path.exists() and bold_path.is_file():
                    self.pdf.add_font("AppUnicode", "B", str(bold_path))
                    self.has_bold_font = True
            except Exception:
                self.font_family = "Helvetica"
                self.using_unicode_font = False
                self.has_bold_font = False

    def _safe_text(self, text: str) -> str:
        if self.using_unicode_font:
            # Strip non-BMP characters (e.g., emojis) that TTF lacks; BMP non-Latin
            # characters (such as Devanagari) are safely handled by fpdf2 without crashing.
            return "".join(ch if ord(ch) <= 0xFFFF else "?" for ch in text)
        return text.encode("latin-1", errors="replace").decode("latin-1")

    def heading(self, text: str, size: int = 14) -> None:
        style = "B" if (self.has_bold_font or not self.using_unicode_font) else ""
        self.pdf.set_x(self.pdf.l_margin)
        self.pdf.set_font(self.font_family, style=style, size=size)
        self.pdf.multi_cell(
            self.pdf.epw,
            7,
            self._safe_text(text),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.pdf.ln(1)

    def body(self, text: str, size: int = 10) -> None:
        self.pdf.set_x(self.pdf.l_margin)
        self.pdf.set_font(self.font_family, style="", size=size)
        self.pdf.multi_cell(
            self.pdf.epw,
            5.5,
            self._safe_text(text),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    def output_bytes(self) -> bytes:
        return bytes(self.pdf.output())


def to_pdf_bytes(
    meeting: MeetingRecord,
    *,
    unicode_ttf_path: Path | None = None,
    bold_ttf_path: Path | None = None,
) -> bytes:
    """Render a `MeetingRecord` to PDF bytes using `fpdf2` without crashing on non-Latin text."""
    analysis = meeting.analysis
    transcript = meeting.transcript

    writer = _SafePdfWriter(unicode_ttf_path=unicode_ttf_path, bold_ttf_path=bold_ttf_path)
    writer.heading(meeting.title, size=16)
    writer.body(f"Date: {_format_date(meeting.created_at)} | Source: {meeting.source_name} ({meeting.source_type})")
    if not writer.using_unicode_font:
        writer.body(
            "Note: No Unicode TTF font found on this system; unsupported non-Latin-1 characters "
            "were replaced with '?'."
        )
    writer.pdf.ln(3)

    writer.heading("Summary", size=13)
    writer.body(analysis.summary)
    writer.pdf.ln(3)

    writer.heading("Key Points", size=13)
    if analysis.key_points:
        for point in analysis.key_points:
            writer.body(f"- {point}")
    else:
        writer.body("- None")
    writer.pdf.ln(3)

    writer.heading("Decisions", size=13)
    if analysis.decisions:
        for idx, dec in enumerate(analysis.decisions, start=1):
            writer.body(f"{idx}. {dec.text}{_decision_note(dec)}")
            writer.body(f"   Evidence: \"{dec.evidence_quote}\"", size=9)
    else:
        writer.body("- None")
    writer.pdf.ln(3)

    writer.heading("Action Items", size=13)
    if analysis.action_items:
        for idx, item in enumerate(analysis.action_items, start=1):
            owner_str = item.owner if item.owner else "Unassigned"
            deadline_str = item.deadline_text if item.deadline_text else "Not stated"
            notes = _action_notes(item)
            notes_suffix = f" [{', '.join(notes)}]" if notes else ""
            writer.body(
                f"{idx}. {item.task} | Owner: {owner_str} | Deadline: {deadline_str} | "
                f"Priority: {item.priority}{notes_suffix}"
            )
            writer.body(f"   Evidence: \"{item.evidence_quote}\"", size=9)
    else:
        writer.body("- None")
    writer.pdf.ln(3)

    writer.heading("Open Questions", size=13)
    if analysis.open_questions:
        for q in analysis.open_questions:
            writer.body(f"- {q}")
    else:
        writer.body("- None")
    writer.pdf.ln(3)

    writer.heading("Next Meeting", size=13)
    writer.body(analysis.next_meeting or "Not mentioned")
    writer.pdf.ln(4)

    writer.heading("Full Transcript", size=13)
    for seg in transcript.segments:
        ts = ""
        if seg.start is not None:
            start_s = _format_timestamp(seg.start)
            end_s = _format_timestamp(seg.end)
            ts = f"[{start_s} - {end_s}] " if end_s else f"[{start_s}] "
        speaker_prefix = f"{seg.speaker}: " if seg.speaker else ""
        writer.body(f"{ts}{speaker_prefix}{seg.text}", size=9.5)

    return writer.output_bytes()
