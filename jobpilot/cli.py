"""Personal application worker. Run with python -m jobpilot --help."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from .discovery import DiscoveryError, discover, filter_jobs
from .store import Store


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve(config_path, value):
    path = Path(value).expanduser()
    return path if path.is_absolute() else config_path.parent / path


def sync(config, store):
    from .amazon import discover_amazon
    from .native import discover_native
    sources = config.get("boards", []) + config.get("sources", [])
    if not sources:
        raise ValueError("Configure at least one company career source before discovering roles")
    jobs, errors, reports = [], [], []
    standard = [s for s in sources if s.get("provider") in {"greenhouse", "lever", "ashby"}]
    if standard:
        try:
            found = discover(standard)
            jobs.extend(found)
            reports.append({"type": "ats", "jobs": len(found), "status": "ok"})
        except DiscoveryError as exc:
            jobs.extend(exc.jobs)
            errors.extend(exc.errors)
            reports.append({"type": "ats", "jobs": len(exc.jobs), "status": "partial_or_failed"})
    for source in sources:
        if source in standard:
            continue
        try:
            if source.get("provider") == "amazon":
                found = discover_amazon(source)
            elif source.get("provider") == "native":
                found = discover_native(source)
            else:
                raise ValueError(f"Unknown source provider: {source.get('provider')}")
            jobs.extend(found)
            reports.append({"company": source["company"], "jobs": len(found), "status": "ok", "scope": "bounded scan"})
        except Exception as exc:
            jobs.extend(getattr(exc, "jobs", []))
            errors.append(f"{source.get('company')}: {exc}")
            reports.append({"company": source.get("company"), "status": "partial_or_failed", "reason": str(exc)})
    store.upsert_jobs(jobs)
    for error in errors:
        print(f"Discovery warning: {error}", file=sys.stderr)
    if not jobs and errors:
        raise RuntimeError("All configured boards failed; no applications will run")
    matched = filter_jobs(jobs, config.get("policy", {}))
    print(json.dumps({"open_jobs_seen": len(jobs), "matching_roles": len(matched), "source_errors": len(errors), "sources": reports}))
    return {j["id"]: j for j in matched}


def validate_application_config(config, config_path):
    from .resume import _validate_master
    profile = read_json(resolve(config_path, config["profile"]))
    master = read_json(resolve(config_path, config["master_resume"]))
    _validate_master(master)
    if profile.get("name") != master.get("name"):
        raise ValueError("Application profile and master resume names do not match")
    if not isinstance(profile.get("answers"), list) or not profile["answers"]:
        raise ValueError("Application profile needs saved answers")
    for rule in profile["answers"]:
        if not isinstance(rule, dict) or not rule.get("labels") or "value" not in rule:
            raise ValueError("Every saved answer needs labels and value")
    if (config.get("eligibility_model") or config.get("resume_model") or config.get("browser", {}).get("navigation_model")) and not os.environ.get("ANTHROPIC_API_KEY"):
        raise ValueError("Set ANTHROPIC_API_KEY for configured Claude models, or leave model fields null")
    return profile, master


def run_once(config, config_path, store, *, preview=False, job_id=None):
    from .browser import apply_job
    from .eligibility import assess
    from .resume import prepare_resume
    profile, master = validate_application_config(config, config_path)
    if not preview and not config.get("eligibility_model"):
        raise ValueError("Configure eligibility_model before unattended submissions so dates and mandatory qualifications are checked")
    current = sync(config, store)  # Re-fetch before every batch; closed/stale jobs cannot enter it.
    state = resolve(config_path, config.get("state_dir", ".jobpilot"))
    limit = config.get("daily_limit", 5)
    if type(limit) is not int or not 0 < limit <= 100:
        raise ValueError("daily_limit must be an integer between 1 and 100")
    browser = dict(config.get("browser", {}))
    if browser.get("storage_state"):
        browser["storage_state"] = str(resolve(config_path, browser["storage_state"]))
    processed = 0
    for stored in store.pending():
        if stored["id"] not in current or (job_id and stored["id"] != job_id):
            continue
        job = current[stored["id"]]
        if not preview and not store.claim(job["id"], daily_limit=limit):
            continue
        key = hashlib.sha256(job["id"].encode()).hexdigest()[:16]
        directory = state / ("previews" if preview else "applications") / key
        try:
            assessment = assess(job, profile, master, config["eligibility_model"]) if config.get("eligibility_model") else None
            if assessment and assessment["decision"] != "eligible":
                result = {"status": "blocked", "reason": "Eligibility: " + "; ".join(assessment["reasons"]),
                          "assessment": assessment}
            else:
                resume_path = prepare_resume(master, job, directory, model=config.get("resume_model"))
                result = apply_job(job, resume_path, profile, browser, directory, dry_run=preview)
                result["assessment"] = assessment
        except Exception as exc:
            result = {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
        if not preview:
            store.finish(job["id"], result["status"], result)
        print(json.dumps({"job": job["title"], "company": job["company"], "url": job["url"],
                          "status": result["status"], "reason": result["reason"],
                          "missing_answers": result.get("missing_answers", [])}, ensure_ascii=False))
        processed += 1
        if preview or processed >= limit:
            break
    if not processed:
        print("No unattempted currently open roles match the configured filters (or the daily cap was reached).")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discover internships and submit applications through employer websites.")
    parser.add_argument("--config", default="jobpilot.local.json", help="Private local config (paths relative to this file)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("discover", help="Read current listings from configured employer career sites and feeds")
    commands.add_parser("status", help="Print application history and missing answers")
    commands.add_parser("check", help="Validate the local resume and saved application answers")
    for name, help_text in (("run", "Discover, tailor, fill, and actually submit without per-job prompts"),
                            ("preview", "Fill the first matching application and stop before form submission")):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("--job-id", help="Limit this run to one known job ID")
    watch = commands.add_parser("watch", help="Run unattended while this process stays running")
    watch.add_argument("--interval-minutes", type=int, default=120)
    args = parser.parse_args(argv)
    config_path = Path(args.config).expanduser().resolve()
    try:
        config = read_json(config_path)
        state = resolve(config_path, config.get("state_dir", ".jobpilot"))
        state.mkdir(parents=True, exist_ok=True)
        os.chmod(state, 0o700)
        with Store(state / "jobs.sqlite3", timezone=config.get("timezone", "America/Edmonton")) as store:
            if args.command == "discover":
                jobs = sync(config, store)
                for job in jobs.values():
                    print(json.dumps({k:job.get(k) for k in ("id", "title", "company", "location", "url", "published_at", "published_at_kind")}))
            elif args.command == "status":
                for job in store.list_jobs():
                    print(json.dumps({k: job.get(k) for k in ("id", "title", "company", "status", "first_seen_at", "details")}))
            elif args.command == "check":
                profile, _ = validate_application_config(config, config_path)
                print(json.dumps({"profile_valid": True, "saved_answer_rules": len(profile["answers"]),
                                  "availability": profile.get("availability", {}),
                                  "note": "Unrecognized form questions are queued, never guessed."}))
            elif args.command in {"run", "preview"}:
                run_once(config, config_path, store, preview=args.command == "preview", job_id=args.job_id)
            else:
                if args.interval_minutes < 5:
                    raise ValueError("Watch interval must be at least five minutes")
                while True:
                    try:
                        run_once(config, config_path, store)
                    except Exception as exc:
                        print(f"Worker error: {exc}", file=sys.stderr)
                    time.sleep(args.interval_minutes * 60)
    except KeyboardInterrupt:
        print("Worker stopped. Interrupted attempts remain reserved to prevent duplicate submissions.")
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        parser.exit(2, f"jobpilot: {exc}\n")


if __name__ == "__main__":
    main()
