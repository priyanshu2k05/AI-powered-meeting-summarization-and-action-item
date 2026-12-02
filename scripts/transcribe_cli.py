"""CLI helper to transcribe an audio or text/subtitle file and save output to `data/`."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

# Ensure project root is importable when invoked as `python scripts/transcribe_cli.py <path>`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATA_DIR
from src.transcriber import TranscriptionError, get_transcriber, infer_source_type


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python scripts/transcribe_cli.py <path>", file=sys.stderr)
        return 2

    input_path = Path(args[0])
    if not input_path.exists() or not input_path.is_file():
        print(f"Error: file not found: {input_path}", file=sys.stderr)
        return 1

    start_time = time.perf_counter()
    try:
        source_type = infer_source_type(input_path)
        transcriber = get_transcriber(source_type)
        transcript = transcriber.transcribe(input_path)
    except TranscriptionError as exc:
        print(f"Transcription error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Configuration/input error: {exc}", file=sys.stderr)
        return 1

    elapsed = time.perf_counter() - start_time

    # Save full transcript JSON to gitignored `data/transcripts/`.
    out_dir = DATA_DIR / "transcripts"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{input_path.stem}_transcript.json"
    out_payload = {
        "source_type": transcript.source_type,
        "source_name": transcript.source_name,
        "segments": [seg.model_dump() for seg in transcript.segments],
        "full_text": transcript.full_text,
    }
    out_path.write_text(json.dumps(out_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    preview = transcript.full_text[:400]
    print(f"Source type: {transcript.source_type}")
    print(f"Segments: {len(transcript.segments)}")
    print(f"Elapsed time: {elapsed:.2f}s")
    print(f"Saved full transcript to: {out_path}")
    print("First 400 chars:")
    print(preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
