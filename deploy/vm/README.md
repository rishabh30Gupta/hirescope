# Hirescope on a single VM

The live demo runs here: one Oracle Cloud Always Free `VM.Standard.E2.1.Micro` (1 OCPU, 1 GB RAM, 2 GB swap), created by Terraform in the OpsPilot repo (`infra/terraform/oci`, `vm_mode = "compose"`). The Kubernetes setup (Helm chart, ArgoCD, Prometheus) needs more memory than that and runs on the k3d cluster; this is the same images on docker compose.

| Piece | What it does |
|---|---|
| `compose.yaml` | Postgres 17, Alembic migration, API, hourly ingest worker, website, Caddy. Images are the multi-arch GHCR builds, pinned by commit. Memory limits keep one service from starving the rest. |
| `Caddyfile` | HTTPS from Let's Encrypt (automatic once `SITE_ADDRESS` is a hostname), security headers, `/api` to FastAPI, the rest to Next.js. `/metrics` is not public. |
| `.env` (on the VM only) | Created by cloud-init with fresh `JWT_SECRET`, `DATA_KEY` and `POSTGRES_PASSWORD`. Never committed and never leaves the VM. |

## Deploy or update

```bash
scp deploy/vm/compose.yaml deploy/vm/Caddyfile ubuntu@<vm-ip>:/opt/hirescope/
ssh ubuntu@<vm-ip> 'cd /opt/hirescope && docker compose pull && docker compose up -d --wait'
```

To ship a new build, set `HIRESCOPE_TAG=sha-<commit>` in `/opt/hirescope/.env` (or bump the default in `compose.yaml`) and run the second line again.

## HTTPS

Point a DuckDNS hostname at the VM's IP, set `SITE_ADDRESS=<name>.duckdns.org` in `/opt/hirescope/.env`, then `docker compose up -d caddy`. Caddy gets and renews the certificate itself; ports 80 and 443 are open in both the OCI security list and the VM's iptables.
