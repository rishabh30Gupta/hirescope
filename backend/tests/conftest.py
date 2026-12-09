import os
import tempfile

import pytest

# Point the app at a throwaway SQLite DB before it's imported.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["JWT_SECRET"] = "test-secret"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    init_db()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def signup(client, email="john.doe@example.com", password="s3cret-pass"):
    r = client.post("/api/auth/register", json={"name": "John Doe", "email": email, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


PROFILE = {
    "target_titles": ["DevOps Engineer", "Site Reliability Engineer"],
    "skills": ["kubernetes", "aws", "terraform", "jenkins"],
    "years_experience": 2,
    "locations": ["Bengaluru"],
    "remote_ok": True,
}
