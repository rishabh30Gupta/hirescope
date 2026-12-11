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
    # Link sources in priority order: the quick links list follows it.
    SourceInfo("linkedin", "LinkedIn", "link", "Opens a LinkedIn job search pre-filled with your profile"),
    SourceInfo("naukri", "Naukri", "link", "Opens a Naukri search pre-filled with your profile"),
    SourceInfo("wellfound", "Wellfound", "link", "Opens a Wellfound startup role search"),
    SourceInfo("indeed", "Indeed", "link", "Opens an Indeed search pre-filled with your profile"),
    SourceInfo("instahyre", "Instahyre", "link", "Opens an Instahyre job search"),
]
LINK_PRIORITY = {s.key: i for i, s in enumerate(s for s in CATALOG if s.kind == "link")}

CATALOG_BY_KEY = {s.key: s for s in CATALOG}
FEED_KEYS = {s.key for s in CATALOG if s.kind == "feed"}


def _slug(s: str) -> str:
    return "-".join(s.lower().split())


def _days(hours: int, allowed: tuple[int, ...]) -> int:
    """Smallest day filter the site offers that still covers the window (these sites only filter by days)."""
    return next((d for d in allowed if d * 24 >= hours), allowed[-1])


def quick_search_url(source: str, title: str, location: str, years: float, remote: bool,
                     hours: int = 168) -> str | None:
    """Pre-filled search on sites that have no public API. Opens in the user's browser. `hours` is the
    dashboard's "Posted within": LinkedIn takes it to the second, Naukri and Indeed round up to whole days."""
    loc = location or "India"
    exp = int(years)
    if source == "linkedin":
        params = {"keywords": title, "location": loc, "f_TPR": f"r{hours * 3600}"}  # posted in the last N seconds
        if remote:
            params["f_WT"] = "2"
        return "https://www.linkedin.com/jobs/search/?" + urlencode(params)
    if source == "naukri":
        return (f"https://www.naukri.com/{_slug(title)}-jobs-in-{_slug(loc)}?"
                + urlencode({"experience": exp, "jobAge": _days(hours, (1, 3, 7, 15, 30))}))
    if source == "indeed":
        return "https://in.indeed.com/jobs?" + urlencode({"q": title, "l": loc, "fromage": _days(hours, (1, 3, 7, 14))})
    if source == "instahyre":
        return "https://www.instahyre.com/search-jobs/?" + urlencode({"q": title})
    if source == "wellfound":
        return f"https://wellfound.com/role/{quote_plus(_slug(title))}"
    return None
