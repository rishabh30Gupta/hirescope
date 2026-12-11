"""Referral drafts: a message to send a connection, LinkedIn's own people search for the company, and a mark
that you asked. Nothing is sent and LinkedIn is never read: the user picks the person and sends it themselves."""

from datetime import datetime
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..matching import score
from ..models import Job, ReferralAsk, User
from ..schemas import ReferralOut
from ..security import current_user
from .kit import _join, _pretty, _years

router = APIRouter(prefix="/api", tags=["referral"])

NOTE_LIMIT = 300  # LinkedIn's limit for a note on a connection request


def people_search_url(company: str) -> str:
    """LinkedIn's people search for the company, narrowed to 1st and 2nd degree connections. A link only."""
    return "https://www.linkedin.com/search/results/people/?" + urlencode(
        {"keywords": company, "network": '["F","S"]', "origin": "FACETED_SEARCH"})


def draft_message(name: str, title: str, company: str, url: str, years: float, skills: list[str]) -> str:
    """Built from facts only, like the cover note: it never claims a skill the profile lacks."""
    lines = ["Hi,", "", f"I'm applying for the {title} role at {company}: {url}", ""]
    ask = "Would you be open to referring me? I can send my resume and anything else that helps."
    if years >= 1 or skills:
        fit = f"I have {_years(years)} of experience"
        fit += f", mostly with {_join(skills[:4])}, which the role asks for." if skills else "."
        ask = f"{fit} {ask}"
    lines += [ask, "", "Thanks,", name]
    return "\n".join(lines)


def draft_note(name: str, title: str, company: str, years: float, skills: list[str]) -> str:
    """A connection-request note under LinkedIn's 300 characters. Drops detail until it fits."""
    first = name.split()[0] if name.strip() else ""
    end = f" Could I send you the details? Thanks, {first}".rstrip()
    for fit_skills, the_title in ((skills[:3], title), (skills[:1], title), ([], title), ([], title[:80])):
        fit = ""
        if years >= 1 or fit_skills:
            fit = f" I have {_years(years)} of experience" + (f" with {_join(fit_skills)}." if fit_skills else ".")
        note = f"Hi, I'm applying for the {the_title} role at {company} and would value a referral.{fit}{end}"
        if len(note) <= NOTE_LIMIT:
            return note
    return note[:NOTE_LIMIT]


def asked_by_company(db: Session, user_id: int) -> dict[str, datetime]:
    """Latest ask per company (lower-cased), for the feed."""
    rows = db.execute(select(func.lower(ReferralAsk.company), func.max(ReferralAsk.asked_at))
                      .where(ReferralAsk.user_id == user_id).group_by(func.lower(ReferralAsk.company)))
    return {c: at for c, at in rows}


def _job(job_id: int, user: User, db: Session) -> Job:
    if user.profile is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Finish onboarding first")
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return job


def _out(job: Job, user: User, db: Session) -> ReferralOut:
    p = user.profile
    m = score(job.title, job.description, job.location, job.remote, p.skills, p.target_titles, p.locations,
              p.remote_ok, p.years_experience, job_skills=job.skills, years_min=job.years_min,
              years_max=job.years_max, level=job.level)
    matched = list(dict.fromkeys(_pretty(s) for s in m.matched_skills))
    mine = db.scalar(select(ReferralAsk).where(ReferralAsk.user_id == user.id, ReferralAsk.job_id == job.id))
    return ReferralOut(
        job_id=job.id, title=job.title, company=job.company, url=job.url,
        message=draft_message(user.name, job.title, job.company, job.url, p.years_experience, matched),
        connection_note=draft_note(user.name, job.title, job.company, p.years_experience, matched),
        people_search_url=people_search_url(job.company),
        asked_at=asked_by_company(db, user.id).get(job.company.lower()),
        asked_this_job=mine is not None,
    )


@router.get("/jobs/{job_id}/referral", response_model=ReferralOut)
def get_referral(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(_job(job_id, user, db), user, db)


@router.put("/jobs/{job_id}/referral", response_model=ReferralOut)
def mark_asked(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = _job(job_id, user, db)
    if db.scalar(select(ReferralAsk).where(ReferralAsk.user_id == user.id, ReferralAsk.job_id == job.id)) is None:
        db.add(ReferralAsk(user_id=user.id, job_id=job.id, company=job.company))
        db.commit()
    return _out(job, user, db)


@router.delete("/jobs/{job_id}/referral", response_model=ReferralOut)
def unmark_asked(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = _job(job_id, user, db)
    mine = db.scalar(select(ReferralAsk).where(ReferralAsk.user_id == user.id, ReferralAsk.job_id == job.id))
    if mine is not None:
        db.delete(mine)
        db.commit()
    return _out(job, user, db)
