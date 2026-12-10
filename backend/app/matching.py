"""Scores how well a job fits a profile (0-100) and explains why.

Deliberately simple and transparent so users trust it:
  45 pts  skills: average of the share of the posting's skills the user has and the share of the
          user's skills the posting uses (only the second when the posting names none we recognise)
  30 pts  title matches one of the target titles
  15 pts  location fits (or remote and the user is OK with remote)
  10 pts  experience the posting asks for fits the user's years

Skills, years and level are read from the posting once at ingest (app/enrich.py) and passed in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .enrich import LEVEL_YEARS, extract_skills

# Synonyms so "k8s" matches "kubernetes", etc.
ALIASES: dict[str, list[str]] = {
    "kubernetes": ["kubernetes", "k8s", "eks", "gke", "aks"],
    "aws": ["aws", "amazon web services", "ec2", "eks", "s3"],
    "gcp": ["gcp", "google cloud", "gke"],
    "azure": ["azure", "aks"],
    "ci/cd": ["ci/cd", "cicd", "continuous integration", "continuous delivery", "pipelines"],
    "terraform": ["terraform", "iac", "infrastructure as code"],
    "docker": ["docker", "container", "containers"],
    "python": ["python"],
    "linux": ["linux", "unix", "bash", "shell"],
    "monitoring": ["prometheus", "grafana", "monitoring", "observability", "datadog", "elk"],
}

EXP_RE = re.compile(r"(\d{1,2})\s*(?:\+|-|to|–)\s*(\d{1,2})?\s*(?:years|yrs|year)", re.I)


@dataclass
class MatchResult:
    score: int
    matched_skills: list[str]
    missing_skills: list[str]
    reasons: list[str]
    breakdown: dict[str, int]  # points per factor, for the "why" view


@lru_cache(maxsize=4096)
def _term_re(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])")


def _contains(text: str, term: str) -> bool:
    # The substring test is exact (the regex can only match where the term occurs) and far cheaper,
    # which matters because the feed scores every candidate job on each request.
    return term in text and _term_re(term).search(text) is not None


@lru_cache(maxsize=4096)
def _canonical(skill: str) -> frozenset[str]:
    """A user skill as the dictionary names it ("k8s" -> {"kubernetes", "k8s"})."""
    return frozenset({c.lower() for c in extract_skills(skill)} | {skill.lower()})


@lru_cache(maxsize=4096)
def _in_dictionary(skill: str) -> bool:
    return bool(extract_skills(skill))


def _skill_present(text: str, skill: str) -> bool:
    terms = ALIASES.get(skill.lower(), [skill.lower()])
    return any(_contains(text, t) for t in terms)


def _title_score(title: str, targets: list[str]) -> float:
    t = set(re.findall(r"[a-z0-9]+", title.lower()))
    best = 0.0
    for target in targets:
        words = set(re.findall(r"[a-z0-9]+", target.lower()))
        if words:
            best = max(best, len(t & words) / len(words))
    return best


def _experience_range(text: str, years_min: float | None, years_max: float | None,
                      level: str | None) -> tuple[float, float] | None:
    if years_min is not None:
        return years_min, years_max if years_max is not None else years_min + 3
    if level in LEVEL_YEARS:
        return LEVEL_YEARS[level]
    m = EXP_RE.search(text)  # job stored without enrichment
    if not m:
        return None
    low = int(m.group(1))
    return low, int(m.group(2)) if m.group(2) else low + 3


def _fmt(n: float) -> str:
    return f"{n:g}"


def score(job_title: str, job_text: str, job_location: str, job_remote: bool,
          skills: list[str], targets: list[str], locations: list[str], remote_ok: bool, years: float,
          job_skills: list[str] | None = None, years_min: float | None = None, years_max: float | None = None,
          level: str | None = None) -> MatchResult:
    text = f"{job_title}\n{job_text}".lower()
    reasons: list[str] = []

    # User skills mapped onto the dictionary names the posting's skills use ("k8s" -> "Kubernetes").
    canon = {u: _canonical(u) for u in skills}
    asked = list(job_skills or [])
    asked_lower = {j.lower() for j in asked}
    matched = [u for u in skills if canon[u] & asked_lower or _skill_present(text, u)]
    if asked:
        have = {c for u in matched for c in canon[u]}
        missing = [j for j in asked if j.lower() not in have]
        # User skills outside the dictionary that the posting mentions ("monitoring") count too.
        extra = [u for u in matched if not _in_dictionary(u)]
        need, got = len(asked) + len(extra), len(asked) - len(missing) + len(extra)
        # Half: how much of what the job asks for you cover. Half: how much of your profile the job uses.
        # Either alone misleads: a posting that names two skills you have isn't a perfect fit on its own.
        skill_pts = 45 * (got / need + len(matched) / len(skills)) / 2 if skills else 20
        reasons.append(f"you have {got} of the {need} skills it asks for")
    else:
        missing = [s for s in skills if s not in matched]
        skill_pts = 45 * (len(matched) / len(skills)) if skills else 20
        if matched:
            reasons.append(f"{len(matched)}/{len(skills)} of your skills")

    title_pts = 30 * _title_score(job_title, targets) if targets else 15
    if title_pts >= 20:
        reasons.append("title matches")

    loc_pts = 0.0
    jl = job_location.lower()
    if job_remote and remote_ok:
        loc_pts = 15
        reasons.append("remote")
    elif not locations or any(loc.lower() in jl for loc in locations):
        loc_pts = 15
        if locations:
            reasons.append("your location")
    elif "india" in jl:
        loc_pts = 7

    exp_pts = 5.0
    rng = _experience_range(text, years_min, years_max, level)
    if rng:
        low, high = rng
        if low - 1 <= years <= high + 1:
            exp_pts = 10
            reasons.append("experience fits")
        else:
            exp_pts = 0
            if years_min is not None:
                ask = f"{_fmt(low)}+" if years_max is None else f"{_fmt(low)}-{_fmt(high)}"
                reasons.append(f"asks {ask} years")
            elif level:
                reasons.append(f"{level} level role")

    total = round(skill_pts + title_pts + loc_pts + exp_pts)
    breakdown = {"skills": round(skill_pts), "title": round(title_pts),
                 "location": round(loc_pts), "experience": round(exp_pts)}
    return MatchResult(max(0, min(100, total)), matched, missing, reasons, breakdown)
