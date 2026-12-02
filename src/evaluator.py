"""Deterministic evaluation matcher and metrics for meeting analyses (Phases 5–6)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from src.schemas import MeetingAnalysis

STOP_WORDS = {
    "a",
    "an",
    "the",
    "to",
    "for",
    "of",
    "on",
    "in",
    "at",
    "by",
    "and",
    "or",
    "is",
    "are",
    "will",
    "be",
    "we",
    "our",
    "with",
    "about",
    "that",
    "this",
}

DEFAULT_MATCH_THRESHOLD = 0.50
_LENIENT_DEADLINE_PREFIX_RE = re.compile(r"^(?:by|before|until)\s+", re.IGNORECASE)


def normalize_tokens(text: str) -> set[str]:
    """Lowercase, strip punctuation, tokenize, and remove common stop words."""
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    return {tok for tok in cleaned.split() if tok and tok not in STOP_WORDS}


def token_overlap(a: str, b: str) -> float:
    """Compute Dice/F1 token overlap between two strings after normalization."""
    toks_a = normalize_tokens(a)
    toks_b = normalize_tokens(b)
    if not toks_a and not toks_b:
        return 1.0
    if not toks_a or not toks_b:
        return 0.0
    return (2.0 * len(toks_a & toks_b)) / (len(toks_a) + len(toks_b))


def normalize_optional(value: str | None) -> str | None:
    """Normalize optional string values (`owner`, `deadline_text`) for strict comparison."""
    if value is None:
        return None
    cleaned = re.sub(r"[^\w\s]", " ", value.lower())
    collapsed = " ".join(cleaned.split())
    return collapsed or None


def normalize_deadline_lenient(value: str | None) -> str | None:
    """Normalize `deadline_text` while ignoring leading 'by'/'before'/'until' and case."""
    strict = normalize_optional(value)
    if strict is None:
        return None
    stripped = _LENIENT_DEADLINE_PREFIX_RE.sub("", strict).strip()
    return stripped or None


def compute_precision_recall(tp: int, fp: int, fn: int) -> tuple[float | None, float | None]:
    """Compute `(precision, recall)` returning `None` when 0 predicted and 0 expected (`0/0`)."""
    if tp + fp == 0:
        precision: float | None = None if fn == 0 else 0.0
    else:
        precision = tp / (tp + fp)

    if tp + fn == 0:
        recall: float | None = None if fp == 0 else 0.0
    else:
        recall = tp / (tp + fn)

    return precision, recall


@dataclass
class CaseEvalResult:
    """Detailed evaluation metrics and failure diagnostics for one case."""

    case_id: str
    action_tp: int
    action_fp: int
    action_fn: int
    action_precision: float | None
    action_recall: float | None
    decision_tp: int
    decision_fp: int
    decision_fn: int
    decision_precision: float | None
    decision_recall: float | None
    deadline_matched_total: int
    deadline_correct: int
    deadline_accuracy: float | None
    lenient_deadline_correct: int
    lenient_deadline_accuracy: float | None
    hallucinated_owners: int
    grounded_items: int
    total_items: int
    grounded_rate: float | None
    elapsed_seconds: float = 0.0
    failures: list[str] = field(default_factory=list)


@dataclass
class AggregateEvalResult:
    """Micro-averaged aggregate evaluation metrics across all evaluated cases."""

    cases: list[CaseEvalResult]
    action_tp: int
    action_fp: int
    action_fn: int
    action_precision: float | None
    action_recall: float | None
    decision_tp: int
    decision_fp: int
    decision_fn: int
    decision_precision: float | None
    decision_recall: float | None
    deadline_matched_total: int
    deadline_correct: int
    deadline_accuracy: float | None
    lenient_deadline_correct: int
    lenient_deadline_accuracy: float | None
    hallucinated_owners: int
    grounded_items: int
    total_items: int
    grounded_rate: float | None


def _greedy_match(
    candidates: list[tuple[int, int, float]],
) -> list[tuple[int, int, float]]:
    """Select highest-scoring disjoint `(pred_idx, gt_idx, score)` pairs."""
    matched: list[tuple[int, int, float]] = []
    used_pred: set[int] = set()
    used_gt: set[int] = set()
    for p_idx, g_idx, score in sorted(candidates, key=lambda x: x[2], reverse=True):
        if p_idx in used_pred or g_idx in used_gt:
            continue
        used_pred.add(p_idx)
        used_gt.add(g_idx)
        matched.append((p_idx, g_idx, score))
    return matched


def score_case(
    case_id: str,
    analysis: MeetingAnalysis,
    ground_truth: dict[str, Any],
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
    elapsed_seconds: float = 0.0,
) -> CaseEvalResult:
    """Score one `MeetingAnalysis` against frozen ground truth."""
    gt_decisions: list[str] = list(ground_truth.get("decisions", []))
    gt_actions: list[dict[str, Any]] = list(ground_truth.get("action_items", []))
    failures: list[str] = []

    # 1. Decision matching
    dec_candidates: list[tuple[int, int, float]] = []
    for p_idx, pred_d in enumerate(analysis.decisions):
        for g_idx, gt_d in enumerate(gt_decisions):
            ov = token_overlap(pred_d.text, gt_d)
            if ov >= threshold:
                dec_candidates.append((p_idx, g_idx, ov))

    dec_matches = _greedy_match(dec_candidates)
    matched_pred_dec = {p for p, _, _ in dec_matches}
    matched_gt_dec = {g for _, g, _ in dec_matches}
    dec_tp = len(dec_matches)
    dec_fp = len(analysis.decisions) - dec_tp
    dec_fn = len(gt_decisions) - dec_tp
    dec_p, dec_r = compute_precision_recall(dec_tp, dec_fp, dec_fn)

    for idx, pred_d in enumerate(analysis.decisions):
        if idx not in matched_pred_dec:
            failures.append(f"Decision FP: '{pred_d.text}'")
        if not pred_d.grounded:
            failures.append(f"Ungrounded decision: '{pred_d.text}'")
    for idx, gt_d in enumerate(gt_decisions):
        if idx not in matched_gt_dec:
            failures.append(f"Decision FN (missed): '{gt_d}'")

    # 2. Action item matching (same owner AND task token overlap >= threshold)
    act_candidates: list[tuple[int, int, float]] = []
    for p_idx, pred_a in enumerate(analysis.action_items):
        pred_owner = normalize_optional(pred_a.owner)
        for g_idx, gt_a in enumerate(gt_actions):
            gt_owner = normalize_optional(gt_a.get("owner"))
            if pred_owner != gt_owner:
                continue
            ov = token_overlap(pred_a.task, str(gt_a.get("task", "")))
            if ov >= threshold:
                act_candidates.append((p_idx, g_idx, ov))

    act_matches = _greedy_match(act_candidates)
    matched_pred_act = {p: g for p, g, _ in act_matches}
    matched_gt_act = {g for _, g, _ in act_matches}
    act_tp = len(act_matches)
    act_fp = len(analysis.action_items) - act_tp
    act_fn = len(gt_actions) - act_tp
    act_p, act_r = compute_precision_recall(act_tp, act_fp, act_fn)

    # 3. Strict & lenient deadline accuracy on matched items + hallucinated-owner count
    deadline_correct = 0
    lenient_deadline_correct = 0
    for p_idx, g_idx in matched_pred_act.items():
        pred_raw = analysis.action_items[p_idx].deadline_text
        gt_raw = gt_actions[g_idx].get("deadline_text")

        if normalize_optional(pred_raw) == normalize_optional(gt_raw):
            deadline_correct += 1
        else:
            failures.append(
                f"Deadline mismatch (strict) for '{analysis.action_items[p_idx].task}': "
                f"pred={pred_raw!r}, gt={gt_raw!r}"
            )

        if normalize_deadline_lenient(pred_raw) == normalize_deadline_lenient(gt_raw):
            lenient_deadline_correct += 1

    deadline_accuracy = (deadline_correct / act_tp) if act_tp > 0 else None
    lenient_deadline_accuracy = (lenient_deadline_correct / act_tp) if act_tp > 0 else None

    gt_valid_owners = {
        normalize_optional(g.get("owner"))
        for g in gt_actions
        if normalize_optional(g.get("owner")) is not None
    }
    hallucinated_owners = 0
    for p_idx, pred_a in enumerate(analysis.action_items):
        pred_owner_norm = normalize_optional(pred_a.owner)
        if pred_owner_norm is not None:
            if p_idx in matched_pred_act:
                gt_owner_norm = normalize_optional(gt_actions[matched_pred_act[p_idx]].get("owner"))
                if gt_owner_norm is None:
                    hallucinated_owners += 1
                    failures.append(f"Hallucinated owner '{pred_a.owner}' on '{pred_a.task}'")
            elif pred_owner_norm not in gt_valid_owners:
                hallucinated_owners += 1
                failures.append(f"Hallucinated owner '{pred_a.owner}' on unmatched '{pred_a.task}'")

        if p_idx not in matched_pred_act:
            failures.append(
                f"Action item FP: task='{pred_a.task}', owner={pred_a.owner!r}, deadline={pred_a.deadline_text!r}"
            )
        if not pred_a.grounded:
            failures.append(f"Ungrounded action item: '{pred_a.task}'")

    for g_idx, gt_a in enumerate(gt_actions):
        if g_idx not in matched_gt_act:
            failures.append(
                f"Action item FN (missed): task='{gt_a.get('task')}', owner={gt_a.get('owner')!r}"
            )

    total_items = len(analysis.decisions) + len(analysis.action_items)
    grounded_items = (
        sum(1 for d in analysis.decisions if d.grounded)
        + sum(1 for a in analysis.action_items if a.grounded)
    )
    grounded_rate = (grounded_items / total_items) if total_items > 0 else None

    return CaseEvalResult(
        case_id=case_id,
        action_tp=act_tp,
        action_fp=act_fp,
        action_fn=act_fn,
        action_precision=act_p,
        action_recall=act_r,
        decision_tp=dec_tp,
        decision_fp=dec_fp,
        decision_fn=dec_fn,
        decision_precision=dec_p,
        decision_recall=dec_r,
        deadline_matched_total=act_tp,
        deadline_correct=deadline_correct,
        deadline_accuracy=deadline_accuracy,
        lenient_deadline_correct=lenient_deadline_correct,
        lenient_deadline_accuracy=lenient_deadline_accuracy,
        hallucinated_owners=hallucinated_owners,
        grounded_items=grounded_items,
        total_items=total_items,
        grounded_rate=grounded_rate,
        elapsed_seconds=elapsed_seconds,
        failures=failures,
    )


def aggregate_results(case_results: list[CaseEvalResult]) -> AggregateEvalResult:
    """Compute micro-averaged aggregate metrics (excluding 0/0 cases from denominators)."""
    act_tp = sum(c.action_tp for c in case_results)
    act_fp = sum(c.action_fp for c in case_results)
    act_fn = sum(c.action_fn for c in case_results)
    act_p, act_r = compute_precision_recall(act_tp, act_fp, act_fn)

    dec_tp = sum(c.decision_tp for c in case_results)
    dec_fp = sum(c.decision_fp for c in case_results)
    dec_fn = sum(c.decision_fn for c in case_results)
    dec_p, dec_r = compute_precision_recall(dec_tp, dec_fp, dec_fn)

    dl_total = sum(c.deadline_matched_total for c in case_results)
    dl_correct = sum(c.deadline_correct for c in case_results)
    dl_acc = (dl_correct / dl_total) if dl_total > 0 else None

    lenient_dl_correct = sum(c.lenient_deadline_correct for c in case_results)
    lenient_dl_acc = (lenient_dl_correct / dl_total) if dl_total > 0 else None

    hallucinated = sum(c.hallucinated_owners for c in case_results)
    grounded = sum(c.grounded_items for c in case_results)
    total_items = sum(c.total_items for c in case_results)
    grounded_rate = (grounded / total_items) if total_items > 0 else None

    return AggregateEvalResult(
        cases=case_results,
        action_tp=act_tp,
        action_fp=act_fp,
        action_fn=act_fn,
        action_precision=act_p,
        action_recall=act_r,
        decision_tp=dec_tp,
        decision_fp=dec_fp,
        decision_fn=dec_fn,
        decision_precision=dec_p,
        decision_recall=dec_r,
        deadline_matched_total=dl_total,
        deadline_correct=dl_correct,
        deadline_accuracy=dl_acc,
        lenient_deadline_correct=lenient_dl_correct,
        lenient_deadline_accuracy=lenient_dl_acc,
        hallucinated_owners=hallucinated,
        grounded_items=grounded,
        total_items=total_items,
        grounded_rate=grounded_rate,
    )
