from datetime import UTC, datetime

from app.db import SessionLocal
from app.models import IngestRun, Job


def _metric(body: str, name: str, source: str) -> float | None:
    prefix = f'{name}{{source="{source}"}} '
    for line in body.splitlines():
        if line.startswith(prefix):
            return float(line[len(prefix):])
    return None


def test_ingest_metrics_report_latest_run_per_source(client):
    ok_at = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    with SessionLocal() as db:
        db.add_all([
            IngestRun(source="greenhouse", ok=True, fetched=40, finished_at=ok_at),
            IngestRun(source="greenhouse", ok=False, fetched=0, error="timeout", finished_at=datetime.now(UTC)),
            IngestRun(source="lever", ok=True, fetched=12, finished_at=ok_at),
            IngestRun(source="ashby", ok=True, fetched=3),  # still running: not reported yet
            Job(source="lever", external_id="1", title="DevOps Engineer", company="Example Co",
                url="https://example.com/jobs/1", fingerprint="example co|devops engineer|bengaluru"),
        ])
        db.commit()

    body = client.get("/metrics").text

    assert _metric(body, "hirescope_ingest_last_run_success", "greenhouse") == 0
    assert _metric(body, "hirescope_ingest_last_run_success", "lever") == 1
    assert _metric(body, "hirescope_ingest_last_run_success", "ashby") is None
    # A failed run doesn't move the last-success time.
    assert _metric(body, "hirescope_ingest_last_success_timestamp_seconds", "greenhouse") == ok_at.timestamp()
    assert _metric(body, "hirescope_ingest_last_run_fetched", "lever") == 12
    assert _metric(body, "hirescope_jobs", "lever") == 1
