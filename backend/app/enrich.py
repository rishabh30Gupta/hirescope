"""Reads a job posting once, at ingest time, and pulls out what the score and filters need.

Rule based and explainable, like the resume parser: the skills it asks for, the years of
experience it wants and a seniority level. Stored on the job so the feed doesn't re-parse
every description on every request.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .resume import SKILLS, has_term

LEVELS = ("entry", "mid", "senior", "lead")
# Years of experience each level usually means. Used when a posting names a level but no years.
LEVEL_YEARS: dict[str, tuple[float, float]] = {"entry": (0, 2), "mid": (2, 5), "senior": (5, 9), "lead": (8, 20)}

# Checked against the title only, in this order: "Senior Lead" is lead, "Junior" anything is entry.
TITLE_LEVELS: list[tuple[str, re.Pattern]] = [
    ("lead", re.compile(r"\b(lead|staff|principal|architect|head|director|manager|vp)\b", re.I)),
    ("senior", re.compile(r"\b(senior|sr\.?|iii|iv)\b", re.I)),
    ("entry", re.compile(r"\b(intern|internship|junior|jr\.?|graduate|trainee|fresher|entry[- ]level|associate|i)\b",
                         re.I)),
    ("mid", re.compile(r"\b(mid[- ]level|intermediate|ii)\b", re.I)),
]

_NUM = r"(\d{1,2}(?:\.\d)?)"
_YRS = r"\s*(?:years?|yrs?)"
# "3-5 years", "3 to 5 yrs", "3+ - 6 years"
RANGE_RE = re.compile(_NUM + r"\s*\+?\s*(?:-|–|—|to)\s*" + _NUM + _YRS, re.I)
# "5+ years", "minimum 3 years", "at least 2 yrs"
MIN_RE = re.compile(_NUM + r"\s*\+?" + _YRS, re.I)
# Only count a number of years if the posting is talking about experience near it,
# so "a 20 year old company" or "2 years warranty" doesn't set the bar.
EXPERIENCE_NEAR = re.compile(r"experience|exp\b|background|track record|hands[- ]on|working", re.I)
MAX_YEARS = 20


@dataclass
class Enrichment:
    skills: list[str] = field(default_factory=list)
    years_min: float | None = None
    years_max: float | None = None
    level: str | None = None


def extract_skills(text: str) -> list[str]:
    low = text.lower()
    return [name for name, pats in SKILLS.items() if any(has_term(low, p) for p in pats)]


def _near_experience(text: str, start: int, end: int) -> bool:
    return EXPERIENCE_NEAR.search(text[max(0, start - 60):end + 60]) is not None


def extract_years(text: str) -> tuple[float | None, float | None]:
    """Lowest years asked for, and the top of the range if one is given."""
    best: tuple[float, float | None] | None = None
    taken: list[tuple[int, int]] = []
    for m in RANGE_RE.finditer(text):
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo <= hi <= MAX_YEARS and _near_experience(text, m.start(), m.end()):
            taken.append(m.span())
            if best is None or lo < best[0]:
                best = (lo, hi)
    for m in MIN_RE.finditer(text):
        if any(s <= m.start() < e for s, e in taken):
            continue
        lo = float(m.group(1))
        if lo <= MAX_YEARS and _near_experience(text, m.start(), m.end()) and (best is None or lo < best[0]):
            best = (lo, None)
    return best if best else (None, None)


def level_from_title(title: str) -> str | None:
    for level, pattern in TITLE_LEVELS:
        if pattern.search(title):
            return level
    return None


def level_from_years(years_min: float) -> str:
    if years_min < 2:
        return "entry"
    if years_min < 5:
        return "mid"
    if years_min < 8:
        return "senior"
    return "lead"


def enrich(title: str, description: str) -> Enrichment:
    years_min, years_max = extract_years(description)
    level = level_from_title(title) or (level_from_years(years_min) if years_min is not None else None)
    return Enrichment(extract_skills(f"{title}\n{description}"), years_min, years_max, level)
