"""Common shape every job source returns."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

import httpx


@dataclass
class NormalizedJob:
    source: str
    external_id: str
    title: str
    company: str
    url: str
    location: str = ""
    remote: bool = False
    description: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    posted_at: datetime | None = None
    extra: dict = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        """Same company + title + city → same job, even if two sources list it."""
        def norm(s: str) -> str:
            return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()

        city = norm(self.location.split(",")[0]) if self.location else ""
        key = f"{norm(self.company)}|{norm(self.title)}|{city}"
        return hashlib.sha256(key.encode()).hexdigest()


@dataclass
class SearchQuery:
    """What to look for. Built from the union of users' profiles."""

    keywords: str
    location: str = ""


class JobSource(Protocol):
    key: str
    name: str

    def fetch(self, client: httpx.Client, queries: list[SearchQuery]) -> list[NormalizedJob]: ...


REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|anywhere)\b", re.I)


def looks_remote(*texts: str) -> bool:
    return any(t and REMOTE_RE.search(t) for t in texts)


def strip_html(html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    return re.sub(r"\s+", " ", text).strip()
