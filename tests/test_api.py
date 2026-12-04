"""Unit and endpoint tests for the Phase R1 FastAPI backend (`server/`)."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from server.app import create_app
from server.evidence import find_evidence_span
from src.config import Settings
from src.pipeline import PipelineError
from src.schemas import (
    ActionItem,
    Decision,
    GroundingStats,
    MeetingAnalysis,
    Transcript,
    TranscriptSegment,
)
from src.storage import save_meeting


def _make_settings(tmp_path: Path, *, api_key: str = "dummy-test-key") -> Settings:
    return Settings(
        gemini_api_key=api_key,
        llm_model="gemini-2.5-flash",
        transcribe_model="gemini-2.5-flash",
        db_path=tmp_path / "meetings.db",
    )


def _seed_sample_meeting(db_path: Path, *, title: str = "Sprint Sync") -> int:
    transcript = Transcript(
        segments=[
            TranscriptSegment(start=0.0, end=5.0, speaker="Priya", text="We decided to launch the beta on July 10."),
            TranscriptSegment(start=5.0, end=12.0, speaker="Rahul", text="Please fix the login bug by Wednesday before the release."),
        ],
        source_type="audio",
        source_name="sprint_sync.wav",
    )
    analysis = MeetingAnalysis(
        title=title,
        summary="Team aligned on July 10 beta launch and login bug fix.",
        key_points=["Beta launch set for July 10", "Login bug targeted before Wednesday"],
        decisions=[
            Decision(
                text="Launch the beta on July 10",
                evidence_quote="We decided to launch the beta on July 10.",
                grounded=True,
            ),
            Decision(
                text="Ungrounded hypothetical decision",
                evidence_quote="This sentence does not appear anywhere",
                grounded=False,
            ),
        ],
        action_items=[
            ActionItem(
                task="Fix the login bug",
                owner="Rahul",
                deadline_text="Wednesday",
                priority="high",
                evidence_quote="Please fix the login bug by Wednesday",
                grounded=True,
                owner_verified=True,
            ),
            ActionItem(
                task="Verify ungrounded follow-up",
                owner=None,
                deadline_text=None,
                priority="not_stated",
                evidence_quote="Completely absent quote",
                grounded=False,
                owner_verified=False,
                owner_cleared=True,
            ),
        ],
        open_questions=["Do we need extra QA capacity?"],
        next_meeting="Friday 10 AM",
        grounding_stats=GroundingStats(
            decisions_grounded=1,
            decisions_ungrounded=1,
            action_items_grounded=1,
            action_items_ungrounded=1,
            owners_verified=1,
            owners_cleared=1,
        ),
    )
    return save_meeting(
        transcript=transcript,
        analysis=analysis,
        llm_model="gemini-2.5-flash",
        transcribe_model="gemini-2.5-flash",
        title=title,
        db_path=db_path,
    )


class _FakePipeline:
    """Deterministic pipeline stub returning a saved meeting ID."""

    def __init__(
        self,
        db_path: Path,
        *,
        gate: threading.Event | None = None,
        error: Exception | None = None,
    ) -> None:
        self.db_path = db_path
        self.gate = gate
        self.error = error
        self.last_audio_path: Path | None = None
        self.last_source_name: str | None = None

    def process_audio(self, path: str | Path, *, source_name: str | None = None, on_progress: Any = None) -> int:
        self.last_audio_path = Path(path)
        self.last_source_name = source_name
        if on_progress:
            on_progress("Transcribing")
        if self.gate is not None:
            self.gate.wait(timeout=5.0)
        if self.error is not None:
            raise self.error
        if on_progress:
            on_progress("Analyzing")
            on_progress("Saving")
        return _seed_sample_meeting(self.db_path, title=f"Audio: {source_name}")

    def process_text(
        self,
        source: str | Path,
        kind: str,
        *,
        source_name: str | None = None,
        on_progress: Any = None,
    ) -> int:
        if on_progress:
            on_progress("Transcribing")
        if self.gate is not None:
            self.gate.wait(timeout=5.0)
        if self.error is not None:
            raise self.error
        if on_progress:
            on_progress("Analyzing")
            on_progress("Saving")
        return _seed_sample_meeting(self.db_path, title=f"Text ({kind}): {source_name}")


def _poll_until_settled(client: TestClient, job_id: str, timeout: float = 3.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        body = resp.json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not settle within {timeout}s")


def test_health_and_cors_allowlist(tmp_path: Path) -> None:
    app_ok = create_app(settings=_make_settings(tmp_path, api_key="dummy-key"), db_path=tmp_path / "m.db")
    client = TestClient(app_ok)

    resp = client.get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert resp.status_code == 200
    assert resp.json() == {
        "ok": True,
        "api_key_configured": True,
        "max_audio_mb": 15,
        "version": "2.0.0-dev",
    }
    assert resp.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"

    blocked_origin = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert blocked_origin.status_code == 200
    assert "access-control-allow-origin" not in blocked_origin.headers

    app_no_key = create_app(settings=_make_settings(tmp_path, api_key=""), db_path=tmp_path / "m2.db")
    no_key_resp = TestClient(app_no_key).get("/api/health")
    assert no_key_resp.status_code == 200
    assert no_key_resp.json()["api_key_configured"] is False


def test_evidence_span_exact_fuzzy_and_ungrounded() -> None:
    text = (
        "Priya: We decided to launch the beta on July 10.\n"
        "Rahul: Please fix the login bug by Wednesday!"
    )

    exact = find_evidence_span("We decided to launch the beta on July 10.", text, grounded=True)
    assert exact is not None
    assert "launch the beta on July 10" in text[exact.start : exact.end]

    fuzzy = find_evidence_span("Please fix login bug by Wednesday", text, grounded=True)
    assert fuzzy is not None
    assert "fix the login bug by Wednesday" in text[fuzzy.start : fuzzy.end]

    ungrounded = find_evidence_span("We decided to launch the beta on July 10.", text, grounded=False)
    assert ungrounded is None

    manual = find_evidence_span("(Added manually by user)", text, grounded=False)
    assert manual is None


def test_meetings_crud_and_action_items_integrity(tmp_path: Path) -> None:
    db_path = tmp_path / "meetings.db"
    meeting_id = _seed_sample_meeting(db_path)

    app = create_app(settings=_make_settings(tmp_path), db_path=db_path)
    client = TestClient(app)

    list_resp = client.get("/api/meetings")
    assert list_resp.status_code == 200
    rows = list_resp.json()
    assert len(rows) == 1
    assert rows[0]["id"] == meeting_id
    assert rows[0]["title"] == "Sprint Sync"

    detail_resp = client.get(f"/api/meetings/{meeting_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["transcript"]["full_text"].startswith("Priya:")
    assert detail["analysis"]["decisions"][0]["evidence_span"] is not None
    assert detail["analysis"]["decisions"][1]["evidence_span"] is None
    assert detail["analysis"]["action_items"][0]["evidence_span"] is not None
    assert detail["analysis"]["action_items"][1]["evidence_span"] is None

    # Empty task is rejected with 400
    bad_edit = client.put(
        f"/api/meetings/{meeting_id}/action-items",
        json={"items": [{"source_index": 0, "task": "   ", "priority": "high"}]},
    )
    assert bad_edit.status_code == 400
    assert bad_edit.json()["code"] == "invalid_request"

    # Forge-attempt payload with extra grounded/evidence_quote fields is ignored;
    # item 0 edited, item 1 deleted, two new manual items added.
    put_resp = client.put(
        f"/api/meetings/{meeting_id}/action-items",
        json={
            "items": [
                {
                    "source_index": 0,
                    "task": "Fix the critical login bug",
                    "owner": "Rahul",
                    "deadline_text": "Thursday",
                    "priority": "high",
                    "grounded": False,
                    "evidence_quote": "FORGED",
                },
                {
                    "source_index": None,
                    "task": "Share QA checklist",
                    "owner": None,
                    "deadline_text": "Friday",
                    "priority": "medium",
                    "grounded": True,
                },
                {
                    "source_index": None,
                    "task": "Schedule release dry-run",
                    "owner": "Priya",
                    "deadline_text": None,
                    "priority": "low",
                },
            ]
        },
    )
    assert put_resp.status_code == 200
    updated_items = put_resp.json()["analysis"]["action_items"]
    assert len(updated_items) == 3

    assert updated_items[0]["task"] == "Fix the critical login bug"
    assert updated_items[0]["grounded"] is True
    assert updated_items[0]["evidence_quote"] == "Please fix the login bug by Wednesday"
    assert updated_items[0]["user_edited"] is True
    assert updated_items[0]["evidence_span"] is not None

    assert updated_items[1]["task"] == "Share QA checklist"
    assert updated_items[1]["grounded"] is False
    assert updated_items[1]["evidence_quote"] == "(Added manually by user)"
    assert updated_items[1]["evidence_span"] is None

    assert updated_items[2]["task"] == "Schedule release dry-run"
    assert updated_items[2]["owner"] == "Priya"
    assert updated_items[2]["grounded"] is False

    # Export md / pdf / json + invalid format
    md_resp = client.get(f"/api/meetings/{meeting_id}/export?format=md")
    assert md_resp.status_code == 200
    assert "text/markdown" in md_resp.headers["content-type"]
    assert "Fix the critical login bug" in md_resp.text

    pdf_resp = client.get(f"/api/meetings/{meeting_id}/export?format=pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    json_resp = client.get(f"/api/meetings/{meeting_id}/export?format=json")
    assert json_resp.status_code == 200
    assert "application/json" in json_resp.headers["content-type"]
    assert '"Fix the critical login bug"' in json_resp.text

    bad_fmt = client.get(f"/api/meetings/{meeting_id}/export?format=docx")
    assert bad_fmt.status_code == 400
    assert bad_fmt.json()["code"] == "invalid_export_format"

    # Delete meeting and confirm 404 thereafter
    del_resp = client.delete(f"/api/meetings/{meeting_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True, "id": meeting_id}

    missing_resp = client.get(f"/api/meetings/{meeting_id}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["code"] == "meeting_not_found"


def test_text_job_json_and_multipart_and_validation(tmp_path: Path) -> None:
    db_path = tmp_path / "meetings.db"
    fake = _FakePipeline(db_path)

    app = create_app(
        settings=_make_settings(tmp_path),
        db_path=db_path,
        pipeline_factory=lambda _s, _d: fake,
    )
    client = TestClient(app)

    # Empty JSON text rejected before queueing
    empty_resp = client.post("/api/jobs/text", json={"text": "   "})
    assert empty_resp.status_code == 400
    assert empty_resp.json()["code"] == "empty_input"

    # Valid pasted JSON job succeeds
    created = client.post(
        "/api/jobs/text",
        json={"text": "Alice: Ship v2 tomorrow.", "source_name": "standup.txt"},
    )
    assert created.status_code == 202
    job_id = created.json()["job_id"]
    settled = _poll_until_settled(client, job_id)
    assert settled["status"] == "done"
    assert isinstance(settled["meeting_id"], int)

    # Multipart .vtt upload succeeds and missing key blocks queueing
    vtt_created = client.post(
        "/api/jobs/text",
        files={"file": ("notes.vtt", b"WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nAlice: Done.\n", "text/vtt")},
    )
    assert vtt_created.status_code == 202
    vtt_settled = _poll_until_settled(client, vtt_created.json()["job_id"])
    assert vtt_settled["status"] == "done"

    bad_ext = client.post(
        "/api/jobs/text",
        files={"file": ("notes.exe", b"nope", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["code"] == "unsupported_file_type"

    app_no_key = create_app(
        settings=_make_settings(tmp_path, api_key=""),
        db_path=db_path,
        pipeline_factory=lambda _s, _d: fake,
    )
    no_key_job = TestClient(app_no_key).post("/api/jobs/text", json={"text": "Alice: Hi"})
    assert no_key_job.status_code == 400
    assert no_key_job.json()["code"] == "missing_api_key"


def test_audio_job_validation_streaming_413_and_conflict_409(tmp_path: Path, monkeypatch: Any) -> None:
    db_path = tmp_path / "meetings.db"
    gate = threading.Event()
    fake = _FakePipeline(db_path, gate=gate)

    app = create_app(
        settings=_make_settings(tmp_path),
        db_path=db_path,
        pipeline_factory=lambda _s, _d: fake,
    )
    client = TestClient(app)

    # Unsupported extension rejected
    bad_audio = client.post(
        "/api/jobs/audio",
        files={"file": ("clip.exe", b"1234", "application/octet-stream")},
    )
    assert bad_audio.status_code == 400
    assert bad_audio.json()["code"] == "unsupported_file_type"

    # Empty audio rejected
    empty_audio = client.post(
        "/api/jobs/audio",
        files={"file": ("clip.wav", b"", "audio/wav")},
    )
    assert empty_audio.status_code == 400
    assert empty_audio.json()["code"] == "empty_input"

    # Streaming byte limit (patched to 64 bytes in test for speed) returns 413 regardless of header
    monkeypatch.setattr("server.routes.DEFAULT_MAX_AUDIO_BYTES", 64)
    big_audio = client.post(
        "/api/jobs/audio",
        files={"file": ("big.wav", b"a" * 128, "audio/wav")},
    )
    assert big_audio.status_code == 413
    assert big_audio.json()["code"] == "file_too_large"

    # Concurrent second job rejected with 409 while first job runs
    monkeypatch.setattr("server.routes.DEFAULT_MAX_AUDIO_BYTES", 1024 * 1024)
    first = client.post(
        "/api/jobs/audio",
        files={"file": ("../odd path/clip.wav", b"RIFFDATA", "audio/wav")},
    )
    assert first.status_code == 202
    first_id = first.json()["job_id"]

    second = client.post("/api/jobs/text", json={"text": "Alice: Concurrent request"})
    assert second.status_code == 409
    assert second.json()["code"] == "job_in_progress"

    gate.set()
    settled = _poll_until_settled(client, first_id)
    assert settled["status"] == "done"
    assert fake.last_source_name == "clip.wav"
    assert fake.last_audio_path is not None
    # Temp directory must be deleted once the background job completes
    assert not fake.last_audio_path.parent.exists()


def test_job_failure_mapping_and_ttl_expiry(tmp_path: Path) -> None:
    db_path = tmp_path / "meetings.db"
    failing = _FakePipeline(
        db_path,
        error=PipelineError("Could not reach the Gemini API. Check your internet connection."),
    )
    app = create_app(
        settings=_make_settings(tmp_path),
        db_path=db_path,
        pipeline_factory=lambda _s, _d: failing,
        job_ttl_seconds=0.05,
    )
    client = TestClient(app)

    created = client.post("/api/jobs/text", json={"text": "Alice: Test offline."})
    assert created.status_code == 202
    job_id = created.json()["job_id"]
    settled = _poll_until_settled(client, job_id)
    assert settled["status"] == "failed"
    assert settled["error"] == {
        "code": "network_error",
        "message": "Could not reach the Gemini API. Check your internet connection.",
    }

    time.sleep(0.08)
    expired = client.get(f"/api/jobs/{job_id}")
    assert expired.status_code == 404
    assert expired.json()["code"] == "job_not_found"


def test_corrupted_db_row_and_spa_static_isolation(tmp_path: Path) -> None:
    db_path = tmp_path / "corrupt.db"
    meeting_id = _seed_sample_meeting(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("UPDATE meetings SET analysis_json = ? WHERE id = ?", ("{bad json", meeting_id))
        conn.commit()

    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>App Shell</body></html>", encoding="utf-8")
    (dist_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    app = create_app(
        settings=_make_settings(tmp_path),
        db_path=db_path,
        frontend_dist=dist_dir,
    )
    client = TestClient(app)

    corrupt_resp = client.get(f"/api/meetings/{meeting_id}")
    assert corrupt_resp.status_code == 500
    assert corrupt_resp.json()["code"] == "corrupted_record"

    # SPA fallback works for routes, static asset serves cleanly, unknown /api returns JSON 404
    assert client.get("/").status_code == 200
    assert "App Shell" in client.get("/meetings/123").text
    assert client.get("/assets/app.js").status_code == 200

    unknown_api = client.get("/api/does-not-exist")
    assert unknown_api.status_code == 404
    assert unknown_api.json()["code"] == "not_found"
