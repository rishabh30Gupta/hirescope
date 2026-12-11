from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Profile, User, UserSource
from ..resume import MAX_BYTES, ResumeError, extract_text, suggest
from ..schemas import ProfileIn, ProfileOut, QuickLink, ResumeSuggestion, SourceOut, SourcesIn
from ..security import current_user
from ..sources.catalog import CATALOG, CATALOG_BY_KEY, LINK_PRIORITY, quick_search_url

router = APIRouter(prefix="/api", tags=["profile"])


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(current_user)):
    if user.profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not set up yet")
    p = user.profile
    return ProfileOut(target_titles=p.target_titles, skills=p.skills, years_experience=p.years_experience,
                      locations=p.locations, remote_ok=p.remote_ok, min_salary_lpa=p.min_salary_lpa,
                      job_types=p.job_types, exclude_companies=p.exclude_companies)


@router.put("/profile", response_model=ProfileOut)
def put_profile(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = user.profile or Profile(user_id=user.id)
    for field, value in body.model_dump().items():
        setattr(p, field, value)
    db.add(p)
    db.commit()
    return body


@router.get("/sources", response_model=list[SourceOut])
def list_sources(user: User = Depends(current_user)):
    chosen = {s.source for s in user.sources}
    return [SourceOut(key=s.key, name=s.name, kind=s.kind, description=s.description, selected=s.key in chosen)
            for s in CATALOG]


@router.put("/sources", response_model=list[SourceOut])
def put_sources(body: SourcesIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    unknown = [k for k in body.sources if k not in CATALOG_BY_KEY]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown sources: {unknown}")
    db.execute(delete(UserSource).where(UserSource.user_id == user.id))
    for key in dict.fromkeys(body.sources):
        db.add(UserSource(user_id=user.id, source=key))
    db.commit()
    db.refresh(user)
    return list_sources(user)


@router.get("/quick-links", response_model=list[QuickLink])
def quick_links(hours: int = Query(168, ge=1, le=168), user: User = Depends(current_user)):
    """Pre-filled searches on sites without a public API (LinkedIn, Naukri, ...), in priority order, limited to
    jobs posted within `hours` where the site allows it."""
    if user.profile is None:
        return []
    p = user.profile
    location = (p.locations or [""])[0]
    links = []
    for s in sorted(user.sources, key=lambda s: LINK_PRIORITY.get(s.source, len(LINK_PRIORITY))):
        info = CATALOG_BY_KEY.get(s.source)
        if not info or info.kind != "link":
            continue
        for title in p.target_titles[:3]:
            url = quick_search_url(info.key, title, location, p.years_experience, p.remote_ok, hours)
            if url:
                links.append(QuickLink(source=info.key, name=info.name, title=title, url=url))
    return links


@router.post("/profile/resume", response_model=ResumeSuggestion)
async def parse_resume(file: UploadFile = File(...), user: User = Depends(current_user)):
    """Suggests profile values from a resume. The file is read in memory and never saved."""
    data = await file.read(MAX_BYTES + 1)
    try:
        text = extract_text(file.filename or "", data)
    except ResumeError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    if len(text.strip()) < 50:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "No text found. Scanned resumes aren't supported yet, try a PDF exported from Word or Docs")
    return ResumeSuggestion(**suggest(text))
