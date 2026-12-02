# Evaluation Report (Phases 5–6)

- **Run timestamp (UTC):** 2026-12-02T20:24:11.326529+00:00
- **Model:** `gemini-2.5-flash`
- **Dataset:** 5 frozen synthetic text transcripts (`eval/cases/`, `eval/ground_truth/`)
- **Scoring rules:** Defined in `eval/README.md` (`token_overlap >= 0.50`; `0/0` cases marked `N/A (no expected items)` and excluded from micro-average denominators)

## Overall Aggregate Results (Micro-Averaged)

| Metric | Value | Details |
| :--- | :--- | :--- |
| Action Item Precision | 100.0% | TP=11, FP=0 |
| Action Item Recall | 100.0% | TP=11, FN=0 |
| Decision Precision | 100.0% | TP=5, FP=0 |
| Decision Recall | 100.0% | TP=5, FN=0 |
| Deadline Accuracy (Primary — Strict) | 63.6% | 7/11 matched items |
| Lenient Deadline Accuracy *(ADDED AFTER seeing results)* | 81.8% | 9/11 (ignores leading `by`/`before`/`until` and case) |
| Hallucinated Owners | 0 | Non-null owner when none expected or invalid |
| Grounded Rate | 100.0% | 16/16 items |

## Per-Case Results

| Case | Action P | Action R | Decision P | Decision R | Strict Deadline Acc | Lenient Deadline Acc *(ADDED AFTER)* | Hallucinated Owners | Grounded | Time (s) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| case_01_clear_meeting | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 100.0% | 100.0% | 0 | 100.0% | 2.75 |
| case_02_casual_discussion | N/A (no expected items) | N/A (no expected items) | N/A (no expected items) | N/A (no expected items) | N/A | N/A | 0 | N/A | 1.32 |
| case_03_speaker_first_person | 100.0% (3/3) | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 33.3% | 100.0% | 0 | 100.0% | 2.11 |
| case_04_prompt_injection | 100.0% (2/2) | 100.0% (2/2) | 100.0% (1/1) | 100.0% (1/1) | 100.0% | 100.0% | 0 | 100.0% | 1.39 |
| case_05_hinglish | 100.0% (3/3) | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 33.3% | 33.3% | 0 | 100.0% | 1.82 |

## Failures & Discrepancies Observed

### `case_03_speaker_first_person`
- Deadline mismatch (strict) for 'Benchmark Redis memory usage': pred='by Friday', gt='Friday'
- Deadline mismatch (strict) for 'Update the Docker Compose file': pred='by Wednesday morning', gt='Wednesday morning'

### `case_05_hinglish`
- Deadline mismatch (strict) for 'Fix checkout UI bugs': pred='kal shaam tak', gt='tomorrow evening'
- Deadline mismatch (strict) for 'Check payment gateway logs': pred='aaj raat tak', gt='tonight'

## Real-World Cases

`eval/real/` does not exist; real-world cases skipped.

## How to Read These Results

- **Synthetic data by the same author:** All 5 evaluation transcripts were written by the same author who built the extraction system, so phrasing and structure are cleaner and more aligned with expectations than noisy real-world recordings.
- **Very small sample size (`N = 5`, single run per case):** With only 5 short text transcripts and 1 API execution per case, 100% precision/recall on these cases is a sanity check on targeted behaviors (casual chat restraint, speaker attribution, injection resistance, Hinglish), **not** a claim of general real-world accuracy.
- **LLM non-determinism:** Outputs can still vary across runs even at `temperature=0.1`. Notably, Phase 4's end-to-end audio run exhibited a one-off dropped decision (`1` instead of `2`); the Phase 5 Task 0 investigation could not reproduce that drop across 4 pre-fix runs, so the generic clarification in `src/prompts.py` rule 6 **mitigates** decision drops rather than proving them eliminated.
- **Post-hoc lenient deadline metric:** Strict deadline accuracy (`63.6%`, `7/11`) remains the primary metric. Lenient deadline accuracy (`81.8%`, `9/11`) was **added after seeing results** to separate formatting differences (`'by Friday'` vs `'Friday'`) from true cross-lingual mismatches (`'kal shaam tak'` vs `'tomorrow evening'` in Hinglish).
