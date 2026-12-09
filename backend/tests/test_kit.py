from datetime import UTC, datetime

from sqlalchemy import select

from app.db import SessionLocal
from app.ingest import upsert
from app.models import ApplicationKit
from app.routers.kit import draft_note
from app.sources.base import NormalizedJob

from .conftest import PROFILE, signup

# Synthetic test data only.
KIT = {
    "phone": "+91 90000 00000",
    "current_city": "Bengaluru",
    "linkedin_url": "linkedin.com/in/john-doe-example",
    "notice_period": "30 days",
    "current_ctc_lpa": 8,
    "expected_ctc_lpa": 12.5,
    "willing_to_relocate": True,
    "intro": "I run the CI/CD and Kubernetes platform for a small team.",
    "answers": [{"question": "Why do you want to join?", "answer": "Example answer"}],
}


def test_kit_round_trip_is_encrypted_at_rest(client):
    h = signup(client)
    assert client.get("/api/kit", headers=h).json()["saved"] is False

    saved = client.put("/api/kit", json=KIT, headers=h).json()
    assert saved["saved"] is True and saved["linkedin_url"] == "https://linkedin.com/in/john-doe-example"
    assert client.get("/api/kit", headers=h).json()["expected_ctc_lpa"] == 12.5

    with SessionLocal() as db:
        raw = db.scalar(select(ApplicationKit.data))
    assert "90000" not in raw and "Bengaluru" not in raw     # ciphertext, not JSON

    assert client.delete("/api/kit", headers=h).status_code == 204
    assert client.get("/api/kit", headers=h).json()["saved"] is False


def test_kit_validation(client):
    h = signup(client)
    assert client.put("/api/kit", json={"phone": "call me maybe"}, headers=h).status_code == 422
    assert client.put("/api/kit", json={"expected_ctc_lpa": -1}, headers=h).status_code == 422
    assert client.get("/api/kit").status_code == 401


def test_job_kit_fields_and_note(client):
    h = signup(client)
    client.put("/api/profile", json=PROFILE, headers=h)
    client.put("/api/sources", json={"sources": ["greenhouse"]}, headers=h)
    with SessionLocal() as db:
        upsert(db, [NormalizedJob("greenhouse", "k:1", "DevOps Engineer", "Acme", "https://acme.test/1", "Bengaluru",
                                  description="Kubernetes, AWS and Terraform. 1-3 years experience.",
                                  posted_at=datetime.now(UTC))])
    job_id = client.get("/api/jobs", headers=h).json()["jobs"][0]["id"]

    before = client.get(f"/api/jobs/{job_id}/kit", headers=h).json()
    assert before["saved"] is False
    assert {f["key"] for f in before["fields"]} == {"name", "email", "experience", "skills"}

    client.put("/api/kit", json=KIT, headers=h)
    kit = client.get(f"/api/jobs/{job_id}/kit", headers=h).json()
    fields = {f["key"]: f["value"] for f in kit["fields"]}
    assert fields["phone"] == "+91 90000 00000" and fields["expected_ctc"] == "12.5 LPA"
    assert fields["relocate"] == "Yes" and fields["experience"] == "2 years"
    assert fields["skills"].startswith("Kubernetes, AWS, Terraform")      # job's skills first, usual spelling
    assert "Acme team" in kit["note"] and "DevOps Engineer role" in kit["note"]
    assert "mostly with Kubernetes, AWS and Terraform" in kit["note"]
    assert kit["answers"][0]["question"] == "Why do you want to join?"

    assert client.get("/api/jobs/999999/kit", headers=h).status_code == 404


def test_draft_note_only_states_facts():
    note = draft_note("John Doe", "SRE", "Acme", 0, [], "")
    assert "experience" not in note and note.endswith("John Doe")
    assert "1 year of experience, mostly with AWS and Linux" in draft_note("John Doe", "SRE", "Acme", 1,
                                                                            ["AWS", "Linux"], "")
