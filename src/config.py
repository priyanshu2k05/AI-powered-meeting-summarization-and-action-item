"""Application configuration loader.

Loads environment variables from the project root `.env` file and exposes
typed settings for transcription, summarization, storage, and logging.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Project root directory (parent of `src/`).
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
DATA_DIR = PROJECT_ROOT / "data"

# Load `.env` once if present; existing process env vars take precedence.
load_dotenv(dotenv_path=ENV_PATH, override=False)


# Verified default model from Phase 1 `scripts/check_api.py` live check.
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
# Default character threshold above which transcripts are chunked.
# gemini-2.5-flash supports 1,048,576 input tokens (~3.5-4M+ chars) and 65,536
# output tokens. 400,000 chars (~100k-160k tokens even conservatively) handles
# typical 1-4 hour meetings in one call while leaving >850k tokens margin for
# prompt/schema/output; chunking remains active for exceptional transcripts.
DEFAULT_CHUNK_CHAR_LIMIT = 400_000


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables."""

    gemini_api_key: str
    llm_model: str
    transcribe_model: str
    db_path: Path
    chunk_char_limit: int = DEFAULT_CHUNK_CHAR_LIMIT

    def require_api_key(self) -> str:
        """Return the Gemini API key or raise a clear configuration error."""
        if not self.gemini_api_key:
            raise ValueError(
                "GEMINI_API_KEY is missing. Set it in your local `.env` file "
                "(see `.env.example` for the expected variables)."
            )
        return self.gemini_api_key


def get_settings(require_api_key: bool = False) -> Settings:
    """Load settings from environment variables.

    Args:
        require_api_key: When True, immediately validate that GEMINI_API_KEY
            is non-empty and raise ValueError with setup instructions if not.
    """
    load_dotenv(dotenv_path=ENV_PATH, override=False)

    raw_chunk_limit = os.getenv("CHUNK_CHAR_LIMIT", "").strip()
    try:
        chunk_char_limit = int(raw_chunk_limit) if raw_chunk_limit else DEFAULT_CHUNK_CHAR_LIMIT
    except ValueError as exc:
        raise ValueError(
            f"CHUNK_CHAR_LIMIT must be a positive integer, got '{raw_chunk_limit}'."
        ) from exc
    if chunk_char_limit <= 0:
        raise ValueError(
            f"CHUNK_CHAR_LIMIT must be a positive integer, got {chunk_char_limit}."
        )

    settings = Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "").strip() or DEFAULT_GEMINI_MODEL,
        transcribe_model=os.getenv("TRANSCRIBE_MODEL", "").strip() or DEFAULT_GEMINI_MODEL,
        db_path=DATA_DIR / "meetings.db",
        chunk_char_limit=chunk_char_limit,
    )

    if require_api_key:
        settings.require_api_key()

    return settings
