"""Adzuna: free, documented aggregator API (developer.adzuna.com). Needs app_id + app_key."""

from __future__ import annotations

import logging
from datetime import datetime

import httpx

from .base import NormalizedJob, SearchQuery, looks_remote

log = logging.getLogger(__name__)


class AdzunaSource:
    key = "adzuna"
    name = "Adzuna"

    def __init__(self, app_id: str, app_key: str, country: str = "in", pages: int = 2, per_page: int = 50):
        self.app_id = app_id
        self.app_key = app_key
        self.country = country
        self.pages = pages
        self.per_page = per_page

    @property
    def enabled(self) -> bool:
        return bool(self.app_id and self.app_key)

    def fetch(self, client: httpx.Client, queries: list[SearchQuery]) -> list[NormalizedJob]:
        if not self.enabled:
            log.info("adzuna disabled (no ADZUNA_APP_ID / ADZUNA_APP_KEY)")
            return []
        jobs: list[NormalizedJob] = []
        for q in queries:
            for page in range(1, self.pages + 1):
                params = {
                    "app_id": self.app_id,
                    "app_key": self.app_key,
                    "what": q.keywords,
                    "results_per_page": self.per_page,
                    "max_days_old": 7,
                    "sort_by": "date",
                    "content-type": "application/json",
                }
                if q.location:
                    params["where"] = q.location
                url = f"https://api.adzuna.com/v1/api/jobs/{self.country}/search/{page}"
                resp = client.get(url, params=params)
                resp.raise_for_status()
                results = resp.json().get("results", [])
                jobs.extend(self._normalize(r) for r in results)
                if len(results) < self.per_page:
                    break
        return jobs

    def _normalize(self, r: dict) -> NormalizedJob:
        location = (r.get("location") or {}).get("display_name", "")
        posted = None
        if r.get("created"):
            try:
                posted = datetime.fromisoformat(r["created"].replace("Z", "+00:00"))
            except ValueError:
                posted = None
        return NormalizedJob(
            source=self.key,
            external_id=str(r.get("id")),
            title=r.get("title", "").strip(),
            company=(r.get("company") or {}).get("display_name", "Unknown").strip(),
            url=r.get("redirect_url", ""),
            location=location,
            remote=looks_remote(r.get("title", ""), location, r.get("description", "")),
            description=r.get("description", ""),
            salary_min=r.get("salary_min"),
            salary_max=r.get("salary_max"),
            currency="INR" if self.country == "in" else None,
            posted_at=posted,
        )
