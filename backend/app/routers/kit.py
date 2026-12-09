"""Application kit: answers a user reuses on application forms, and a per-job view to copy them from."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..crypto import decrypt_json, encrypt_json
from ..db import get_db
from ..enrich import extract_skills
from ..matching import score
from ..models import ApplicationKit, Job, User
from ..schemas import JobKitOut, KitField, KitIn, KitOut
from ..security import current_user

router = APIRouter(prefix="/api", tags=["kit"])


def _load(user: User) -> KitIn | None:
    return KitIn.model_validate(decrypt_json(user.kit.data)) if user.kit else None


@router.get("/kit", response_model=KitOut)
def get_kit(user: User = Depends(current_user)):
    kit = _load(user)
    if kit is None:
        return KitOut(saved=False, updated_at=None)
    return KitOut(**kit.model_dump(), saved=True, updated_at=user.kit.updated_at)


@router.put("/kit", response_model=KitOut)
def put_kit(body: KitIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = user.kit or ApplicationKit(user_id=user.id)
    row.data = encrypt_json(body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return KitOut(**body.model_dump(), saved=True, updated_at=row.updated_at)


@router.delete("/kit", status_code=status.HTTP_204_NO_CONTENT)
def delete_kit(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.kit:
        db.delete(user.kit)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _pretty(skill: str) -> str:
    """'k8s' -> 'Kubernetes', 'aws' -> 'AWS': the usual spelling on a form. Unknown skills stay as typed."""
    names = extract_skills(skill)
    return names[0] if len(names) == 1 else skill


def _years(y: float) -> str:
    if y < 1:
        return "less than a year"
    n = f"{y:g}"
    return f"{n} year" if n == "1" else f"{n} years"


def _lpa(v: float | None) -> str:
    return f"{v:g} LPA" if v is not None else ""


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def draft_note(name: str, title: str, company: str, years: float, skills: list[str], intro: str) -> str:
    """A plain starting point the user edits. Built from facts only; it never claims a skill the profile lacks."""
    lines = [f"Hi {company} team,", ""]
    body = f"I'd like to apply for the {title} role."
    if years >= 1 or skills:
        body += f" I have {_years(years)} of experience"
        body += f", mostly with {_join(skills[:4])}, which this role asks for." if skills else "."
    lines.append(body)
    if intro.strip():
        lines += ["", intro.strip()]
    lines += ["", "Thanks for considering my application.", name]
    return "\n".join(lines)


@router.get("/jobs/{job_id}/kit", response_model=JobKitOut)
def job_kit(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.profile is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Finish onboarding first")
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    kit = _load(user) or KitIn()
    p = user.profile
    m = score(job.title, job.description, job.location, job.remote, p.skills, p.target_titles, p.locations,
              p.remote_ok, p.years_experience, job_skills=job.skills, years_min=job.years_min,
              years_max=job.years_max, level=job.level)
    # Skills this job asks for first, then the rest of the profile.
    matched = list(dict.fromkeys(_pretty(s) for s in m.matched_skills))
    skills = list(dict.fromkeys(matched + [_pretty(s) for s in p.skills]))

    relocate = {True: "Yes", False: "No"}.get(kit.willing_to_relocate, "")
    pairs = [
        ("name", "Full name", user.name),
        ("email", "Email", user.email),
        ("phone", "Phone", kit.phone),
        ("city", "Current city", kit.current_city),
        ("linkedin", "LinkedIn", kit.linkedin_url),
        ("github", "GitHub", kit.github_url),
        ("portfolio", "Portfolio or website", kit.portfolio_url),
        ("experience", "Total experience", _years(p.years_experience)),
        ("notice", "Notice period", kit.notice_period),
        ("current_ctc", "Current CTC", _lpa(kit.current_ctc_lpa)),
        ("expected_ctc", "Expected CTC", _lpa(kit.expected_ctc_lpa)),
        ("authorization", "Work authorization", kit.work_authorization),
        ("relocate", "Willing to relocate", relocate),
        ("skills", "Key skills", ", ".join(skills)),
        ("intro", "About me", kit.intro),
    ]
    return JobKitOut(
        job_id=job.id, title=job.title, company=job.company, url=job.url, saved=user.kit is not None,
        fields=[KitField(key=k, label=label, value=v) for k, label, v in pairs if v],
        note=draft_note(user.name, job.title, job.company, p.years_experience, matched, kit.intro),
        answers=kit.answers,
    )
