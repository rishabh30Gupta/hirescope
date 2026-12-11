# Hirescope

[![CI](https://github.com/rishabh30Gupta/hirescope/actions/workflows/ci.yml/badge.svg)](https://github.com/rishabh30Gupta/hirescope/actions/workflows/ci.yml)

A job portal for one job seeker. Describe the job you want, or fill it in from your resume, and Hirescope lists jobs from public job boards, each scored 0-100 for fit with the reasons shown.

**Live: [hirescope-puce.vercel.app](https://hirescope-puce.vercel.app)**

The API runs on a free instance that sleeps after 15 minutes without visitors, so the first load can take up to a minute.

## What it does

- **Explainable fit score:** skills 45, title 30, location 15, experience 10. Every job shows which of your skills it uses and what it asks for that you lack. No hidden ranking.
- **Jobs from public APIs only:** Greenhouse, Lever and Ashby boards, plus Adzuna, imported every hour. Each posting is read for its skills, years of experience and level.
- **Filters:** fit, posted within, remote, level, years asked and platform.
- **Tracker:** saved, applied, interviewing and offers.
- **Application kit:** your usual answers, stored encrypted, with a small window of copy buttons to keep beside an employer's form.
- **Referral drafts:** a message and a connection note for a referral, plus a link to LinkedIn's people search for that company. You choose who to ask and send it yourself. Hirescope never reads LinkedIn or sends anything.

## How it's built and shipped

| Part | Stack |
|---|---|
| API and import worker | Python, FastAPI, SQLAlchemy, Alembic, Prometheus metrics |
| Website | Next.js 15, React 19, TypeScript |
| CI | GitHub Actions: lint, tests, multi-arch images (amd64 and arm64), Trivy scans, a docker-compose smoke test |
| Live demo | Vercel (website), Render (API), Neon (Postgres), GitHub Actions (hourly import) |
| Kubernetes | Helm chart deployed by ArgoCD, Sealed Secrets, PrometheusRule alerts and a Grafana dashboard |

More detail: [docs/GO-LIVE.md](docs/GO-LIVE.md) covers the hosting.

## Run it locally

```bash
cp .env.example .env            # optional
docker compose up --build -d --wait
```

The website is then on http://localhost:3000. The worker imports jobs as it starts, then every hour.
