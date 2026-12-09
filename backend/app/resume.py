"""Reads a resume (PDF, DOCX or TXT) and suggests profile values.

Rule based on purpose: no LLM, no network, and the file is never stored.
The user reviews every suggestion in the form before saving.
"""

from __future__ import annotations

import io
import re
from datetime import date

MAX_BYTES = 2 * 1024 * 1024

# Display name -> patterns (lowercase, matched on word boundaries).
SKILLS: dict[str, list[str]] = {
    "Kubernetes": ["kubernetes", "k8s", "eks", "gke", "aks"],
    "Docker": ["docker"],
    "AWS": ["aws", "amazon web services"],
    "GCP": ["gcp", "google cloud"],
    "Azure": ["azure"],
    "Terraform": ["terraform"],
    "Ansible": ["ansible"],
    "Helm": ["helm"],
    "Jenkins": ["jenkins"],
    "GitHub Actions": ["github actions"],
    "GitLab CI": ["gitlab ci", "gitlab-ci"],
    "ArgoCD": ["argocd", "argo cd"],
    "CI/CD": ["ci/cd", "cicd"],
    "Prometheus": ["prometheus"],
    "Grafana": ["grafana"],
    "ELK": ["elk", "elasticsearch", "kibana", "logstash"],
    "Datadog": ["datadog"],
    "Linux": ["linux"],
    "Bash": ["bash", "shell scripting"],
    "Python": ["python"],
    "Go": ["golang"],
    "Java": ["java"],
    "JavaScript": ["javascript", "node.js", "nodejs"],
    "TypeScript": ["typescript"],
    "SQL": ["sql"],
    "PostgreSQL": ["postgresql", "postgres"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb"],
    "Redis": ["redis"],
    "Kafka": ["kafka"],
    "Nginx": ["nginx"],
    "Git": ["git"],
    "Trivy": ["trivy"],
    "SonarQube": ["sonarqube"],
    "Falco": ["falco"],
    "React": ["react"],
    "FastAPI": ["fastapi"],
    "Django": ["django"],
}

TITLES = [
    "DevOps Engineer", "Site Reliability Engineer", "SRE", "Cloud Engineer", "Platform Engineer",
    "Infrastructure Engineer", "Build and Release Engineer", "Backend Engineer", "Backend Developer",
    "Software Engineer", "Software Developer", "Full Stack Developer", "Frontend Developer", "Data Engineer",
    "System Administrator", "Systems Engineer", "Security Engineer", "DevSecOps Engineer", "QA Engineer",
]
TITLE_CANON = {"SRE": "Site Reliability Engineer"}

CITIES = {
    "Bengaluru": ["bengaluru", "bangalore"], "Hyderabad": ["hyderabad"], "Pune": ["pune"], "Chennai": ["chennai"],
    "Mumbai": ["mumbai"], "Gurugram": ["gurugram", "gurgaon"], "Noida": ["noida"], "Delhi": ["new delhi", "delhi"],
    "Kolkata": ["kolkata"], "Ahmedabad": ["ahmedabad"], "Kochi": ["kochi"], "Jaipur": ["jaipur"],
    "Indore": ["indore"], "Chandigarh": ["chandigarh"],
}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
YEARS_CLAIM = re.compile(r"(\d{1,2}(?:\.\d)?)\+?\s*(?:years|yrs)", re.I)
DATE = r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?((?:19|20)\d\d)"
RANGE = re.compile(DATE + r"\s*(?:-|–|—|to)\s*(?:" + DATE + r"|(present|current|now|till date))", re.I)


class ResumeError(ValueError):
    pass


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ResumeError("File is larger than 2 MB")
    name = filename.lower()
    try:
        if name.endswith(".pdf") or data[:4] == b"%PDF":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            return "\n".join((p.extract_text() or "") for p in reader.pages[:6])
        if name.endswith(".docx"):
            from docx import Document

            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                parts += [c.text for row in table.rows for c in row.cells]
            return "\n".join(parts)
        if name.endswith(".txt"):
            return data.decode("utf-8", errors="ignore")
    except Exception as exc:  # noqa: BLE001 - any parser failure means "couldn't read it"
        raise ResumeError("Couldn't read this file") from exc
    raise ResumeError("Use a PDF, DOCX or TXT file")


def has_term(text: str, pattern: str) -> bool:
    return re.search(r"(?<![\w/])" + re.escape(pattern) + r"(?![\w/])", text) is not None


def _years_from_ranges(text: str) -> float | None:
    """Sum of job date ranges, merged so overlaps aren't counted twice."""
    spans = []
    today = date.today()
    for m in RANGE.finditer(text):
        m1, y1, m2, y2, present = m.groups()
        start = (int(y1), MONTHS.get((m1 or "jan")[:3].lower(), 1))
        end = (today.year, today.month) if present else (int(y2), MONTHS.get((m2 or "dec")[:3].lower(), 12))
        a, b = start[0] * 12 + start[1], end[0] * 12 + end[1]
        if 0 < b - a < 12 * 45:
            spans.append((a, b))
    if not spans:
        return None
    spans.sort()
    total, (cur_a, cur_b) = 0, spans[0]
    for a, b in spans[1:]:
        if a <= cur_b:
            cur_b = max(cur_b, b)
        else:
            total += cur_b - cur_a
            cur_a, cur_b = a, b
    total += cur_b - cur_a
    return round(total / 12 * 2) / 2  # nearest half year


def suggest(text: str) -> dict:
    low = text.lower()
    skills = [name for name, pats in SKILLS.items() if any(has_term(low, p) for p in pats)]
    titles: list[str] = []
    for t in TITLES:
        if has_term(low, t.lower()):
            canon = TITLE_CANON.get(t, t)
            if canon not in titles:
                titles.append(canon)
    cities = [c for c, pats in CITIES.items() if any(has_term(low, p) for p in pats)]

    claimed = [float(x) for x in YEARS_CLAIM.findall(text) if float(x) <= 40]
    years = max(claimed) if claimed else _years_from_ranges(text)
    # Education ranges inflate the sum, so prefer an explicit "N years" claim.

    return {
        "target_titles": titles[:4],
        "skills": skills[:20],
        "years_experience": years,
        "locations": cities[:3],
    }
