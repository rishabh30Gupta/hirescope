"""Every source a user can pick during onboarding.

'feed' sources are fetched by the worker and show up in the dashboard.
'link' sources have no public API (or forbid scraping), so Hirescope builds a
pre-filled search link that opens on their site instead.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote_plus, urlencode


@dataclass(frozen=True)
class SourceInfo:
    key: str
    name: str
    kind: str  # "feed" or "link"
    description: str


CATALOG: list[SourceInfo] = [
    SourceInfo("adzuna", "Adzuna", "feed", "Aggregates listings from many Indian job boards and company sites"),
    SourceInfo("greenhouse", "Company boards (Greenhouse)", "feed", "Direct from product companies' career pages"),
    SourceInfo("lever", "Company boards (Lever)", "feed", "Direct from product companies' career pages"),
    SourceInfo("ashby", "Company boards (Ashby)", "feed", "Direct from startups' career pages"),
    SourceInfo("linkedin", "LinkedIn", "link", "Opens a LinkedIn job search pre-filled with your profile"),
    SourceInfo("naukri", "Naukri", "link", "Opens a Naukri search pre-filled with your profile"),
    SourceInfo("indeed", "Indeed", "link", "Opens an Indeed search pre-filled with your profile"),
    SourceInfo("instahyre", "Instahyre", "link", "Opens an Instahyre job search"),
    SourceInfo("wellfound", "Wellfound", "link", "Opens a Wellfound startup role search"),
]

CATALOG_BY_KEY = {s.key: s for s in CATALOG}
FEED_KEYS = {s.key for s in CATALOG if s.kind == "feed"}


def _slug(s: str) -> str:
    return "-".join(s.lower().split())


def quick_search_url(source: str, title: str, location: str, years: float, remote: bool) -> str | None:
    """Pre-filled search on sites that have no public API. Opens in the user's browser."""
    loc = location or "India"
    exp = int(years)
    if source == "linkedin":
        params = {"keywords": title, "location": loc, "f_TPR": "r604800"}  # posted in the last 7 days
        if remote:
            params["f_WT"] = "2"
        return "https://www.linkedin.com/jobs/search/?" + urlencode(params)
    if source == "naukri":
        return f"https://www.naukri.com/{_slug(title)}-jobs-in-{_slug(loc)}?experience={exp}"
    if source == "indeed":
        return "https://in.indeed.com/jobs?" + urlencode({"q": title, "l": loc, "fromage": 7})
    if source == "instahyre":
        return "https://www.instahyre.com/search-jobs/?" + urlencode({"q": title})
    if source == "wellfound":
        return f"https://wellfound.com/role/{quote_plus(_slug(title))}"
    return None
