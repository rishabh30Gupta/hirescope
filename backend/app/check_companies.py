"""Checks every board in companies.yaml and prints how many jobs each has.

    python -m app.check_companies
"""

import httpx

from .config import get_settings
from .ingest import load_companies

URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
}


def main() -> None:
    companies = load_companies(get_settings().companies_file)
    dead = 0
    with httpx.Client(timeout=15) as client:
        for ats, entries in companies.items():
            for c in entries:
                url = URLS[ats].format(slug=c["slug"])
                try:
                    r = client.get(url)
                    count = len(r.json().get("jobs", [])) if ats != "lever" else len(r.json()) if r.is_success else 0
                    ok = r.is_success
                except (httpx.HTTPError, ValueError):
                    ok, count = False, 0
                dead += not ok
                print(f"{'OK  ' if ok else 'DEAD'} {ats:<10} {c['slug']:<20} {count:>4} jobs")
    print(f"\n{dead} dead board(s). Remove or fix them in companies.yaml.")


if __name__ == "__main__":
    main()
