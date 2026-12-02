"""Run the frozen 5-case synthetic evaluation suite ONCE through the real pipeline."""

from __future__ import annotations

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

from src.config import DATA_DIR, get_settings
from src.evaluator import AggregateEvalResult, CaseEvalResult, aggregate_results, score_case
from src.pipeline import MeetingPipeline
from src.storage import get_meeting

EVAL_CASES_DIR = PROJECT_ROOT / "eval" / "cases"
EVAL_GT_DIR = PROJECT_ROOT / "eval" / "ground_truth"
EVAL_RUNS_DIR = DATA_DIR / "eval_runs"
EVAL_REPORT_PATH = PROJECT_ROOT / "docs" / "EVALUATION.md"


def _fmt_pct(value: float | None) -> str:
    return "N/A" if value is None else f"{value * 100:.1f}%"


def render_evaluation_markdown(
    agg: AggregateEvalResult,
    *,
    model_name: str,
    run_timestamp_utc: str,
) -> str:
    """Format aggregate and per-case results into `docs/EVALUATION.md`."""
    lines: list[str] = [
        "# Evaluation Report (Phase 5)",
        "",
        f"- **Run timestamp (UTC):** {run_timestamp_utc}",
        f"- **Model:** `{model_name}`",
        "- **Dataset:** 5 frozen synthetic text transcripts (`eval/cases/`, `eval/ground_truth/`)",
        "- **Scoring rules:** Defined in `eval/README.md` (`token_overlap >= 0.50`)",
        "",
        "## Overall Aggregate Results (Micro-Averaged)",
        "",
        "| Metric | Value | Details |",
        "| :--- | :--- | :--- |",
        f"| Action Item Precision | {_fmt_pct(agg.action_precision)} | TP={agg.action_tp}, FP={agg.action_fp} |",
        f"| Action Item Recall | {_fmt_pct(agg.action_recall)} | TP={agg.action_tp}, FN={agg.action_fn} |",
        f"| Decision Precision | {_fmt_pct(agg.decision_precision)} | TP={agg.decision_tp}, FP={agg.decision_fp} |",
        f"| Decision Recall | {_fmt_pct(agg.decision_recall)} | TP={agg.decision_tp}, FN={agg.decision_fn} |",
        f"| Deadline Accuracy (matched items) | {_fmt_pct(agg.deadline_accuracy)} | {agg.deadline_correct}/{agg.deadline_matched_total} |",
        f"| Hallucinated Owners | {agg.hallucinated_owners} | Non-null owner when none expected or invalid |",
        f"| Grounded Rate | {_fmt_pct(agg.grounded_rate)} | {agg.grounded_items}/{agg.total_items} items |",
        "",
        "## Per-Case Results",
        "",
        "| Case | Action P | Action R | Decision P | Decision R | Deadline Acc | Hallucinated Owners | Grounded | Time (s) |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    for c in agg.cases:
        lines.append(
            "| "
            + " | ".join(
                [
                    c.case_id,
                    f"{_fmt_pct(c.action_precision)} ({c.action_tp}/{c.action_tp + c.action_fp})",
                    f"{_fmt_pct(c.action_recall)} ({c.action_tp}/{c.action_tp + c.action_fn})",
                    f"{_fmt_pct(c.decision_precision)} ({c.decision_tp}/{c.decision_tp + c.decision_fp})",
                    f"{_fmt_pct(c.decision_recall)} ({c.decision_tp}/{c.decision_tp + c.decision_fn})",
                    _fmt_pct(c.deadline_accuracy),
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
            "## Limitations & Interpretation",
            "",
            "- **Synthetic data only:** All 5 transcripts were hand-written for testing specific behaviors and do not reflect noisy real-world multi-speaker audio.",
            "- **Small sample size (N = 5):** Precision/recall numbers on 5 short cases are diagnostic indicators, not a general accuracy claim.",
            "- **LLM non-determinism:** Each case was executed once against the live Gemini API; repeated runs may vary slightly.",
            "- **Strict string matching:** Normalized token overlap (`>= 0.50`) and exact normalized deadline comparison penalize valid cross-lingual translations (e.g., Hinglish deadlines vs English ground truth).",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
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
