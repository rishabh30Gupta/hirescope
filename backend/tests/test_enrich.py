import pytest

from app.enrich import enrich, extract_years, level_from_title
from app.matching import score


@pytest.mark.parametrize("text, expected", [
    ("We need 3-5 years of experience with Kubernetes.", (3, 5)),
    ("Experience: 2 to 4 yrs in DevOps", (2, 4)),
    ("Minimum 5+ years of hands-on experience", (5, None)),
    ("At least 1 year experience; 4+ years preferred", (1, None)),
    ("Join a company with a 20 years history. Great perks.", (None, None)),   # not about experience
    ("No years mentioned here", (None, None)),
])
def test_extract_years(text, expected):
    assert extract_years(text) == expected


@pytest.mark.parametrize("title, level", [
    ("Senior DevOps Engineer", "senior"),
    ("Sr. Site Reliability Engineer", "senior"),
    ("Lead Platform Engineer", "lead"),
    ("Staff SRE", "lead"),
    ("Junior Cloud Engineer", "entry"),
    ("DevOps Intern", "entry"),
    ("Software Engineer II", "mid"),
    ("DevOps Engineer", None),
])
def test_level_from_title(title, level):
    assert level_from_title(title) == level


def test_enrich_falls_back_to_years_for_level():
    e = enrich("DevOps Engineer", "You bring 6+ years of experience with AWS, Terraform and K8s.")
    assert e.level == "senior" and (e.years_min, e.years_max) == (6, None)
    assert {"AWS", "Terraform", "Kubernetes"} <= set(e.skills)


def test_score_uses_skills_the_posting_asks_for():
    args = dict(skills=["k8s", "aws"], targets=["DevOps Engineer"], locations=["Bengaluru"], remote_ok=True, years=2)
    m = score("DevOps Engineer", "", "Bengaluru", False, **args,
              job_skills=["Kubernetes", "AWS", "Terraform", "Ansible"], years_min=1, years_max=3)
    assert m.matched_skills == ["k8s", "aws"]
    assert m.missing_skills == ["Terraform", "Ansible"]       # asked for by the job, not in the profile
    assert m.breakdown["skills"] == 34 and m.breakdown["experience"] == 10   # 45 * (2/4 + 2/2) / 2


def test_score_experience_from_level_and_years():
    args = dict(skills=[], targets=[], locations=[], remote_ok=True, years=1)
    assert score("Lead SRE", "", "", False, **args, level="lead").breakdown["experience"] == 0
    too_senior = score("SRE", "", "", False, **args, years_min=5, years_max=None)
    assert too_senior.breakdown["experience"] == 0 and "asks 5+ years" in too_senior.reasons
