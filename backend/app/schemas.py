from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

JOB_STATUSES = {"saved", "applied", "interviewing", "offer", "rejected", "hidden"}


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    onboarded: bool


class ProfileIn(BaseModel):
    target_titles: list[str] = Field(min_length=1, max_length=5)
    skills: list[str] = Field(default_factory=list, max_length=30)
    years_experience: float = Field(ge=0, le=50)
    locations: list[str] = Field(default_factory=list, max_length=5)
    remote_ok: bool = True
    min_salary_lpa: float | None = Field(default=None, ge=0, le=500)
    job_types: list[str] = Field(default_factory=lambda: ["full_time"])
    exclude_companies: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("target_titles", "skills", "locations", "exclude_companies")
    @classmethod
    def clean(cls, v: list[str]) -> list[str]:
        out, seen = [], set()
        for item in v:
            s = item.strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s[:80])
        return out


class ProfileOut(ProfileIn):
    pass


class SourceOut(BaseModel):
    key: str
    name: str
    kind: str
    description: str
    selected: bool


class SourcesIn(BaseModel):
    sources: list[str] = Field(min_length=1)


class QuickLink(BaseModel):
    source: str
    name: str
    title: str
    url: str


class JobOut(BaseModel):
    id: int
    source: str
    title: str
    company: str
    location: str
    remote: bool
    url: str
    salary_min: float | None
    salary_max: float | None
    currency: str | None
    posted_at: datetime | None
    first_seen_at: datetime          # when Hirescope first fetched it
    level: str | None = None         # entry, mid, senior, lead
    years_min: float | None = None
    years_max: float | None = None
    score: int
    matched_skills: list[str]
    missing_skills: list[str]
    reasons: list[str]
    breakdown: dict[str, int]
    status: str | None = None
    referral_asked_at: datetime | None = None   # latest referral ask at this company, if any
    in_india: bool = False                       # location names India or an Indian city


class FeedOut(BaseModel):
    jobs: list[JobOut]
    total: int
    last_updated: datetime | None


class StatusIn(BaseModel):
    status: str | None  # None clears it
    note: str = ""

    @field_validator("status")
    @classmethod
    def valid(cls, v: str | None) -> str | None:
        if v is not None and v not in JOB_STATUSES:
            raise ValueError(f"status must be one of {sorted(JOB_STATUSES)}")
        return v


class ResumeSuggestion(BaseModel):
    target_titles: list[str]
    skills: list[str]
    years_experience: float | None
    locations: list[str]


class KitAnswer(BaseModel):
    question: str = Field(min_length=1, max_length=200)
    answer: str = Field(max_length=2000)


class KitIn(BaseModel):
    """Answers application forms keep asking for. Name, email, years and skills come from the account and profile."""

    phone: str = Field(default="", max_length=20, pattern=r"^[0-9+()\-\s]*$")
    current_city: str = Field(default="", max_length=80)
    linkedin_url: str = Field(default="", max_length=300)
    github_url: str = Field(default="", max_length=300)
    portfolio_url: str = Field(default="", max_length=300)
    notice_period: str = Field(default="", max_length=40)
    current_ctc_lpa: float | None = Field(default=None, ge=0, le=500)
    expected_ctc_lpa: float | None = Field(default=None, ge=0, le=500)
    work_authorization: str = Field(default="", max_length=120)
    willing_to_relocate: bool | None = None
    intro: str = Field(default="", max_length=1200)
    answers: list[KitAnswer] = Field(default_factory=list, max_length=20)

    @field_validator("linkedin_url", "github_url", "portfolio_url")
    @classmethod
    def https_url(cls, v: str) -> str:
        v = v.strip()
        if v and not v.startswith("https://"):
            v = "https://" + v.removeprefix("http://")
        return v


class KitOut(KitIn):
    saved: bool
    updated_at: datetime | None


class KitField(BaseModel):
    key: str
    label: str
    value: str


class JobKitOut(BaseModel):
    job_id: int
    title: str
    company: str
    url: str
    saved: bool          # False until the user saves a kit; fields then hold only account and profile data
    fields: list[KitField]
    note: str            # a short cover note drafted from this job and the profile
    answers: list[KitAnswer]


class ReferralOut(BaseModel):
    job_id: int
    title: str
    company: str
    url: str
    message: str                  # for a connection: a LinkedIn message, email or chat
    connection_note: str          # fits LinkedIn's 300-character note on a connection request
    people_search_url: str        # LinkedIn's own people search for this company; the user picks the person
    asked_at: datetime | None     # latest ask at this company
    asked_this_job: bool
