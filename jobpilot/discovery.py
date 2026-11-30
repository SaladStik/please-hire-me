"""Public employer job feeds and explicit, deterministic eligibility filters.

These endpoints are for discovery only. Their application endpoints require
employer credentials and must not be treated as public submission APIs.
"""

from __future__ import annotations

from html import unescape
from html.parser import HTMLParser
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx


DEFAULT_INCLUDE_TITLE = (
    r"\b(software|swe|developer|frontend|front.end|backend|back.end|"
    r"full.stack|firmware|devops|machine learning|data engineer|"
    r"mobile engineer|web engineer)\b"
)
DEFAULT_EXCLUDE_TITLE = r"\b(senior|sr\.?|staff|principal|lead|manager|director|head)\b"


class DiscoveryError(RuntimeError):
    """One or more boards failed; successful results remain in ``jobs``."""

    def __init__(self, errors: list[str], jobs: list[dict] | None = None):
        self.errors = errors
        self.jobs = jobs or []
        self.partial_jobs = self.jobs
        super().__init__("; ".join(errors))


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain(value: Any) -> str:
    parser = _TextParser()
    parser.feed(unescape(str(value or "")))
    return " ".join(" ".join(parser.parts).split())


def _list(payload: Any, field: str | None = None) -> list[dict]:
    rows = payload.get(field) if field and isinstance(payload, dict) else payload
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"expected a list of jobs{f' in {field!r}' if field else ''}")
    return rows


def _get(client: httpx.Client, url: str, **params: Any) -> Any:
    response = client.get(url, params=params or None)
    response.raise_for_status()
    return response.json()


def _normalized(board: dict, row: dict, provider: str) -> dict:
    token = str(board["token"])
    common: dict[str, Any] = {
        "source": provider,
        "company": str(board.get("company") or token),
        "board_token": token,
        "published_at": None,
        "published_at_kind": None,
        "source_updated_at": None,
        "employment_type": None,
        "workplace_type": None,
        "country": None,
    }
    if provider == "greenhouse":
        source_id = row.get("id")
        common.update(
            title=row.get("title", ""),
            location=(row.get("location") or {}).get("name", ""),
            url=row.get("absolute_url", ""),
            description=_plain(row.get("content")),
            published_at=row.get("first_published"),
            published_at_kind="first_published" if row.get("first_published") else None,
            source_updated_at=row.get("updated_at"),
        )
    elif provider == "lever":
        source_id = row.get("id")
        categories = row.get("categories") or {}
        locations = categories.get("allLocations") or [categories.get("location", "")]
        if not isinstance(locations, list):
            locations = [locations]
        sections = [row.get("descriptionPlain") or _plain(row.get("description"))]
        for section in row.get("lists") or []:
            sections.append(f"{section.get('text', '')}: {_plain(section.get('content'))}")
        sections.append(row.get("additionalPlain") or _plain(row.get("additional")))
        common.update(
            title=row.get("text", ""),
            location="; ".join(dict.fromkeys(str(item) for item in locations if item)),
            url=row.get("applyUrl") or row.get("hostedUrl", ""),
            description="\n".join(str(part) for part in sections if part),
            employment_type=categories.get("commitment"),
            workplace_type=row.get("workplaceType"),
            country=row.get("country"),
        )
    else:
        url = row.get("jobUrl") or row.get("applyUrl", "")
        source_id = row.get("id") or urlparse(url).path.rstrip("/").removesuffix("/application").removesuffix("/apply").rsplit("/", 1)[-1]
        locations = [row.get("location", "")]
        locations.extend(item.get("location", "") for item in row.get("secondaryLocations") or [])
        common.update(
            title=row.get("title", ""),
            location="; ".join(dict.fromkeys(str(item) for item in locations if item)),
            url=row.get("applyUrl") or url,
            description=row.get("descriptionPlain") or _plain(row.get("descriptionHtml")),
            published_at=row.get("publishedAt"),
            # Ashby describes this as LAST published, which may be a repost.
            published_at_kind="last_published" if row.get("publishedAt") else None,
            employment_type=row.get("employmentType"),
            workplace_type=row.get("workplaceType"),
            country=((row.get("address") or {}).get("postalAddress") or {}).get("addressCountry"),
        )
    if source_id is None or str(source_id) == "":
        raise ValueError("job is missing a stable source ID")
    if not common["title"] or not common["url"]:
        raise ValueError(f"job {source_id} is missing its title or application URL")
    common["source_id"] = str(source_id)
    common["id"] = f"{provider}:{token}:{source_id}"
    return common


def _discover_board(client: httpx.Client, board: dict) -> list[dict]:
    provider = board.get("provider")
    token = str(board.get("token") or "").strip()
    if not token:
        raise ValueError("board token must not be empty")
    escaped = quote(token, safe="")
    if provider == "greenhouse":
        rows = _list(_get(client, f"https://boards-api.greenhouse.io/v1/boards/{escaped}/jobs", content="true"), "jobs")
    elif provider == "lever":
        rows = []
        # Use the documented pagination rather than assuming one response is complete.
        host = "api.eu.lever.co" if board.get("region") == "eu" else "api.lever.co"
        skip, batch_size = 0, 100
        seen: set[str] = set()
        while True:
            batch = _list(_get(client, f"https://{host}/v0/postings/{escaped}", mode="json", skip=skip, limit=batch_size))
            if not batch:
                break
            ids = {str(row.get("id")) for row in batch}
            if ids <= seen:
                raise ValueError("pagination repeated a page; refusing incomplete results")
            seen.update(ids)
            rows.extend(batch)
            if len(batch) < batch_size:
                break
            skip += len(batch)
    elif provider == "ashby":
        rows = _list(_get(client, f"https://api.ashbyhq.com/posting-api/job-board/{escaped}", includeCompensation="true"), "jobs")
        rows = [row for row in rows if row.get("isListed", True)]
    else:
        raise ValueError(f"unsupported provider {provider!r}")
    return [_normalized(board, row, provider) for row in rows]


def discover(boards: list[dict], *, client: httpx.Client | None = None) -> list[dict]:
    """Fetch public postings, preserving failures rather than treating them as empty.

    On partial failure, raises DiscoveryError with ``errors`` and successful
    ``jobs``. Passing one board at a time is also supported.
    """
    if client is None:
        with httpx.Client(timeout=30.0, follow_redirects=True, headers={"User-Agent": "JobPilot/0.1 public-job-discovery"}) as owned:
            return discover(boards, client=owned)
    jobs: dict[str, dict] = {}
    errors: list[str] = []
    for board in boards:
        try:
            for job in _discover_board(client, board):
                jobs[job["id"]] = job
        except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError) as exc:
            label = f"{board.get('provider', '?')}:{board.get('token', '?')}"
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
    result = list(jobs.values())
    if errors:
        raise DiscoveryError(errors, result)
    return result


def _patterns(value: str | list[str] | None) -> list[re.Pattern]:
    if value is None:
        return []
    values = [value] if isinstance(value, str) else value
    return [re.compile(pattern, re.IGNORECASE) for pattern in values]


def _term_matches(term: str, value: str) -> bool:
    # Token boundaries prevent e.g. country code "US" matching "Austin".
    words = re.split(r"\s+", term.strip())
    return bool(term.strip()) and bool(re.search(r"(?<!\w)" + r"\s+".join(re.escape(word) for word in words) + r"(?!\w)", value, re.IGNORECASE))


def filter_jobs(jobs: list[dict], policy: dict) -> list[dict]:
    """Return jobs matching explicit title, location, and optional type rules.

    All required_text_regex patterns must match title + newline + description;
    any exclude_text_regex pattern rejects the job. Use contextual expressions
    for internship start dates: a bare future year can describe graduation.

    A missing/empty location policy selects no jobs unless allow_any_location is
    explicitly enabled. Unknown job location selects no jobs unless
    allow_missing_location is explicitly enabled. This filter does not establish
    work authorization or answer eligibility questions.
    """
    include = _patterns(policy.get("include_title_regex", DEFAULT_INCLUDE_TITLE))
    exclude = _patterns(policy.get("exclude_title_regex", DEFAULT_EXCLUDE_TITLE))
    required_text = _patterns(policy.get("required_text_regex"))
    excluded_text = _patterns(policy.get("exclude_text_regex"))
    locations = policy.get("location_terms") or []
    if isinstance(locations, str):
        locations = [locations]
    any_location = policy.get("allow_any_location") is True
    if not locations and not any_location:
        return []
    types = policy.get("employment_types") or []
    if isinstance(types, str):
        types = [types]
    normalize_type = lambda value: re.sub(r"[^a-z]", "", value.casefold())
    allowed_types = {normalize_type(value) for value in types}
    selected = []
    for job in jobs:
        title = str(job.get("title") or "")
        if not title or (include and not any(pattern.search(title) for pattern in include)):
            continue
        if any(pattern.search(title) for pattern in exclude):
            continue
        full_text = title + "\n" + str(job.get("description") or "")
        if not all(pattern.search(full_text) for pattern in required_text):
            continue
        if any(pattern.search(full_text) for pattern in excluded_text):
            continue
        location = " ".join(str(job.get(key) or "") for key in ("location", "country")).strip()
        if not location:
            if policy.get("allow_missing_location") is not True:
                continue
        elif not any_location and not any(_term_matches(str(term), location) for term in locations):
            continue
        employment_type = job.get("employment_type")
        if allowed_types and (not employment_type or normalize_type(str(employment_type)) not in allowed_types):
            continue
        selected.append(job)
    return selected
