"""Prometheus metrics read from the database at scrape time.

The ingest worker is a CronJob that exits after each run, so it can't be scraped. Each run writes one
IngestRun row per source; the API turns the latest row per source into gauges. Every API replica reports
the same values, so dashboards and alerts aggregate with max().
"""

import logging
from datetime import UTC

from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy import func, select

from .db import SessionLocal
from .models import IngestRun, Job

log = logging.getLogger(__name__)


class IngestCollector(Collector):
    def collect(self):
        success = GaugeMetricFamily(
            "hirescope_ingest_last_run_success",
            "1 if the latest ingest run for the source succeeded",
            labels=["source"],
        )
        last_ok = GaugeMetricFamily(
            "hirescope_ingest_last_success_timestamp_seconds",
            "When the source last finished an ingest run successfully",
            labels=["source"],
        )
        fetched = GaugeMetricFamily(
            "hirescope_ingest_last_run_fetched", "Jobs fetched by the latest ingest run", labels=["source"]
        )
        jobs = GaugeMetricFamily("hirescope_jobs", "Jobs stored, by source", labels=["source"])
        try:
            with SessionLocal() as db:
                latest = (
                    select(IngestRun.source, func.max(IngestRun.id).label("id")).group_by(IngestRun.source).subquery()
                )
                for run in db.scalars(select(IngestRun).join(latest, IngestRun.id == latest.c.id)):
                    if run.finished_at is None:
                        continue  # still running; keep reporting the previous state next scrape
                    success.add_metric([run.source], 1.0 if run.ok else 0.0)
                    fetched.add_metric([run.source], float(run.fetched))
                last_success = db.execute(
                    select(IngestRun.source, func.max(IngestRun.finished_at))
                    .where(IngestRun.ok)
                    .group_by(IngestRun.source)
                )
                for source, finished in last_success:
                    if finished is None:
                        continue
                    if finished.tzinfo is None:  # SQLite drops the zone; we always store UTC
                        finished = finished.replace(tzinfo=UTC)
                    last_ok.add_metric([source], finished.timestamp())
                for source, count in db.execute(select(Job.source, func.count()).group_by(Job.source)):
                    jobs.add_metric([source], float(count))
        except Exception:  # a database hiccup must not break /metrics for the HTTP counters
            log.exception("could not read ingest metrics")
            return
        yield success
        yield last_ok
        yield fetched
        yield jobs
