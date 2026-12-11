from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import false, func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..enrich import LEVELS
from ..matching import score
from ..models import IngestRun, Job, User, UserJob
from ..resume import CITIES, has_term
from ..schemas import FeedOut, JobOut, StatusIn
from ..security import current_user
from ..sources.catalog import FEED_KEYS
from .referral import asked_by_company

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
MAX_CANDIDATES = 2000
LPA = 100_000


def _to_out(job: Job, user: User, status_: str | None, asked: dict[str, datetime] | None = None) -> JobOut:
    p = user.profile
    m = score(job.title, job.description, job.location, job.remote,
              p.skills, p.target_titles, p.locations, p.remote_ok, p.years_experience,
              job_skills=job.skills, years_min=job.years_min, years_max=job.years_max, level=job.level)
    return JobOut(
        id=job.id, source=job.source, title=job.title, company=job.company, location=job.location,
        remote=job.remote, url=job.url, salary_min=job.salary_min, salary_max=job.salary_max,
        currency=job.currency, posted_at=job.posted_at, first_seen_at=job.first_seen_at, level=job.level,
        years_min=job.years_min, years_max=job.years_max, score=m.score, matched_skills=m.matched_skills,
        missing_skills=m.missing_skills, reasons=m.reasons, breakdown=m.breakdown, status=status_,
        referral_asked_at=(asked or {}).get(job.company.lower()),
        in_india=in_india(job.location),
    )


INDIA_TERMS = sorted({"india", *(p for pats in CITIES.values() for p in pats)})


def in_india(location: str) -> bool:
    """The posting names India or an Indian city ("Bengaluru", "Remote - India"). A bare "Remote" doesn't count."""
    low = (location or "").lower()
    return any(has_term(low, t) for t in INDIA_TERMS)


def _csv(value: str) -> set[str]:
    return {v.strip().lower() for v in value.split(",") if v.strip()}


@router.get("", response_model=FeedOut)
def feed(
    tab: str = Query("matches", pattern="^(matches|saved|applied|interviewing|offer|rejected|hidden)$"),
    q: str = "",
    remote_only: bool = False,
    min_score: int = Query(0, ge=0, le=100),
    posted_within_hours: int = Query(168, ge=1, le=168),  # 1 hour to 7 days
    sources: str = Query("", description="Comma-separated platforms to keep, e.g. greenhouse,lever. Empty = all"),
    levels: str = Query("", description="Comma-separated levels: entry, mid, senior, lead, unknown. Empty = all"),
    max_years: float | None = Query(None, ge=0, le=50,
                                    description="Keep jobs whose stated minimum years is at most this"),
    include_unstated: bool = Query(True, description="With max_years: keep jobs that don't state years"),
    region: str = Query("india_first", pattern="^(india_first|india|anywhere)$",
                        description="india_first: jobs in India above the rest; india: only India; anywhere"),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user.profile is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Finish onboarding first")

    statuses = {uj.job_id: uj.status for uj in db.scalars(select(UserJob).where(UserJob.user_id == user.id))}
    asked = asked_by_company(db, user.id)
    chosen = {s.source for s in user.sources} & FEED_KEYS
    platforms = _csv(sources)
    if platforms:
        if not platforms <= FEED_KEYS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"sources must be among {sorted(FEED_KEYS)}")
        chosen &= platforms
    wanted_levels = _csv(levels)
    if not wanted_levels <= {*LEVELS, "unknown"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"levels must be among {[*LEVELS, 'unknown']}")

    if tab == "matches":
        cutoff = datetime.now(UTC) - timedelta(hours=posted_within_hours)
        stmt = (select(Job).where(Job.source.in_(chosen) if chosen else false())
                .where((Job.posted_at.is_(None) & (Job.first_seen_at >= cutoff)) | (Job.posted_at >= cutoff))
                .order_by(Job.posted_at.desc().nullslast()).limit(MAX_CANDIDATES))
        candidates = [j for j in db.scalars(stmt) if statuses.get(j.id) not in {"hidden"}]
    else:
        ids = [jid for jid, st in statuses.items() if st == tab]
        candidates = list(db.scalars(select(Job).where(Job.id.in_(ids)))) if ids else []

    excluded = {c.lower() for c in user.profile.exclude_companies}
    needle = q.lower().strip()
    min_salary = (user.profile.min_salary_lpa or 0) * LPA

    # Same job on several sources: keep the copy that scores best (usually the richest description).
    best: dict[str, JobOut] = {}
    for job in candidates:
        if job.company.lower() in excluded:
            continue
        if remote_only and not job.remote:
            continue
        if platforms and job.source not in platforms:
            continue
        if wanted_levels and (job.level or "unknown") not in wanted_levels:
            continue
        if max_years is not None and (job.years_min > max_years if job.years_min is not None
                                      else not include_unstated):
            continue
        if region == "india" and not in_india(job.location):
            continue
        if needle and needle not in f"{job.title} {job.company} {job.location}".lower():
            continue
        if tab == "matches" and min_salary and job.salary_max and job.currency == "INR" and job.salary_max < min_salary:
            continue
        out = _to_out(job, user, statuses.get(job.id), asked)
        if out.score >= min_score and (job.fingerprint not in best or out.score > best[job.fingerprint].score):
            best[job.fingerprint] = out
    results = list(best.values())

    if tab == "matches":
        # India first is a stated, user-chosen order: Indian jobs by fit, then the rest by fit.
        first = region == "india_first"
        results.sort(key=lambda j: (first and j.in_india, j.score, j.posted_at.timestamp() if j.posted_at else 0),
                     reverse=True)
    last = db.scalar(select(func.max(IngestRun.finished_at)).where(IngestRun.ok.is_(True)))
    return FeedOut(jobs=results[offset:offset + limit], total=len(results), last_updated=last)


@router.put("/{job_id}/status", response_model=JobOut)
def set_status(job_id: int, body: StatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.profile is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Finish onboarding first")
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    uj = db.scalar(select(UserJob).where(UserJob.user_id == user.id, UserJob.job_id == job_id))
    if body.status is None:
        if uj:
            db.delete(uj)
    else:
        uj = uj or UserJob(user_id=user.id, job_id=job_id, status=body.status)
        uj.status, uj.note = body.status, body.note
        db.add(uj)
    db.commit()
    return _to_out(job, user, body.status, asked_by_company(db, user.id))


@router.get("/stats")
def stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(UserJob.status, func.count()).where(UserJob.user_id == user.id)
                      .group_by(UserJob.status)).all()
    counts = {s: n for s, n in rows}
    ttl = datetime.now(UTC) - timedelta(days=get_settings().job_ttl_days)
    total_jobs = db.scalar(select(func.count()).select_from(Job).where(Job.last_seen_at >= ttl)) or 0
    return {"tracker": counts, "jobs_indexed": total_jobs}
