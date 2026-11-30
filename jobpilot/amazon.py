"""Read-only discovery from Amazon's public careers search endpoint.

This is the JSON backing Amazon's careers search, not an application API. It
may change without notice. Application/account access remains a separate step.
"""

from __future__ import annotations

from datetime import datetime
import json
import re
from urllib.parse import urljoin, urlparse

import httpx

from .discovery import DiscoveryError, _plain


SEARCH_ENDPOINT = "https://www.amazon.jobs/en/search.json"


def _bounded_int(source: dict, key: str, default: int, maximum: int) -> int:
    value = source.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"{key} must be an integer between 1 and {maximum}")
    return value


def _posting(row: dict, source: dict) -> dict:
    source_id = str(row.get("id_icims") or "")
    title = row.get("title")
    path = row.get("job_path")
    if not source_id.isdecimal() or not isinstance(title, str) or not title.strip() or not isinstance(path, str):
        raise ValueError("Amazon job is missing a numeric id_icims, title, or job_path")
    url = urljoin("https://www.amazon.jobs", path)
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"www.amazon.jobs", "amazon.jobs"} or not re.match(rf"^/[a-z-]+/jobs/{re.escape(source_id)}(?:/|$)", parsed.path):
        raise ValueError(f"Amazon job {source_id} has an unexpected job_path")

    apply_url = row.get("url_next_step")
    if apply_url:
        parsed_apply = urlparse(apply_url)
        if parsed_apply.scheme != "https" or parsed_apply.hostname not in {"account.amazon.jobs", "account.amazon.com", "www.amazon.jobs", "amazon.jobs"}:
            raise ValueError(f"Amazon job {source_id} has an unexpected application URL")

    locations = [row.get("normalized_location") or row.get("location")]
    workplaces: set[str] = set()
    for raw in row.get("locations") or []:
        try:
            location = json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(location, dict):
            locations.append(location.get("normalizedLocation") or location.get("location"))
            if location.get("type"):
                workplaces.add(location["type"])

    posted = row.get("posted_date")
    published_at = None
    if isinstance(posted, str):
        for date_format in ("%B %d, %Y", "%Y-%m-%d"):
            try:
                published_at = datetime.strptime(posted, date_format).date().isoformat()
                break
            except ValueError:
                pass
    parts = [_plain(row.get("description"))]
    for label, field in (("Basic qualifications", "basic_qualifications"), ("Preferred qualifications", "preferred_qualifications")):
        if row.get(field):
            parts.append(f"{label}: {_plain(row[field])}")

    return {
        "id": f"amazon:{source_id}",
        "source": "amazon",
        "source_id": source_id,
        "company": source.get("company") or "Amazon",
        "legal_employer": row.get("company_name"),
        "title": title.strip(),
        "location": "; ".join(dict.fromkeys(str(item) for item in locations if item)),
        "country": row.get("country_code"),
        "url": url,
        "apply_url": apply_url,
        "description": "\n".join(part for part in parts if part),
        "published_at": published_at,
        "published_at_kind": "posted_date" if published_at else None,
        "published_at_precision": "day" if published_at else None,
        "source_published_text": posted,
        "source_updated_at": None,
        # "3 days" is not an exact timestamp, so retain it as source wording.
        "source_updated_relative": row.get("updated_time"),
        "employment_type": "Intern" if re.search(r"\bintern(?:ship)?s?\b", title, re.IGNORECASE) else row.get("job_schedule_type"),
        "workplace_type": next(iter(workplaces)) if len(workplaces) == 1 else None,
        "discovery_query": source.get("query", "software intern"),
    }


def discover_amazon(source: dict, *, client: httpx.Client | None = None) -> list[dict]:
    """Fetch a bounded, paginated Amazon search, retaining partial failures.

    Source keys: query (default "software intern"), max_pages (3), page_size
    (25), max_jobs (100). Each returned job records source_total_hits and
    discovery_limited, so a bounded search is not mistaken for full coverage.
    """
    max_pages = _bounded_int(source, "max_pages", 3, 20)
    page_size = _bounded_int(source, "page_size", 25, 100)
    max_jobs = _bounded_int(source, "max_jobs", 100, 1000)
    query = source.get("query", "software intern")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Amazon query must be a nonempty string")
    if client is None:
        with httpx.Client(timeout=30.0, follow_redirects=True, headers={"User-Agent": "JobPilot/0.1 public-job-discovery"}) as owned:
            return discover_amazon(source, client=owned)

    jobs: dict[str, dict] = {}
    total_hits = None
    offset = 0
    exhausted = False
    try:
        for _ in range(max_pages):
            size = min(page_size, max_jobs - len(jobs))
            response = client.get(SEARCH_ENDPOINT, params={"base_query": query, "offset": offset, "result_limit": size, "sort": "recent"})
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("error"):
                raise ValueError(f"Amazon search error: {payload.get('error') if isinstance(payload, dict) else 'invalid response'}")
            rows = payload.get("jobs")
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise ValueError("Amazon response is missing its jobs list")
            if isinstance(payload.get("hits"), int):
                total_hits = payload["hits"]
            if not rows:
                exhausted = True
                break
            before = len(jobs)
            for row in rows:
                job = _posting(row, source)
                jobs[job["id"]] = job
                if len(jobs) >= max_jobs:
                    break
            if len(jobs) == before:
                raise ValueError("Amazon pagination repeated a page; refusing incomplete results")
            offset += len(rows)
            if len(rows) < size or (total_hits is not None and offset >= total_hits):
                exhausted = True
                break
            if len(jobs) >= max_jobs:
                break
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        partial = list(jobs.values())
        for job in partial:
            job.update(source_total_hits=total_hits, discovery_limited=True)
        raise DiscoveryError([f"amazon query={query!r}: {type(exc).__name__}: {exc}"], partial) from exc
    result = list(jobs.values())
    for job in result:
        job.update(source_total_hits=total_hits, discovery_limited=not exhausted)
    return result
