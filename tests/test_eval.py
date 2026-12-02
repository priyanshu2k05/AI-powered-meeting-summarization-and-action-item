"""Offline unit tests for deterministic evaluation scoring functions (Phase 5)."""

from __future__ import annotations

from src.evaluator import aggregate_results, score_case, token_overlap
from src.schemas import ActionItem, Decision, MeetingAnalysis


def test_token_overlap_ignores_stopwords_and_punctuation() -> None:
    assert token_overlap("Fix the login bug!", "fix login bug") == 1.0
    assert token_overlap("Update deployment checklist", "Write migration script") == 0.0


def test_score_case_perfect_and_imperfect_examples() -> None:
    gt = {
        "decisions": ["Launch beta on Friday"],
        "action_items": [
            {"task": "Update deployment checklist", "owner": "Neha", "deadline_text": "Tuesday"},
            {"task": "Notify beta testers", "owner": None, "deadline_text": None},
        ],
    }

    analysis = MeetingAnalysis(
        summary="Summary.",
        decisions=[
            Decision(
                text="Launch the beta on Friday",
                evidence_quote="launch beta on Friday",
                grounded=True,
            )
        ],
        action_items=[
            ActionItem(
                task="Update the deployment checklist",
                owner="Neha",
                deadline_text="Wednesday",  # mismatched deadline
                priority="not_stated",
                evidence_quote="Neha update deployment checklist",
                grounded=True,
                owner_verified=True,
            ),
            ActionItem(
                task="Notify beta testers",
                owner="Ghost",  # hallucinated owner -> breaks owner match & counts as hallucinated
                deadline_text=None,
                priority="not_stated",
                evidence_quote="notify beta testers",
                grounded=False,
                owner_verified=False,
            ),
        ],
    )

    res = score_case("synthetic_eval", analysis, gt)
    assert res.decision_tp == 1
    assert res.decision_fp == 0
    assert res.decision_fn == 0
    assert res.action_tp == 1
    assert res.action_fp == 1
    assert res.action_fn == 1
    assert res.action_precision == 0.5
    assert res.action_recall == 0.5
    assert res.deadline_matched_total == 1
    assert res.deadline_correct == 0
    assert res.deadline_accuracy == 0.0
    assert res.lenient_deadline_accuracy == 0.0
    assert res.hallucinated_owners == 1
    assert res.grounded_items == 2
    assert res.total_items == 3

    agg = aggregate_results([res])
    assert agg.hallucinated_owners == 1
    assert agg.deadline_accuracy == 0.0
    assert agg.lenient_deadline_accuracy == 0.0


def test_score_case_zero_zero_casual_meeting_is_na_and_excluded_from_micro_avg() -> None:
    gt_empty = {"decisions": [], "action_items": []}
    empty_analysis = MeetingAnalysis(summary="Just casual chat.")
    res_empty = score_case("casual", empty_analysis, gt_empty)
    assert res_empty.action_precision is None
    assert res_empty.action_recall is None
    assert res_empty.decision_precision is None
    assert res_empty.decision_recall is None
    assert res_empty.hallucinated_owners == 0
    assert res_empty.grounded_rate is None

    # Check lenient deadline ignores leading "by"/"before"/"until" and case
    gt_with_dl = {
        "decisions": [],
        "action_items": [{"task": "Benchmark Redis", "owner": "Karan", "deadline_text": "Friday"}],
    }
    pred_with_by = MeetingAnalysis(
        summary="Summary.",
        action_items=[
            ActionItem(
                task="Benchmark Redis",
                owner="Karan",
                deadline_text="by friday",
                priority="not_stated",
                evidence_quote="Karan benchmark Redis by friday",
                grounded=True,
                owner_verified=True,
            )
        ],
    )
    res_dl = score_case("dl", pred_with_by, gt_with_dl)
    assert res_dl.deadline_accuracy == 0.0
    assert res_dl.lenient_deadline_accuracy == 1.0

    # Micro-average denominator must NOT be inflated by the 0/0 casual case
    agg = aggregate_results([res_empty, res_dl])
    assert agg.action_tp == 1
    assert agg.action_fp == 0
    assert agg.action_fn == 0
    assert agg.action_precision == 1.0
    assert agg.action_recall == 1.0
