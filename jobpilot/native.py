"""Bounded discovery on employers' own JavaScript career sites.

Only observed links are followed. Each employer owns its selectors and URL
pattern in configuration; blocked or changed sites report errors explicitly.
"""
from __future__ import annotations

import asyncio
import hashlib
import html
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse

from playwright.async_api import async_playwright


class NativeDiscoveryError(RuntimeError):
    pass


def canonical_url(url):
    parsed = urlparse(url)
    # Preserve queries: some employers put the actual requisition ID there.
    return urlunparse(parsed._replace(fragment=""))


def plain(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))).strip()


def jobposting(objects):
    for obj in objects:
        if isinstance(obj, list):
            found = jobposting(obj)
            if found:
                return found
        elif isinstance(obj, dict):
            kinds = obj.get("@type", [])
            if kinds == "JobPosting" or isinstance(kinds, list) and "JobPosting" in kinds:
                return obj
            found = jobposting(obj.get("@graph", []))
            if found:
                return found
    return None


def normalize_posting(source, url, data, *, title="", location="", description=""):
    data = data or {}
    title = plain(data.get("title") or title)
    if not title:
        raise NativeDiscoveryError(f"No job title found at {url}; site adapter needs updating")
    locations = data.get("jobLocation", [])
    if isinstance(locations, dict):
        locations = [locations]
    names = []
    for item in locations:
        if not isinstance(item, dict):
            continue
        address = item.get("address", {})
        if isinstance(address, str):
            names.append(address)
        elif isinstance(address, dict):
            country = address.get("addressCountry", "")
            if isinstance(country, dict):
                country = country.get("name", "")
            names.append(", ".join(str(x) for x in (address.get("addressLocality"), address.get("addressRegion"), country) if x))
    if not names and data.get("jobLocationType") == "TELECOMMUTE":
        names.append("Remote")
    url = canonical_url(url)
    company_key = re.sub(r"[^a-z0-9]+", "-", source["company"].lower())
    ident = f"native:{company_key}:{hashlib.sha256(url.encode()).hexdigest()[:20]}"
    return {"id": ident, "source": "native", "company": source["company"], "title": title,
            "location": "; ".join(filter(None, names)) or plain(location), "url": url,
            "description": plain(data.get("description") or description),
            "published_at": data.get("datePosted"),
            "published_at_kind": "datePosted" if data.get("datePosted") else None,
            "source_updated_at": None, "valid_through": data.get("validThrough"),
            "employment_type": data.get("employmentType"),
            "discovery_scope": "bounded native career-site scan"}


async def _discover(source, *, test_mode=False):
    search_url = source["search_url"]
    parsed = urlparse(search_url)
    hosts = {parsed.hostname, *source.get("allowed_hosts", [])}
    def allowed(url):
        p = urlparse(url)
        return p.hostname in hosts and not p.username and not p.password and (
            p.scheme == "https" or test_mode and p.scheme == "http" and p.hostname in {"127.0.0.1", "localhost"})
    if not allowed(search_url):
        raise NativeDiscoveryError("Native search_url must be HTTPS on a configured employer host")
    pattern = re.compile(source["job_url_pattern"])
    maximum = max(1, min(int(source.get("max_jobs", 20)), 100))
    pages = max(1, min(int(source.get("max_pages", 3)), 10))
    delay = min(max(int(source.get("wait_ms", 1500)), 0), 10000)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(service_workers="block")
        page = await context.new_page()
        page.set_default_timeout(15000)
        try:
            response = await page.goto(search_url, wait_until="domcontentloaded", timeout=45000)
            if response and response.status >= 400:
                raise NativeDiscoveryError(f"{source['company']}: career search returned HTTP {response.status}")
            links = {}
            for _ in range(pages):
                await page.wait_for_timeout(delay)
                if not allowed(page.url):
                    raise NativeDiscoveryError("Career site redirected to an unconfigured host or login")
                anchors = await page.locator("a[href]").evaluate_all(
                    "els => els.map(e=>({url:e.href,text:(e.innerText||'').trim()}))")
                # Some native career apps publish canonical job URLs in their
                # embedded JSON while rendering clickable cards without anchors.
                key = source.get("embedded_url_key")
                if key:
                    markup = await page.content()
                    for raw in re.findall(r'"' + re.escape(key) + r'"\s*:\s*"((?:\\.|[^"\\])*)"', markup):
                        try:
                            anchors.append({"url": json.loads('"' + raw + '"'), "text": ""})
                        except ValueError:
                            pass
                for a in anchors:
                    url = canonical_url(a["url"])
                    if allowed(url) and pattern.search(url):
                        links.setdefault(url, a["text"])
                if len(links) >= maximum:
                    break
                next_selector = source.get("next_selector")
                next_button = page.locator(next_selector).first if next_selector else None
                if next_button and await next_button.count() and await next_button.is_visible() and await next_button.is_enabled():
                    await next_button.click()
                else:
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            if not links:
                raise NativeDiscoveryError(f"{source['company']}: no job links extracted; empty search, login, blocking, or changed site")
            result, errors = [], []
            for url in list(links)[:maximum]:
                try:
                    response = await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    await page.wait_for_timeout(delay)
                    if not allowed(page.url) or response and response.status >= 400:
                        raise NativeDiscoveryError("Job page unavailable or redirected")
                    objects = []
                    for raw in await page.locator('script[type="application/ld+json"]').all_text_contents():
                        try:
                            objects.append(json.loads(raw))
                        except (ValueError, TypeError):
                            pass
                    data = jobposting(objects)
                    async def extract(selector):
                        loc = page.locator(selector).first
                        return await loc.inner_text() if await loc.count() else ""
                    title = await extract(source.get("title_selector", "h1"))
                    location = await extract(source["location_selector"]) if source.get("location_selector") else ""
                    description = await extract(source.get("description_selector", "body"))
                    body = await extract("body")
                    password = page.locator('input[type="password"]:visible')
                    if await password.count() or re.search(r"verify (?:you are|you're) human|access denied|sign in to view", body, re.I):
                        raise NativeDiscoveryError("Job page is blocked or requires login")
                    if re.search(r"no longer accepting applications|position has been filled|job has expired", description, re.I):
                        continue
                    item = normalize_posting(source, canonical_url(page.url), data, title=title, location=location, description=description)
                    expiry = item.get("valid_through")
                    if expiry:
                        try:
                            dt = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
                            if dt.replace(tzinfo=dt.tzinfo or timezone.utc) < datetime.now(timezone.utc):
                                continue
                        except ValueError:
                            pass
                    result.append(item)
                except Exception as exc:
                    errors.append(f"{url}: {type(exc).__name__}: {str(exc)[:160]}")
            # Partial failures must remain visible to the caller; never imply full coverage.
            if errors:
                exc = NativeDiscoveryError(f"{source['company']}: {len(errors)} job pages could not be read")
                exc.jobs, exc.errors = result, errors
                raise exc
            return list({j["id"]: j for j in result}.values())
        finally:
            await context.close()
            await browser.close()


def discover_native(source, *, test_mode=False):
    try:
        return asyncio.run(_discover(source, test_mode=test_mode))
    except NativeDiscoveryError:
        raise
    except Exception as exc:
        raise NativeDiscoveryError(f"{source.get('company', 'Career site')}: {type(exc).__name__}: {str(exc)[:300]}") from exc
