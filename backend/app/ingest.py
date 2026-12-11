"""Ingestion worker: pulls jobs from every feed source and upserts them.

Run once:      python -m app.ingest
Run forever:   python -m app.ingest --loop --interval 3600
In Kubernetes this runs as a CronJob.
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal, init_db
from .enrich import enrich
from .models import IngestRun, Job, Profile
from .sources.adzuna import AdzunaSource
from .sources.ats import AshbySource, GreenhouseSource, LeverSource
from .sources.base import NormalizedJob, SearchQuery

log = logging.getLogger("hirescope.ingest")
DEFAULT_QUERIES = [SearchQuery("devops engineer"), SearchQuery("site reliability engineer"),
                   SearchQuery("cloud engineer"), SearchQuery("platform engineer")]


def load_companies(path: str) -> dict[str, list[dict]]:
    p = Path(path)
    if not p.exists():
        log.warning("companies file %s not found; company boards disabled", path)
        return {}
    data = yaml.safe_load(p.read_text()) or {}
    return {k: v or [] for k, v in data.items()}


def build_sources():
    s = get_settings()
    companies = load_companies(s.companies_file)
    return [
        AdzunaSource(s.adzuna_app_id, s.adzuna_app_key, s.adzuna_country),
        GreenhouseSource(companies.get("greenhouse", [])),
        LeverSource(companies.get("lever", [])),
        AshbySource(companies.get("ashby", [])),
    ]


def queries_from_profiles(db: Session, limit: int = 10) -> list[SearchQuery]:
    """One query per distinct (target title, first location) across all users."""
    seen: set[tuple[str, str]] = set()
    out: list[SearchQuery] = []
    for p in db.scalars(select(Profile)):
        loc = (p.locations or [""])[0]
        for title in p.target_titles or []:
            key = (title.lower().strip(), loc.lower().strip())
            if key[0] and key not in seen:
                seen.add(key)
                out.append(SearchQuery(title, loc))
    return out[:limit] or DEFAULT_QUERIES


def upsert(db: Session, jobs: list[NormalizedJob]) -> int:
    now = datetime.now(UTC)
    new = 0
    for nj in jobs:
        if not nj.url or not nj.title:
            continue
        e = enrich(nj.title, nj.description)
        existing = db.scalar(select(Job).where(Job.source == nj.source, Job.external_id == nj.external_id))
        if existing:
            existing.last_seen_at = now
            # Same limits as the insert below: Postgres rejects strings longer than the column (SQLite doesn't).
            existing.title, existing.location = nj.title[:300], nj.location[:300]
            existing.description = nj.description[:20000]
            if nj.posted_at:
                existing.posted_at = nj.posted_at
            existing.skills, existing.years_min, existing.years_max, existing.level = (
                e.skills, e.years_min, e.years_max, e.level)
            continue
        db.add(Job(
            source=nj.source, external_id=nj.external_id, fingerprint=nj.fingerprint, title=nj.title[:300],
            company=nj.company[:200], location=nj.location[:300], remote=nj.remote, salary_min=nj.salary_min,
            salary_max=nj.salary_max, currency=nj.currency, description=nj.description[:20000],
            url=nj.url[:1000], posted_at=nj.posted_at, first_seen_at=now, last_seen_at=now,
            skills=e.skills, years_min=e.years_min, years_max=e.years_max, level=e.level,
        ))
        new += 1
    db.commit()
    return new


def backfill(db: Session) -> int:
    """Enrich jobs stored before enrichment existed, so filters and scores work without waiting for a re-fetch."""
    jobs = list(db.scalars(select(Job).where(Job.skills.is_(None))))
    for job in jobs:
        e = enrich(job.title, job.description)
        job.skills, job.years_min, job.years_max, job.level = e.skills, e.years_min, e.years_max, e.level
    db.commit()
    return len(jobs)


def prune(db: Session) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().job_ttl_days)
    result = db.execute(delete(Job).where(Job.last_seen_at < cutoff))
    db.commit()
    return result.rowcount or 0


def run_once() -> dict[str, int]:
    init_db()
    summary: dict[str, int] = {}
    headers = {"User-Agent": "Hirescope/0.1 (job aggregator)"}
    with SessionLocal() as db, httpx.Client(timeout=20, headers=headers) as client:
        if filled := backfill(db):
            log.info("enriched %d existing jobs", filled)
        queries = queries_from_profiles(db)
        for source in build_sources():
            run = IngestRun(source=source.key)
            db.add(run)
            db.commit()
            try:
                jobs = source.fetch(client, queries)
                run.fetched = len(jobs)
                run.new = upsert(db, jobs)
                run.ok = True
                summary[source.key] = run.new
                log.info("%s: fetched=%d new=%d", source.key, run.fetched, run.new)
            except Exception as exc:  # one broken source must not stop the others
                db.rollback()
                run.error = str(exc)[:2000]
                log.exception("%s failed", source.key)
            run.finished_at = datetime.now(UTC)
            db.add(run)
            db.commit()
        removed = prune(db)
        log.info("pruned %d stale jobs", removed)
    return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--interval", type=int, default=3600)
    args = ap.parse_args()
    while True:
        run_once()
        if not args.loop:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
