from datetime import UTC, datetime

from sqlalchemy import select

from app.db import SessionLocal
from app.ingest import upsert
from app.sources.base import NormalizedJob

from .conftest import PROFILE, signup


def _seed():
    now = datetime.now(UTC)
    jobs = [
        NormalizedJob("greenhouse", "acme:1", "DevOps Engineer", "Acme", "https://acme.test/1", "Bengaluru, India",
                      description="Kubernetes, AWS and Terraform. 1-3 years experience.", posted_at=now),
        NormalizedJob("adzuna", "a2", "DevOps Engineer", "Acme", "https://adzuna.test/2", "Bengaluru",
                      description="duplicate of the one above", posted_at=now),
        NormalizedJob("lever", "beta:3", "Frontend Developer", "Beta", "https://beta.test/3", "Pune",
                      description="React", posted_at=now),
        NormalizedJob("greenhouse", "gamma:4", "Site Reliability Engineer", "Gamma", "https://gamma.test/4",
                      "Remote", remote=True, description="Linux, AWS", posted_at=now),
    ]
    with SessionLocal() as db:
        return upsert(db, jobs)


def test_register_login_me(client):
    headers = signup(client)
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["email"] == "john.doe@example.com" and me["onboarded"] is False

    r = client.post("/api/auth/login", data={"username": "John.Doe@Example.com", "password": "s3cret-pass"})
    assert r.status_code == 200 and r.json()["access_token"]


def test_duplicate_email_and_bad_password(client):
    signup(client)
    assert client.post("/api/auth/register", json={"name": "x", "email": "john.doe@example.com",
                                                   "password": "another-pass"}).status_code == 409
    bad = client.post("/api/auth/login", data={"username": "john.doe@example.com", "password": "nope-nope"})
    assert bad.status_code == 401


def test_requires_auth(client):
    assert client.get("/api/jobs").status_code == 401


def test_onboarding_flow(client):
    h = signup(client)
    assert client.put("/api/profile", json=PROFILE, headers=h).status_code == 200
    r = client.put("/api/sources", json={"sources": ["greenhouse", "adzuna", "linkedin", "naukri"]}, headers=h)
    assert r.status_code == 200
    assert {s["key"] for s in r.json() if s["selected"]} == {"greenhouse", "adzuna", "linkedin", "naukri"}
    assert client.get("/api/auth/me", headers=h).json()["onboarded"] is True

    links = client.get("/api/quick-links", headers=h).json()
    assert any(link["source"] == "linkedin" and "linkedin.com/jobs" in link["url"] for link in links)
    assert all(link["source"] in {"linkedin", "naukri"} for link in links)

    # Priority order (LinkedIn, Naukri, ...), and the window reaches the link.
    r = client.put("/api/sources", json={"sources": ["greenhouse", "naukri", "indeed", "wellfound", "linkedin"]},
                   headers=h)
    order = list(dict.fromkeys(link["source"] for link in client.get("/api/quick-links", headers=h).json()))
    assert order == ["linkedin", "naukri", "wellfound", "indeed"]
    hourly = client.get("/api/quick-links", params={"hours": 1}, headers=h).json()
    assert "f_TPR=r3600" in hourly[0]["url"]


def test_unknown_source_rejected(client):
    h = signup(client)
    assert client.put("/api/sources", json={"sources": ["monster"]}, headers=h).status_code == 422


def test_feed_filters_dedupes_and_ranks(client):
    h = signup(client)
    client.put("/api/profile", json=PROFILE, headers=h)
    client.put("/api/sources", json={"sources": ["greenhouse", "adzuna"]}, headers=h)  # no lever
    assert _seed() == 4

    feed = client.get("/api/jobs", headers=h).json()
    titles = [(j["company"], j["title"]) for j in feed["jobs"]]
    assert ("Beta", "Frontend Developer") not in titles          # lever not selected
    assert titles.count(("Acme", "DevOps Engineer")) == 1         # duplicate across sources removed
    assert feed["jobs"][0]["company"] == "Acme"                   # best match first
    assert "kubernetes" in feed["jobs"][0]["matched_skills"]

    remote = client.get("/api/jobs", params={"remote_only": True}, headers=h).json()
    assert [j["company"] for j in remote["jobs"]] == ["Gamma"]


def test_tracker(client):
    h = signup(client)
    client.put("/api/profile", json=PROFILE, headers=h)
    client.put("/api/sources", json={"sources": ["greenhouse"]}, headers=h)
    _seed()
    job_id = client.get("/api/jobs", headers=h).json()["jobs"][0]["id"]

    assert client.put(f"/api/jobs/{job_id}/status", json={"status": "applied"}, headers=h).json()["status"] == "applied"
    assert [j["id"] for j in client.get("/api/jobs", params={"tab": "applied"}, headers=h).json()["jobs"]] == [job_id]
    assert client.get("/api/jobs/stats", headers=h).json()["tracker"] == {"applied": 1}

    client.put(f"/api/jobs/{job_id}/status", json={"status": "hidden"}, headers=h)
    assert job_id not in [j["id"] for j in client.get("/api/jobs", headers=h).json()["jobs"]]

    assert client.put(f"/api/jobs/{job_id}/status", json={"status": "bogus"}, headers=h).status_code == 422


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").status_code == 200
    assert "hirescope_http_requests_total" in client.get("/metrics").text


def test_freshness_filter_in_hours(client):
    from datetime import timedelta

    h = signup(client)
    client.put("/api/profile", json=PROFILE, headers=h)
    client.put("/api/sources", json={"sources": ["greenhouse"]}, headers=h)
    now = datetime.now(UTC)
    with SessionLocal() as db:
        upsert(db, [
            NormalizedJob("greenhouse", "new:1", "DevOps Engineer", "Fresh", "https://f.test/1", "Bengaluru",
                          posted_at=now - timedelta(minutes=20)),
            NormalizedJob("greenhouse", "old:2", "DevOps Engineer", "Older", "https://o.test/2", "Bengaluru",
                          posted_at=now - timedelta(hours=5)),
        ])
    companies = lambda hours: {j["company"] for j in client.get(  # noqa: E731
        "/api/jobs", params={"posted_within_hours": hours}, headers=h).json()["jobs"]}
    assert companies(1) == {"Fresh"}
    assert companies(24) == {"Fresh", "Older"}
    assert client.get("/api/jobs", params={"posted_within_hours": 169}, headers=h).status_code == 422


def test_platform_and_level_filters(client):
    h = signup(client)
    client.put("/api/profile", json=PROFILE, headers=h)
    client.put("/api/sources", json={"sources": ["greenhouse", "lever"]}, headers=h)
    now = datetime.now(UTC)
    with SessionLocal() as db:
        upsert(db, [
            NormalizedJob("greenhouse", "s:1", "Senior DevOps Engineer", "Sen", "https://s.test/1", "Bengaluru",
                          description="6+ years of experience with Kubernetes", posted_at=now),
            NormalizedJob("lever", "j:2", "DevOps Engineer", "Jun", "https://j.test/2", "Bengaluru",
                          description="0-2 years experience, AWS", posted_at=now),
            NormalizedJob("lever", "u:3", "DevOps Engineer", "Unk", "https://u.test/3", "Bengaluru",
                          description="Terraform", posted_at=now),
        ])
    get = lambda **p: client.get("/api/jobs", params=p, headers=h)  # noqa: E731
    companies = lambda **p: {j["company"] for j in get(**p).json()["jobs"]}  # noqa: E731

    assert companies(sources="lever") == {"Jun", "Unk"}
    assert companies(levels="senior") == {"Sen"}
    assert companies(levels="entry,unknown") == {"Jun", "Unk"}
    assert companies(sources="greenhouse", levels="entry") == set()

    job = next(j for j in get().json()["jobs"] if j["company"] == "Sen")
    assert job["level"] == "senior" and job["years_min"] == 6 and job["first_seen_at"]

    assert get(sources="linkedin").status_code == 422
    assert get(levels="guru").status_code == 422

    # Years asked: Sen wants 6+, Jun 0-2, Unk doesn't say.
    assert companies(max_years=3) == {"Jun", "Unk"}
    assert companies(max_years=3, include_unstated=False) == {"Jun"}
    assert companies(max_years=6) == {"Sen", "Jun", "Unk"}
    assert get(max_years=-1).status_code == 422


def test_upsert_trims_long_values_on_update_too():
    # Postgres rejects strings longer than the column; a re-fetched posting listing many cities used to fail
    # the whole batch on update.
    from app.models import Job

    many_cities = "; ".join(f"City {i}, Example State, USA" for i in range(40))
    with SessionLocal() as db:
        for location in ("Pune", many_cities):
            job = NormalizedJob("greenhouse", "long:1", "DevOps Engineer", "Acme", "https://acme.test/9", location)
            upsert(db, [job])
        job = db.scalar(select(Job).where(Job.external_id == "long:1"))
        assert len(many_cities) > 300
        assert len(job.location) == 300


def test_api_responses_are_never_cached(client):
    # The live site proxies /api through Vercel; per-user answers must not land in a shared cache.
    assert client.get("/api/auth/me").headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/healthz").headers


def test_india_first_only_and_anywhere(client):
    from app.routers.jobs import in_india

    assert in_india("Bengaluru, Karnataka") and in_india("Remote - India") and in_india("Gurgaon")
    assert not in_india("Remote") and not in_india("Dublin, Ireland") and not in_india("Indianapolis, IN")

    h = signup(client)
    client.put("/api/profile", json={**PROFILE, "locations": ["Bengaluru"], "remote_ok": True}, headers=h)
    client.put("/api/sources", json={"sources": ["greenhouse"]}, headers=h)
    now = datetime.now(UTC)
    with SessionLocal() as db:
        upsert(db, [
            # Abroad but a perfect title and remote: outscores the Pune job on fit.
            NormalizedJob("greenhouse", "ie:1", "DevOps Engineer", "Abroad", "https://a.test/1", "Remote - Ireland",
                          remote=True, description="Kubernetes AWS Terraform Jenkins", posted_at=now),
            NormalizedJob("greenhouse", "in:2", "Cloud Engineer", "Desi", "https://d.test/2", "Pune, India",
                          description="AWS", posted_at=now),
        ])
    order = lambda **p: [j["company"] for j in client.get("/api/jobs", params=p, headers=h).json()["jobs"]]  # noqa: E731
    assert order(region="anywhere") == ["Abroad", "Desi"]        # by fit only
    assert order() == ["Desi", "Abroad"]                         # default: India first
    assert order(region="india") == ["Desi"]
    assert client.get("/api/jobs", params={"region": "mars"}, headers=h).status_code == 422


def test_refetch_updates_posted_at():
    from app.models import Job

    with SessionLocal() as db:
        upsert(db, [NormalizedJob("greenhouse", "p:1", "DevOps Engineer", "Acme", "https://p.test/1", "Pune",
                                  posted_at=datetime(2026, 12, 10, tzinfo=UTC))])
        upsert(db, [NormalizedJob("greenhouse", "p:1", "DevOps Engineer", "Acme", "https://p.test/1", "Pune",
                                  posted_at=datetime(2026, 11, 1, tzinfo=UTC))])
        job = db.scalar(select(Job).where(Job.external_id == "p:1"))
        assert (job.posted_at.month, job.posted_at.day) == (11, 1)
