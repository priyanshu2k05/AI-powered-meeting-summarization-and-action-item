"""UI smoke tests using `streamlit.testing.v1.AppTest` (Phase 4)."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import src.config as config_mod
import src.summarizer as summarizer_mod
from src.config import PROJECT_ROOT, Settings
from src.schemas import (
    ActionItem,
    Decision,
    GroundingStats,
    MeetingAnalysis,
)

APP_PATH = PROJECT_ROOT / "app" / "main.py"


def test_ui_loads_cleanly_with_missing_api_key_and_offline_parse_works(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        config_mod,
        "get_settings",
        lambda require_api_key=False: Settings(
            gemini_api_key="",
            llm_model="gemini-2.5-flash",
            transcribe_model="gemini-2.5-flash",
            db_path=tmp_path / "ui_missing_key.db",
        ),
    )

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    assert not at.exception
    assert any("GEMINI_API_KEY is missing" in w.value for w in at.warning)
    assert any("Gemini API" in i.value for i in at.info)

    # AI Process buttons must be disabled when API key is missing.
    process_btns = [b for b in at.button if b.key and b.key.startswith("process_")]
    assert len(process_btns) == 3
    assert all(b.disabled for b in process_btns)

    # Offline text parsing still works without an API key.
    at.text_area(key="pasted_transcript_input").set_value("Alice: Offline check works.").run()
    at.button(key="parse_pasted_offline_btn").click().run()
    assert not at.exception
    assert any("Offline Parsed Transcript Preview" in s.value for s in at.subheader)


def test_ui_pasted_text_run_with_mocked_pipeline_displays_results(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "ui_mocked.db"
    settings = Settings(
        gemini_api_key="test-placeholder-key",
        llm_model="gemini-2.5-flash",
        transcribe_model="gemini-2.5-flash",
        db_path=db_path,
    )

    fake_analysis = MeetingAnalysis(
        title="Mocked UI Sync",
        summary="The team launched beta and noted an ungrounded/unassigned task.",
        key_points=["Launch beta"],
        decisions=[
            Decision(
                text="Launch beta on Friday",
                evidence_quote="We decided to launch beta on Friday.",
                grounded=True,
            )
        ],
        action_items=[
            ActionItem(
                task="Email client",
                owner=None,
                deadline_text=None,
                priority="not_stated",
                evidence_quote="Invented quote",
                grounded=False,
                owner_verified=False,
                owner_cleared=True,
            )
        ],
        open_questions=["Who owns client outreach?"],
        next_meeting="Monday at 10",
        grounding_stats=GroundingStats(
            decisions_grounded=1,
            action_items_ungrounded=1,
            owners_cleared=1,
        ),
    )

    monkeypatch.setattr(config_mod, "get_settings", lambda require_api_key=False: settings)
    monkeypatch.setattr(
        summarizer_mod.MeetingSummarizer,
        "_get_client",
        lambda self: (_ for _ in ()).throw(AssertionError("Real Gemini client must not be called")),
    )
    monkeypatch.setattr(
        summarizer_mod.MeetingSummarizer,
        "summarize",
        lambda self, transcript: fake_analysis,
    )

    at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    assert not at.exception

    at.text_area(key="pasted_transcript_input").set_value(
        "Alice: We decided to launch beta on Friday.\nSomeone should email client."
    ).run()
    at.button(key="process_pasted_btn").click().run()

    assert not at.exception
    assert any("Mocked UI Sync" in s.value for s in at.subheader)
    assert any("| Task | Owner |" in m.value and "Unassigned" in m.value for m in at.markdown)
    assert any("evidence quote not found verbatim" in w.value for w in at.warning)
    assert any("cleared" in w.value for w in at.warning)
    assert any("Mocked UI Sync" in b.label for b in at.sidebar.button)

    # Phase 5: verify download buttons exist (at.get("download_button")) and action-item edit persists
    dl_btns = at.get("download_button")
    assert len(dl_btns) == 3

    # Widgets inside st.form are staged and submitted together on form submit.
    at.text_input(key="edit_task_1_0").set_value("Email client ASAP")
    at.button(key="FormSubmitter:edit_actions_form_1-Save Action Items").click().run()
    assert not at.exception
    assert any("Email client ASAP" in m.value and "edited by you" in m.value for m in at.markdown)
