# Going live

Hirescope runs on an Oracle Cloud Always Free ARM VM with k3s, deployed by ArgoCD from the OpsPilot repo, at a free
DuckDNS hostname with a Let's Encrypt certificate. The local k3d cluster stays as it is; the cloud cluster gets its
own values, secrets and ArgoCD.

Everything below uses personal accounts only (Oracle, DuckDNS, GitHub, Telegram). Nothing from work.

| Phase | What | Who | Status |
|---|---|---|---|
| 1 | Images for x86 and ARM | Claude | in review |
| 2 | Oracle VM, k3s, ArgoCD, monitoring | owner: account + API key; Claude: Terraform | |
| 3 | DuckDNS hostname and HTTPS | owner: DuckDNS subdomain; Claude: cert-manager + ingress | |
| 4 | Secrets for the cloud cluster, auto-deploy | owner: `OPSPILOT_TOKEN`; Claude: sealing, `bump-gitops` | |
| 5 | Nightly Postgres backups, Telegram alerts | owner: Telegram bot; Claude: CronJob, restore test, receiver | |
| 6 | Rate limits, delete account, privacy page, security headers | Claude | |
| 7 | Launch checks: real ingest, Trivy on deployed images, HTTPS, a test alert | both | |

## 1. Images for x86 and ARM

CI builds each image on a native x86 runner and a native ARM runner (`ubuntu-24.04-arm`, free for public repos),
scans both with Trivy, and on main pushes them by digest. The `manifest` job joins the two digests under
`sha-<commit>` and `latest`, so the same tag pulls the right image on a laptop and on the VM.

## 2. Oracle Cloud VM

Owner:

1. Sign up at cloud.oracle.com with a personal email. A card is needed for verification; Always Free resources aren't
   charged. Pick a home region near India (Mumbai or Hyderabad). It can't be changed later.
2. Optional: upgrade to Pay As You Go. Oracle can reclaim idle Always Free VMs; a PAYG account keeps them, and stays
   free while usage is within Always Free limits. Set a budget alert at ₹1 if you do.
3. Create an API signing key (Profile → API keys) and keep the private key outside any repo.

Claude, with `~/opspilot/infra/terraform/oci` (already there: ARM A1.Flex VM, k3s on first boot, only 80/443 public,
SSH and the Kubernetes API limited to your IP):

- Reserve the public IP so it survives a VM rebuild, since DuckDNS points at it.
- `terraform apply`, then install ArgoCD and kube-prometheus-stack with the same modules as the local cluster.
- A separate GitOps tree for the cloud cluster so changes to one cluster never reach the other.

If the apply fails with "Out of host capacity", ARM capacity in that region is full. Retry later or with a different
availability domain.

## 3. DuckDNS and HTTPS

Owner:

1. Sign in at duckdns.org with your personal GitHub account.
2. Add a subdomain, for example `hirescope`, and set its IP to the VM's reserved public IP from step 2.
3. Check: `dig +short hirescope.duckdns.org` prints that IP.

The IP is reserved, so the record never needs updating and the DuckDNS token stays out of the cluster.

Claude:

- cert-manager with a Let's Encrypt ClusterIssuer using the HTTP-01 challenge through Traefik (staging issuer first,
  then production, to stay inside rate limits).
- The ingress gets `tls` for `hirescope.duckdns.org`; HTTP redirects to HTTPS; `CORS_ORIGINS` set to the https URL.

Done when `https://hirescope.duckdns.org` loads with a valid certificate.

A custom domain later only changes the ingress host and CORS in the cloud values file.

## 4. Secrets and auto-deploy

- The cloud cluster's Sealed Secrets controller has its own key: seal new secrets for it with
  `seal-hirescope-secrets.sh` against that cluster. The local sealed file can't be decrypted there.
- Owner: create a fine-grained token with Contents read/write on `rishabh30Gupta/opspilot` only, and add it to the
  Hirescope repo as `OPSPILOT_TOKEN`. `bump-gitops` then updates the image tag after every main build.

## 5. Backups and alerts

- A nightly `pg_dump` CronJob to Oracle Object Storage (free tier), keeping 14 days, plus one restore into a throwaway
  database to prove the backups work.
- Owner: create a Telegram bot with @BotFather and send it a message; Claude seals the bot token and points
  Alertmanager at it.

## 6. Before strangers sign up

- Rate limits on login, signup and resume upload.
- "Delete my account": removes profile, kit, tracker and account.
- A privacy page: what is stored, resumes are never kept, the kit is encrypted.
- Security headers (HSTS, CSP, frame-ancestors) and a minimum password strength.

## 7. Launch

A real ingest on the cloud cluster, Trivy on the deployed images, an HTTPS check, and one alert fired on purpose to
confirm Telegram works. Then share the link.
