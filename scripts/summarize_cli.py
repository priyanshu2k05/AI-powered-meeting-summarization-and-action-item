"""CLI helper to summarize a transcript JSON (from `data/transcripts/`) or `.txt`/`.vtt`/`.srt` file."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

# Ensure project root is importable when invoked as `python scripts/summarize_cli.py <path>`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATA_DIR
from src.schemas import Transcript
from src.summarizer import MeetingSummarizer, SummarizationError
from src.transcriber import TranscriptionError, get_transcriber, infer_source_type


def _load_transcript(path: Path) -> Transcript:
    if path.suffix.lower() == ".json":
        raw = path.read_text(encoding="utf-8-sig")
        return Transcript.model_validate_json(raw)
    source_type = infer_source_type(path)
    if source_type == "audio":
        raise ValueError(
            "summarize_cli.py accepts a transcript .json or .txt/.vtt/.srt file, not raw audio."
        )
    return get_transcriber(source_type).transcribe(path)


def _format_table_row(cols: list[str], widths: list[int]) -> str:
    padded = [col[:w].ljust(w) for col, w in zip(cols, widths)]
    return " | ".join(padded)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python scripts/summarize_cli.py <transcript.json | .txt | .vtt | .srt>", file=sys.stderr)
        return 2

    input_path = Path(args[0])
    if not input_path.exists() or not input_path.is_file():
        print(f"Error: file not found: {input_path}", file=sys.stderr)
        return 1

    start_time = time.perf_counter()
    try:
        transcript = _load_transcript(input_path)
        analysis = MeetingSummarizer().summarize(transcript)
    except (TranscriptionError, SummarizationError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1

    elapsed = time.perf_counter() - start_time

    out_dir = DATA_DIR / "analyses"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{input_path.stem}_analysis.json"
    out_path.write_text(analysis.model_dump_json(indent=2), encoding="utf-8")

    print(f"Title: {analysis.title or '(none)'}")
    print(f"Elapsed time: {elapsed:.2f}s")
    print(f"Saved analysis JSON to: {out_path}")
    print("\n--- SUMMARY ---")
    print(analysis.summary)

    print("\n--- KEY POINTS ---")
    if analysis.key_points:
        for kp in analysis.key_points:
            print(f"- {kp}")
    else:
        print("(none)")

    print("\n--- DECISIONS ---")
    if analysis.decisions:
        d_widths = [50, 9]
        print(_format_table_row(["Decision", "Grounded"], d_widths))
        print("-" * (sum(d_widths) + 3))
        for d in analysis.decisions:
            print(_format_table_row([d.text, str(d.grounded)], d_widths))
    else:
        print("(none)")

    print("\n--- ACTION ITEMS ---")
    if analysis.action_items:
        a_widths = [38, 12, 16, 10, 8, 14]
        print(
            _format_table_row(
                ["Task", "Owner", "Deadline", "Priority", "Grounded", "OwnerVerified"],
                a_widths,
            )
        )
        print("-" * (sum(a_widths) + 15))
        for item in analysis.action_items:
            print(
                _format_table_row(
                    [
                        item.task,
                        item.owner or "None",
                        item.deadline_text or "None",
                        item.priority,
                        str(item.grounded),
                        str(item.owner_verified),
                    ],
                    a_widths,
                )
            )
    else:
        print("(none)")

    print("\n--- OPEN QUESTIONS ---")
    if analysis.open_questions:
        for q in analysis.open_questions:
            print(f"- {q}")
    else:
        print("(none)")

    print(f"\nNext meeting: {analysis.next_meeting or 'None'}")
    stats = analysis.grounding_stats
    print(
        "Grounding stats: "
        f"decisions(grounded={stats.decisions_grounded}, ungrounded={stats.decisions_ungrounded}), "
        f"action_items(grounded={stats.action_items_grounded}, ungrounded={stats.action_items_ungrounded}), "
        f"owners(verified={stats.owners_verified}, cleared={stats.owners_cleared})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
