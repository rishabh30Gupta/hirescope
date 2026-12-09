import io

from docx import Document

from app.resume import suggest

from .conftest import signup

# Synthetic resume; no real person.
SAMPLE = """John Doe | Bangalore, India | john.doe@example.com
DevOps Engineer with 2.5 years of experience in AWS, Kubernetes (EKS) and Terraform.
Experience
DevOps Engineer, Example Corp            Jun 2023 - Present
  Built Jenkins and GitHub Actions pipelines, Helm charts, Prometheus and Grafana dashboards.
Associate Software Engineer, Sample Ltd   Jan 2022 - May 2023
  Python, Linux, Docker, PostgreSQL. Java for internal tools.
"""


def test_suggest_from_text():
    s = suggest(SAMPLE)
    assert {"Kubernetes", "AWS", "Terraform", "Jenkins", "GitHub Actions", "Helm", "Prometheus",
            "Grafana", "Python", "Linux", "Docker", "PostgreSQL", "Java"} <= set(s["skills"])
    assert "JavaScript" not in s["skills"]  # "Java" must not imply JavaScript, nor the reverse
    assert s["target_titles"][0] == "DevOps Engineer"
    assert s["locations"] == ["Bengaluru"]
    assert s["years_experience"] == 2.5


def test_years_from_dates_when_not_stated():
    s = suggest("Engineer at A  Jan 2020 - Dec 2021\nEngineer at B  Jun 2021 - Dec 2022")
    assert s["years_experience"] == 3.0  # overlap counted once


def test_upload_docx_endpoint(client):
    h = signup(client)
    doc = Document()
    for line in SAMPLE.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    r = client.post("/api/profile/resume", headers=h,
                    files={"file": ("resume.docx", buf.getvalue(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    assert "Kubernetes" in r.json()["skills"]


def test_upload_rejects_bad_files(client):
    h = signup(client)
    r = client.post("/api/profile/resume", headers=h, files={"file": ("photo.png", b"\x89PNG....", "image/png")})
    assert r.status_code == 422
    big = b"x" * (2 * 1024 * 1024 + 10)
    r = client.post("/api/profile/resume", headers=h, files={"file": ("r.txt", big, "text/plain")})
    assert r.status_code == 422
    assert client.post("/api/profile/resume", files={"file": ("r.txt", b"hi", "text/plain")}).status_code == 401
