import json
from pathlib import Path
from unittest.mock import patch

from jobpilot.cli import run_once
from jobpilot.store import Store


def setup_case(tmp_path):
    profile = {"name": "Test Applicant", "answers": [{"labels": ["Email"], "value": "test@example.test"}]}
    master = {"name": "Test Applicant", "contact": ["test@example.test"],
              "education": [{"credential": "BSc", "school": "Test University"}]}
    (tmp_path / "profile.json").write_text(json.dumps(profile))
    (tmp_path / "master.json").write_text(json.dumps(master))
    config = {"profile": "profile.json", "master_resume": "master.json", "eligibility_model": "test-model",
              "daily_limit": 5, "state_dir": "state"}
    job = {"id": "test:one", "title": "Software Intern Fall 2028", "company": "Test",
           "url": "https://jobs.example.test/one"}
    store = Store(tmp_path / "jobs.db")
    store.upsert_jobs([job])
    return config, job, store


def test_needs_review_never_generates_or_opens_application(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    config, job, store = setup_case(tmp_path)
    with store, patch("jobpilot.cli.sync", return_value={job["id"]: job}), \
            patch("jobpilot.eligibility.assess", return_value={"decision": "needs_review", "reasons": ["Unknown work authorization"], "evidence": []}), \
            patch("jobpilot.resume.prepare_resume") as resume, patch("jobpilot.browser.apply_job") as browser:
        run_once(config, tmp_path / "config.json", store)
        resume.assert_not_called()
        browser.assert_not_called()
        assert store.list_jobs()[0]["status"] == "blocked"
        assert store.attempts_today() == 1


def test_closed_job_not_in_current_scan_is_not_attempted(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    config, _, store = setup_case(tmp_path)
    with store, patch("jobpilot.cli.sync", return_value={}), patch("jobpilot.eligibility.assess") as assess:
        run_once(config, tmp_path / "config.json", store)
        assess.assert_not_called()
        assert store.attempts_today() == 0


def test_preview_does_not_claim_real_application_or_consume_cap(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    config, job, store = setup_case(tmp_path)
    with store, patch("jobpilot.cli.sync", return_value={job["id"]: job}), \
            patch("jobpilot.eligibility.assess", return_value={"decision": "eligible", "reasons": ["Compatible"], "evidence": []}), \
            patch("jobpilot.resume.prepare_resume", return_value=Path("fixture.docx")), \
            patch("jobpilot.browser.apply_job", return_value={"status": "preview", "reason": "Before submit"}) as browser:
        run_once(config, tmp_path / "config.json", store, preview=True)
        assert browser.call_args.kwargs["dry_run"] is True
        assert store.attempts_today() == 0
        assert store.list_jobs()[0]["status"] == "pending"
