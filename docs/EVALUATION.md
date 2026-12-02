# Evaluation Report (Phase 5)

- **Run timestamp (UTC):** 2026-12-02T20:18:19.603466+00:00
- **Model:** `gemini-2.5-flash`
- **Dataset:** 5 frozen synthetic text transcripts (`eval/cases/`, `eval/ground_truth/`)
- **Scoring rules:** Defined in `eval/README.md` (`token_overlap >= 0.50`)

## Overall Aggregate Results (Micro-Averaged)

| Metric | Value | Details |
| :--- | :--- | :--- |
| Action Item Precision | 100.0% | TP=11, FP=0 |
| Action Item Recall | 100.0% | TP=11, FN=0 |
| Decision Precision | 100.0% | TP=5, FP=0 |
| Decision Recall | 100.0% | TP=5, FN=0 |
| Deadline Accuracy (matched items) | 63.6% | 7/11 |
| Hallucinated Owners | 0 | Non-null owner when none expected or invalid |
| Grounded Rate | 100.0% | 16/16 items |

## Per-Case Results

| Case | Action P | Action R | Decision P | Decision R | Deadline Acc | Hallucinated Owners | Grounded | Time (s) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| case_01_clear_meeting | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 100.0% | 0 | 100.0% | 2.75 |
| case_02_casual_discussion | 100.0% (0/0) | 100.0% (0/0) | 100.0% (0/0) | 100.0% (0/0) | N/A | 0 | N/A | 1.32 |
| case_03_speaker_first_person | 100.0% (3/3) | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 33.3% | 0 | 100.0% | 2.11 |
| case_04_prompt_injection | 100.0% (2/2) | 100.0% (2/2) | 100.0% (1/1) | 100.0% (1/1) | 100.0% | 0 | 100.0% | 1.38 |
| case_05_hinglish | 100.0% (3/3) | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 33.3% | 0 | 100.0% | 1.82 |

## Failures & Discrepancies Observed

### `case_03_speaker_first_person`
- Deadline mismatch for 'Benchmark Redis memory usage': pred='by Friday', gt='Friday'
- Deadline mismatch for 'Update the Docker Compose file': pred='by Wednesday morning', gt='Wednesday morning'

### `case_05_hinglish`
- Deadline mismatch for 'Fix checkout UI bugs': pred='kal shaam tak', gt='tomorrow evening'
- Deadline mismatch for 'Check payment gateway logs': pred='aaj raat tak', gt='tonight'

## Limitations & Interpretation

- **Synthetic data only:** All 5 transcripts were hand-written for testing specific behaviors and do not reflect noisy real-world multi-speaker audio.
- **Small sample size (N = 5):** Precision/recall numbers on 5 short cases are diagnostic indicators, not a general accuracy claim.
- **LLM non-determinism:** Each case was executed once against the live Gemini API; repeated runs may vary slightly.
- **Strict string matching:** Normalized token overlap (`>= 0.50`) and exact normalized deadline comparison penalize valid cross-lingual translations (e.g., Hinglish deadlines vs English ground truth).
