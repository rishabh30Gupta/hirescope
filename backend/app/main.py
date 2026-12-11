"""Hirescope API."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, Counter, Histogram, generate_latest
from sqlalchemy import text

from .config import get_settings
from .db import engine, init_db
from .metrics import IngestCollector
from .routers import auth, jobs, kit, profile, referral

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

REQUESTS = Counter("hirescope_http_requests_total", "HTTP requests", ["method", "route", "code"])
LATENCY = Histogram("hirescope_http_request_duration_seconds", "HTTP latency", ["route"])
REGISTRY.register(IngestCollector())


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_settings().check_jwt_secret()
    get_settings().check_data_key()
    init_db()
    yield


app = FastAPI(title="Hirescope API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def metrics(request: Request, call_next):
    if request.url.path == "/metrics":
        return await call_next(request)
    route = request.scope.get("route")
    with LATENCY.labels(request.url.path if route is None else route.path).time():
        response = await call_next(request)
    route = request.scope.get("route")
    REQUESTS.labels(request.method, getattr(route, "path", "unmatched"), str(response.status_code)).inc()
    return response


@app.middleware("http")
async def no_store(request: Request, call_next):
    # API answers are per-user (tokens, profile, kit). Tell every proxy and CDN in front, such as
    # Vercel's rewrite, never to cache them.
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(jobs.router)
app.include_router(kit.router)
app.include_router(referral.router)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
def readyz():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
