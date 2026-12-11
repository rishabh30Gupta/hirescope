from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

from app.db import SessionLocal
from app.ingest import upsert
from app.routers.referral import NOTE_LIMIT, draft_note
from app.sources.base import NormalizedJob

from .conftest import PROFILE, signup


def _jobs(client, h):
    client.put("/api/profile", json=PROFILE, headers=h)
    client.put("/api/sources", json={"sources": ["greenhouse"]}, headers=h)
    now = datetime.now(UTC)
    with SessionLocal() as db:
        upsert(db, [
            NormalizedJob("greenhouse", "r:1", "DevOps Engineer", "Acme Corp", "https://acme.test/1", "Bengaluru",
                          description="Kubernetes, AWS and Terraform. 1-3 years experience.", posted_at=now),
            NormalizedJob("greenhouse", "r:2", "Site Reliability Engineer", "Acme Corp", "https://acme.test/2",
                          "Bengaluru", description="Kubernetes", posted_at=now),
            NormalizedJob("greenhouse", "r:3", "DevOps Engineer", "Other Co", "https://other.test/3", "Bengaluru",
                          description="AWS", posted_at=now),
        ])
    return {(j["company"], j["title"]): j for j in client.get("/api/jobs", headers=h).json()["jobs"]}


def test_referral_draft_and_people_link(client):
    h = signup(client)
    jobs = _jobs(client, h)
    r = client.get(f"/api/jobs/{jobs['Acme Corp', 'DevOps Engineer']['id']}/referral", headers=h).json()

    assert r["message"].startswith("Hi,\n")
    assert "DevOps Engineer role at Acme Corp: https://acme.test/1" in r["message"]
    assert "mostly with Kubernetes, AWS and Terraform" in r["message"]
    assert r["message"].rstrip().endswith("John Doe")
    assert len(r["connection_note"]) <= NOTE_LIMIT and r["connection_note"].endswith("Thanks, John")

    url = urlparse(r["people_search_url"])
    assert url.netloc == "www.linkedin.com" and url.path == "/search/results/people/"
    assert parse_qs(url.query)["keywords"] == ["Acme Corp"]
    assert r["asked_at"] is None and r["asked_this_job"] is False

    assert client.get("/api/jobs/999999/referral", headers=h).status_code == 404


def test_mark_asked_shows_on_the_companys_jobs(client):
    h = signup(client)
    jobs = _jobs(client, h)
    dev, sre = jobs["Acme Corp", "DevOps Engineer"]["id"], jobs["Acme Corp", "Site Reliability Engineer"]["id"]

    r = client.put(f"/api/jobs/{dev}/referral", headers=h).json()
    assert r["asked_this_job"] is True and r["asked_at"]
    assert client.put(f"/api/jobs/{dev}/referral", headers=h).status_code == 200   # idempotent

    feed = {j["title"] + "@" + j["company"]: j for j in client.get("/api/jobs", headers=h).json()["jobs"]}
    assert feed["DevOps Engineer@Acme Corp"]["referral_asked_at"]
    assert feed["Site Reliability Engineer@Acme Corp"]["referral_asked_at"]   # same company
    assert feed["DevOps Engineer@Other Co"]["referral_asked_at"] is None
    other = client.get(f"/api/jobs/{sre}/referral", headers=h).json()
    assert other["asked_at"] and other["asked_this_job"] is False

    r = client.delete(f"/api/jobs/{dev}/referral", headers=h).json()
    assert r["asked_this_job"] is False and r["asked_at"] is None

    # Another user never sees this user's marks.
    h2 = signup(client, email="jane.doe@example.com")
    _jobs(client, h2)
    client.put(f"/api/jobs/{dev}/referral", headers=h)
    assert client.get(f"/api/jobs/{dev}/referral", headers=h2).json()["asked_at"] is None


def test_connection_note_fits_linkedins_limit():
    note = draft_note("John Doe", "Principal " * 40 + "Engineer", "Example " * 10, 12, ["Kubernetes", "AWS", "Go"])
    assert len(note) <= NOTE_LIMIT
    short = draft_note("John Doe", "DevOps Engineer", "Acme", 0, [])
    assert "experience" not in short and short.startswith("Hi, I'm applying for the DevOps Engineer role at Acme")
