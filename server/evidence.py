"""Deterministic transcript evidence span locator (Phase R1).

Maps an item's `evidence_quote` to exact `[start, end)` character offsets in
`transcript.full_text` using the same normalization and fuzzy threshold rules
as `src.summarizer.is_quote_grounded`.
"""

from __future__ import annotations

import difflib
import re

from server.schemas import EvidenceSpan
from src.summarizer import FUZZY_GROUNDING_THRESHOLD, normalize_for_matching

_WORD_TOKEN_RE = re.compile(r"\w+")


def find_evidence_span(
    evidence_quote: str,
    transcript_text: str,
    *,
    grounded: bool = True,
    threshold: float = FUZZY_GROUNDING_THRESHOLD,
) -> EvidenceSpan | None:
    """Locate `[start, end)` in `transcript_text` matching `evidence_quote`.

    Returns `None` when the quote is ungrounded, empty, manually added, or does
    not meet the similarity threshold.
    """
    if not grounded:
        return None

    quote_norm = normalize_for_matching(evidence_quote)
    if not quote_norm:
        return None

    tokens = [
        (match.group(0).lower(), match.start(), match.end())
        for match in _WORD_TOKEN_RE.finditer(transcript_text)
    ]
    if not tokens:
        return None

    q_words = quote_norm.split()
    t_words = [tok[0] for tok in tokens]
    n = len(q_words)

    if len(t_words) <= n:
        transcript_norm = " ".join(t_words)
        if (
            quote_norm in transcript_norm
            or difflib.SequenceMatcher(None, quote_norm, transcript_norm).ratio() >= threshold
        ):
            return EvidenceSpan(start=tokens[0][1], end=tokens[-1][2])
        return None

    # 1. Exact normalized word-sequence match (fast path).
    for idx in range(0, len(t_words) - n + 1):
        if t_words[idx : idx + n] == q_words:
            return EvidenceSpan(start=tokens[idx][1], end=tokens[idx + n - 1][2])

    # 2. Best sliding word window meeting the grounding similarity threshold.
    min_win = max(1, n - 1)
    max_win = min(len(t_words), n + 1)
    best_ratio = 0.0
    best_span: tuple[int, int] | None = None

    matcher = difflib.SequenceMatcher(None, b=quote_norm)
    for win_size in range(min_win, max_win + 1):
        for idx in range(0, len(t_words) - win_size + 1):
            window = " ".join(t_words[idx : idx + win_size])
            matcher.set_seq1(window)
            if matcher.quick_ratio() < threshold:
                continue
            ratio = matcher.ratio()
            if ratio >= threshold and ratio > best_ratio:
                best_ratio = ratio
                best_span = (tokens[idx][1], tokens[idx + win_size - 1][2])

    if best_span is not None:
        return EvidenceSpan(start=best_span[0], end=best_span[1])

    # 3. Substring fallback across punctuation/partial word boundaries.
    joined = " ".join(t_words)
    sub_idx = joined.find(quote_norm)
    if sub_idx != -1:
        sub_end = sub_idx + len(quote_norm)
        pos = 0
        start_char: int | None = None
        end_char: int | None = None
        for word, w_start, w_end in tokens:
            token_end = pos + len(word)
            if token_end > sub_idx and pos < sub_end:
                if start_char is None:
                    start_char = w_start
                end_char = w_end
            pos = token_end + 1
        if start_char is not None and end_char is not None:
            return EvidenceSpan(start=start_char, end=end_char)

    return None
