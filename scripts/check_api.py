"""API smoke test script (Phase 1).

Loads GEMINI_API_KEY from `.env` via `src.config`, lists available models for
the configured key, and performs one minimal text generation call.
Never prints or logs the API key.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is importable when running `python scripts/check_api.py`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from google import genai

from src.config import get_settings


def main() -> int:
    settings = get_settings(require_api_key=True)
    client = genai.Client(api_key=settings.gemini_api_key)

    generate_models: list[str] = []
    for model in client.models.list():
        actions = model.supported_actions or []
        if "generateContent" in actions and model.name:
            # Normalize `models/<id>` -> `<id>` for readability and SDK calls.
            short_name = model.name.removeprefix("models/")
            generate_models.append(short_name)

    print(f"Available generateContent models ({len(generate_models)}):")
    for name in generate_models:
        print(f"  - {name}")

    if not generate_models:
        print("No models supporting generateContent were returned for this key.")
        return 1

    # Use LLM_MODEL from .env if set; otherwise choose a fast Gemini model from the list.
    chosen_model = settings.llm_model
    if not chosen_model:
        preferred = [
            m for m in generate_models
            if "gemini" in m.lower() and ("flash" in m.lower() or "hydrogen" in m.lower())
        ]
        chosen_model = preferred[0] if preferred else generate_models[0]

    response = client.models.generate_content(
        model=chosen_model,
        contents="Reply with exactly: API_OK",
    )

    print(f"Model used: {chosen_model}")
    print(f"Response text: {(response.text or '').strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
