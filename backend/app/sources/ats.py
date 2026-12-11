"""Company career boards via the public job-board APIs of Greenhouse, Lever and Ashby.

These are the same unauthenticated JSON endpoints each company's careers page uses.
We only read published postings, at a polite rate, and link back to the original.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime

import httpx

from .base import NormalizedJob, SearchQuery, looks_remote, strip_html

log = logging.getLogger(__name__)


def _keyword_match(title: str, queries: list[SearchQuery]) -> bool:
    """Keep only postings whose title contains any query word (e.g. 'devops', 'sre')."""
    t = title.lower()
    for q in queries:
        words = [w for w in q.keywords.lower().split() if len(w) > 2 and w not in {"engineer", "senior", "junior"}]
        if words and any(w in t for w in words):
            return True
    return False


class _BoardSource:
    key = ""
    name = ""
    delay_seconds = 1.0  # be polite

    def __init__(self, companies: list[dict]):
        # companies: [{"name": "Razorpay", "slug": "razorpay"}, ...]
        self.companies = companies

    def fetch(self, client: httpx.Client, queries: list[SearchQuery]) -> list[NormalizedJob]:
        jobs: list[NormalizedJob] = []
        for c in self.companies:
            try:
                for job in self._fetch_company(client, c):
                    if _keyword_match(job.title, queries):
                        jobs.append(job)
            except httpx.HTTPError as exc:
                log.warning("%s board %s failed: %s", self.key, c.get("slug"), exc)
            time.sleep(self.delay_seconds)
        return jobs

    def _fetch_company(self, client: httpx.Client, company: dict) -> list[NormalizedJob]:
        raise NotImplementedError


class GreenhouseSource(_BoardSource):
    key = "greenhouse"
    name = "Greenhouse career boards"

    def _fetch_company(self, client, company):
        url = f"https://boards-api.greenhouse.io/v1/boards/{company['slug']}/jobs"
        resp = client.get(url, params={"content": "true"})
        resp.raise_for_status()
        out = []
        for j in resp.json().get("jobs", []):
            location = (j.get("location") or {}).get("name", "")
            posted = _parse_dt(j.get("first_published") or j.get("updated_at"))  # updated_at moves on every edit
            desc = strip_html(j.get("content", ""))
            out.append(NormalizedJob(
                source=self.key, external_id=f"{company['slug']}:{j['id']}", title=j.get("title", ""),
                company=company.get("name", company["slug"]), url=j.get("absolute_url", ""),
                location=location, remote=looks_remote(location, j.get("title", "")),
                description=desc, posted_at=posted,
            ))
        return out


class LeverSource(_BoardSource):
    key = "lever"
    name = "Lever career boards"

    def _fetch_company(self, client, company):
        url = f"https://api.lever.co/v0/postings/{company['slug']}"
        resp = client.get(url, params={"mode": "json"})
        resp.raise_for_status()
        out = []
        for j in resp.json():
            cats = j.get("categories") or {}
            location = cats.get("location", "") or ", ".join(cats.get("allLocations", []) or [])
            created = j.get("createdAt")
            posted = datetime.fromtimestamp(created / 1000, tz=UTC) if created else None
            out.append(NormalizedJob(
                source=self.key, external_id=f"{company['slug']}:{j['id']}", title=j.get("text", ""),
                company=company.get("name", company["slug"]), url=j.get("hostedUrl", ""),
                location=location,
                remote=(j.get("workplaceType") == "remote") or looks_remote(location),
                description=_lever_text(j),
                posted_at=posted,
            ))
        return out


def _lever_text(posting: dict) -> str:
    """The whole posting. Lever keeps requirements ("What we require", "3+ years of ...") in `lists` and the
    closing section in `additional`, outside `descriptionPlain`; enrichment needs all of it."""
    parts = [posting.get("descriptionPlain", "") or strip_html(posting.get("description", ""))]
    for section in posting.get("lists") or []:
        body = strip_html(section.get("content", ""))
        if body:
            parts.append(f"{section.get('text', '').strip()}: {body}".strip(": "))
    parts.append(posting.get("additionalPlain", "") or strip_html(posting.get("additional", "")))
    return "\n\n".join(p.strip() for p in parts if p and p.strip())


class AshbySource(_BoardSource):
    key = "ashby"
    name = "Ashby career boards"

    def _fetch_company(self, client, company):
        url = f"https://api.ashbyhq.com/posting-api/job-board/{company['slug']}"
        resp = client.get(url, params={"includeCompensation": "true"})
        resp.raise_for_status()
        out = []
        for j in resp.json().get("jobs", []):
            if j.get("isListed") is False:
                continue
            location = j.get("location", "")
            out.append(NormalizedJob(
                source=self.key, external_id=f"{company['slug']}:{j['id']}", title=j.get("title", ""),
                company=company.get("name", company["slug"]), url=j.get("jobUrl", ""),
                location=location, remote=bool(j.get("isRemote")) or looks_remote(location),
                description=j.get("descriptionPlain", "") or strip_html(j.get("descriptionHtml", "")),
                posted_at=_parse_dt(j.get("publishedAt")),
            ))
        return out


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
