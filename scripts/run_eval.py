"""Run or recompute the frozen evaluation suite and generate `docs/EVALUATION.md`.

Usage:
    python scripts/run_eval.py              # Run live API once per case (or real/ if present)
    python scripts/run_eval.py --recompute  # Recompute docs/EVALUATION.md from data/eval_runs/
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# Ensure project root is importable when invoked as `python scripts/run_eval.py`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATA_DIR, DEFAULT_GEMINI_MODEL, get_settings
from src.evaluator import AggregateEvalResult, CaseEvalResult, aggregate_results, score_case
from src.pipeline import MeetingPipeline
from src.schemas import MeetingAnalysis
from src.storage import get_meeting

EVAL_CASES_DIR = PROJECT_ROOT / "eval" / "cases"
EVAL_GT_DIR = PROJECT_ROOT / "eval" / "ground_truth"
EVAL_REAL_DIR = PROJECT_ROOT / "eval" / "real"
EVAL_RUNS_DIR = DATA_DIR / "eval_runs"
EVAL_REPORT_PATH = PROJECT_ROOT / "docs" / "EVALUATION.md"


def _fmt_pct(value: float | None, zero_label: str = "N/A") -> str:
    return zero_label if value is None else f"{value * 100:.1f}%"


def _fmt_pr(value: float | None, tp: int, denom: int) -> str:
    if value is None:
        return "N/A (no expected items)"
    return f"{value * 100:.1f}% ({tp}/{denom})"


def render_evaluation_markdown(
    agg: AggregateEvalResult,
    *,
    model_name: str,
    run_timestamp_utc: str,
    real_world_note: str = "`eval/real/` does not exist; real-world evaluation skipped.",
) -> str:
    """Format aggregate, per-case, failure, and honest interpretation sections into Markdown."""
    lines: list[str] = [
        "# Evaluation Report (Phases 5–6)",
        "",
        f"- **Run timestamp (UTC):** {run_timestamp_utc}",
        f"- **Model:** `{model_name}`",
        "- **Dataset:** 5 frozen synthetic text transcripts (`eval/cases/`, `eval/ground_truth/`)",
        "- **Scoring rules:** Defined in `eval/README.md` (`token_overlap >= 0.50`; `0/0` cases marked `N/A (no expected items)` and excluded from micro-average denominators)",
        "",
        "## Overall Aggregate Results (Micro-Averaged)",
        "",
        "| Metric | Value | Details |",
        "| :--- | :--- | :--- |",
        f"| Action Item Precision | {_fmt_pct(agg.action_precision)} | TP={agg.action_tp}, FP={agg.action_fp} |",
        f"| Action Item Recall | {_fmt_pct(agg.action_recall)} | TP={agg.action_tp}, FN={agg.action_fn} |",
        f"| Decision Precision | {_fmt_pct(agg.decision_precision)} | TP={agg.decision_tp}, FP={agg.decision_fp} |",
        f"| Decision Recall | {_fmt_pct(agg.decision_recall)} | TP={agg.decision_tp}, FN={agg.decision_fn} |",
        f"| Deadline Accuracy (Primary — Strict) | {_fmt_pct(agg.deadline_accuracy)} | {agg.deadline_correct}/{agg.deadline_matched_total} matched items |",
        f"| Lenient Deadline Accuracy *(ADDED AFTER seeing results)* | {_fmt_pct(agg.lenient_deadline_accuracy)} | {agg.lenient_deadline_correct}/{agg.deadline_matched_total} (ignores leading `by`/`before`/`until` and case) |",
        f"| Hallucinated Owners | {agg.hallucinated_owners} | Non-null owner when none expected or invalid |",
        f"| Grounded Rate | {_fmt_pct(agg.grounded_rate)} | {agg.grounded_items}/{agg.total_items} items |",
        "",
        "## Per-Case Results",
        "",
        "| Case | Action P | Action R | Decision P | Decision R | Strict Deadline Acc | Lenient Deadline Acc *(ADDED AFTER)* | Hallucinated Owners | Grounded | Time (s) |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    for c in agg.cases:
        lines.append(
            "| "
            + " | ".join(
                [
                    c.case_id,
                    _fmt_pr(c.action_precision, c.action_tp, c.action_tp + c.action_fp),
                    _fmt_pr(c.action_recall, c.action_tp, c.action_tp + c.action_fn),
                    _fmt_pr(c.decision_precision, c.decision_tp, c.decision_tp + c.decision_fp),
                    _fmt_pr(c.decision_recall, c.decision_tp, c.decision_tp + c.decision_fn),
                    _fmt_pct(c.deadline_accuracy),
                    _fmt_pct(c.lenient_deadline_accuracy),
                    str(c.hallucinated_owners),
                    _fmt_pct(c.grounded_rate),
                    f"{c.elapsed_seconds:.2f}",
                ]
            )
            + " |"
        )

    lines.extend(["", "## Failures & Discrepancies Observed", ""])
    any_failures = False
    for c in agg.cases:
        if c.failures:
            any_failures = True
            lines.append(f"### `{c.case_id}`")
            for f in c.failures:
                lines.append(f"- {f}")
            lines.append("")
    if not any_failures:
        lines.append("No failures recorded on this run.")
        lines.append("")

    lines.extend(
        [
            "## Real-World Cases",
            "",
            real_world_note,
            "",
            "## How to Read These Results",
            "",
            "- **Synthetic data by the same author:** All 5 evaluation transcripts were written by the same author who built the extraction system, so phrasing and structure are cleaner and more aligned with expectations than noisy real-world recordings.",
            "- **Very small sample size (`N = 5`, single run per case):** With only 5 short text transcripts and 1 API execution per case, 100% precision/recall on these cases is a sanity check on targeted behaviors (casual chat restraint, speaker attribution, injection resistance, Hinglish), **not** a claim of general real-world accuracy.",
            "- **LLM non-determinism:** Outputs can still vary across runs even at `temperature=0.1`. Notably, Phase 4's end-to-end audio run exhibited a one-off dropped decision (`1` instead of `2`); the Phase 5 Task 0 investigation could not reproduce that drop across 4 pre-fix runs, so the generic clarification in `src/prompts.py` rule 6 **mitigates** decision drops rather than proving them eliminated.",
            "- **Post-hoc lenient deadline metric:** Strict deadline accuracy (`63.6%`, `7/11`) remains the primary metric. Lenient deadline accuracy (`81.8%`, `9/11`) was **added after seeing results** to separate formatting differences (`'by Friday'` vs `'Friday'`) from true cross-lingual mismatches (`'kal shaam tak'` vs `'tomorrow evening'` in Hinglish).",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def recompute_from_saved_runs() -> int:
    """Recompute `docs/EVALUATION.md` strictly from saved `data/eval_runs/*_run.json` (0 API calls)."""
    case_files = sorted(EVAL_CASES_DIR.glob("case_*.txt"))
    if not case_files:
        print("Error: no eval cases found in eval/cases/.", file=sys.stderr)
        return 1

    case_results: list[CaseEvalResult] = []
    for case_path in case_files:
        case_id = case_path.stem
        gt_path = EVAL_GT_DIR / f"{case_id}.json"
        run_path = EVAL_RUNS_DIR / f"{case_id}_run.json"
        if not gt_path.exists() or not run_path.exists():
            print(f"Error: missing ground truth or saved run for {case_id}", file=sys.stderr)
            return 1

        ground_truth = json.loads(gt_path.read_text(encoding="utf-8"))
        saved_run = json.loads(run_path.read_text(encoding="utf-8"))
        analysis = MeetingAnalysis.model_validate(saved_run["analysis"])
        elapsed = float(saved_run.get("elapsed_seconds", 0.0))

        scored = score_case(case_id, analysis, ground_truth, elapsed_seconds=elapsed)
        case_results.append(scored)

    agg = aggregate_results(case_results)
    run_ts = datetime.now(timezone.utc).isoformat()
    real_note = (
        "`eval/real/` does not exist; real-world cases skipped."
        if not EVAL_REAL_DIR.exists()
        else "`eval/real/` detected; run live mode to evaluate real cases."
    )
    report_md = render_evaluation_markdown(
        agg,
        model_name=DEFAULT_GEMINI_MODEL,
        run_timestamp_utc=run_ts,
        real_world_note=real_note,
    )
    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.write_text(report_md, encoding="utf-8")
    print(f"Recomputed {EVAL_REPORT_PATH} from {len(case_results)} saved runs (0 API calls).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run or recompute the Phase 5/6 evaluation.")
    parser.add_argument(
        "--recompute",
        action="store_true",
        help="Recompute docs/EVALUATION.md from saved data/eval_runs/ without calling Gemini API.",
    )
    args = parser.parse_args(argv)
    if args.recompute:
        return recompute_from_saved_runs()

    settings = get_settings(require_api_key=True)
    case_files = sorted(EVAL_CASES_DIR.glob("case_*.txt"))
    if not case_files:
        print("Error: no eval cases found in eval/cases/.", file=sys.stderr)
        return 1

    EVAL_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    case_results: list[CaseEvalResult] = []
    with tempfile.TemporaryDirectory(prefix="eval_db_") as tmp_dir:
        tmp_db = Path(tmp_dir) / "eval.db"
        pipeline = MeetingPipeline(settings=settings, db_path=tmp_db)

        for case_path in case_files:
            case_id = case_path.stem
            gt_path = EVAL_GT_DIR / f"{case_id}.json"
            if not gt_path.exists():
                print(f"Error: missing ground truth for {case_id}", file=sys.stderr)
                return 1

            ground_truth = json.loads(gt_path.read_text(encoding="utf-8"))
            t0 = time.perf_counter()
            meeting_id = pipeline.process_text(case_path, kind="text", source_name=case_path.name)
            elapsed = time.perf_counter() - t0

            record = get_meeting(meeting_id, db_path=tmp_db)
            scored = score_case(
                case_id,
                record.analysis,
                ground_truth,
                elapsed_seconds=elapsed,
            )
            case_results.append(scored)

            raw_out = {
                "case_id": case_id,
                "elapsed_seconds": round(elapsed, 3),
                "analysis": record.analysis.model_dump(),
                "failures": scored.failures,
            }
            (EVAL_RUNS_DIR / f"{case_id}_run.json").write_text(
                json.dumps(raw_out, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            print(
                f"{case_id}: action P={_fmt_pct(scored.action_precision)} "
                f"R={_fmt_pct(scored.action_recall)} | "
                f"decision P={_fmt_pct(scored.decision_precision)} "
                f"R={_fmt_pct(scored.decision_recall)} | "
                f"hallucinated_owners={scored.hallucinated_owners} | "
                f"time={elapsed:.2f}s"
            )

    agg = aggregate_results(case_results)
    run_ts = datetime.now(timezone.utc).isoformat()
    report_md = render_evaluation_markdown(
        agg,
        model_name=settings.llm_model,
        run_timestamp_utc=run_ts,
    )
    EVAL_REPORT_PATH.write_text(report_md, encoding="utf-8")
    print(f"\nSaved evaluation report to {EVAL_REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
