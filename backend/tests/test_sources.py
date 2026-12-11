import httpx

from app.enrich import enrich
from app.matching import score
from app.sources.adzuna import AdzunaSource
from app.sources.ats import AshbySource, GreenhouseSource, LeverSource
from app.sources.base import NormalizedJob, SearchQuery, strip_html
from app.sources.catalog import quick_search_url

Q = [SearchQuery("devops engineer", "Bengaluru")]


def client_for(routes: dict[str, object]) -> httpx.Client:
    def handler(req: httpx.Request):
        for prefix, body in routes.items():
            if str(req.url).startswith(prefix):
                return httpx.Response(200, json=body)
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_greenhouse_filters_by_keyword_and_normalizes():
    body = {"jobs": [
        {"id": 1, "title": "DevOps Engineer", "location": {"name": "Bengaluru"}, "absolute_url": "https://x/1",
         "content": "&lt;p&gt;K8s&lt;/p&gt;", "updated_at": "2026-12-01T10:00:00Z"},
        {"id": 2, "title": "Sales Manager", "location": {"name": "Mumbai"}, "absolute_url": "https://x/2"},
    ]}
    src = GreenhouseSource([{"name": "Acme", "slug": "acme"}])
    src.delay_seconds = 0
    jobs = src.fetch(client_for({"https://boards-api.greenhouse.io/v1/boards/acme/jobs": body}), Q)
    assert [j.title for j in jobs] == ["DevOps Engineer"]
    assert jobs[0].company == "Acme" and jobs[0].external_id == "acme:1" and jobs[0].posted_at.year == 2026


def test_lever_and_ashby():
    lever = [{"id": "a", "text": "Site Reliability Engineer (DevOps)", "hostedUrl": "https://l/a",
              "categories": {"location": "Remote"}, "workplaceType": "remote", "createdAt": 1764000000000}]
    ashby = {"jobs": [{"id": "b", "title": "DevOps Engineer", "jobUrl": "https://a/b", "location": "Pune",
                       "isRemote": False, "publishedAt": "2026-11-30T00:00:00Z"}]}
    c = client_for({"https://api.lever.co/v0/postings/beta": lever,
                    "https://api.ashbyhq.com/posting-api/job-board/gamma": ashby})
    lv, ab = LeverSource([{"slug": "beta"}]), AshbySource([{"slug": "gamma"}])
    lv.delay_seconds = ab.delay_seconds = 0
    assert lv.fetch(c, Q)[0].remote is True
    assert ab.fetch(c, Q)[0].location == "Pune"


def test_lever_reads_lists_and_additional():
    # Lever puts requirements in `lists`; years of experience there must reach enrichment.
    lever = [{"id": "a", "text": "DevOps Engineer", "hostedUrl": "https://l/a",
              "categories": {"location": "Bengaluru"},
              "descriptionPlain": "Join the platform team.",
              "lists": [{"text": "What we require", "content": "<li>3+ years of experience with Kubernetes</li>"},
                        {"text": "Nice to have", "content": ""}],
              "additionalPlain": "We sponsor visas."}]
    src = LeverSource([{"slug": "beta"}])
    src.delay_seconds = 0
    job = src.fetch(client_for({"https://api.lever.co/v0/postings/beta": lever}), Q)[0]
    assert job.description == ("Join the platform team.\n\nWhat we require: 3+ years of experience with Kubernetes"
                               "\n\nWe sponsor visas.")
    e = enrich(job.title, job.description)
    assert e.years_min == 3 and "Kubernetes" in e.skills


def test_board_failure_is_isolated():
    src = GreenhouseSource([{"slug": "missing"}])
    src.delay_seconds = 0
    assert src.fetch(client_for({}), Q) == []


def test_adzuna_disabled_without_keys_and_parses():
    assert AdzunaSource("", "").fetch(client_for({}), Q) == []
    body = {"results": [{"id": 9, "title": "DevOps Engineer", "company": {"display_name": "Acme"},
                         "location": {"display_name": "Bengaluru, Karnataka"}, "redirect_url": "https://adz/9",
                         "created": "2026-12-01T00:00:00Z", "salary_min": 1200000, "salary_max": 1800000}]}
    c = client_for({"https://api.adzuna.com/v1/api/jobs/in/search/1": body})
    jobs = AdzunaSource("id", "key", pages=1).fetch(c, Q)
    assert jobs[0].salary_max == 1800000 and jobs[0].currency == "INR"


def test_fingerprint_ignores_case_and_punctuation():
    a = NormalizedJob("x", "1", "DevOps Engineer", "Acme Inc.", "u", "Bengaluru, India")
    b = NormalizedJob("y", "2", "devops engineer", "ACME INC", "u", "bengaluru")
    assert a.fingerprint == b.fingerprint


def test_scoring_prefers_better_fit():
    args = dict(skills=["kubernetes", "aws", "terraform"], targets=["DevOps Engineer"], locations=["Bengaluru"],
                remote_ok=True, years=2)
    good = score("DevOps Engineer", "EKS, Terraform, 1-3 years", "Bengaluru", False, **args)
    bad = score("Accountant", "Tally, 8-12 years", "Delhi", False, **args)
    assert good.score > 70 > bad.score
    assert "kubernetes" in good.matched_skills          # matched via the 'eks' alias
    assert bad.missing_skills == ["kubernetes", "aws", "terraform"]


def test_quick_search_urls():
    assert "linkedin.com/jobs/search" in quick_search_url("linkedin", "DevOps Engineer", "Bengaluru", 2, True)
    assert quick_search_url("naukri", "DevOps Engineer", "Bengaluru", 2, False).startswith(
        "https://www.naukri.com/devops-engineer-jobs-in-bengaluru")
    assert quick_search_url("unknown", "x", "y", 1, False) is None


def test_quick_search_urls_follow_posted_within():
    from urllib.parse import parse_qs, urlparse
    q = lambda src, hours: parse_qs(urlparse(quick_search_url(src, "DevOps Engineer", "Pune", 2, False, hours)).query)  # noqa: E731
    assert q("linkedin", 1)["f_TPR"] == ["r3600"]          # LinkedIn filters to the second
    assert q("linkedin", 6)["f_TPR"] == ["r21600"]
    assert q("linkedin", 168)["f_TPR"] == ["r604800"]
    assert q("naukri", 1)["jobAge"] == ["1"] and q("naukri", 72)["jobAge"] == ["3"]
    assert q("naukri", 168)["jobAge"] == ["7"]
    assert q("indeed", 6)["fromage"] == ["1"] and q("indeed", 168)["fromage"] == ["7"]


def test_greenhouse_uses_first_published_not_updated_at():
    # updated_at moves whenever the company edits an old posting; it made old jobs look new.
    body = {"jobs": [{"id": 1, "title": "DevOps Engineer", "location": {"name": "Pune"}, "absolute_url": "https://x/1",
                      "first_published": "2026-11-01T09:00:00Z", "updated_at": "2026-12-10T10:00:00Z"}]}
    src = GreenhouseSource([{"name": "Acme", "slug": "acme"}])
    src.delay_seconds = 0
    job = src.fetch(client_for({"https://boards-api.greenhouse.io/v1/boards/acme/jobs": body}), Q)[0]
    assert (job.posted_at.month, job.posted_at.day) == (11, 1)


def test_strip_html():
    assert strip_html("<p>Hello&nbsp;<b>world</b></p><script>x()</script>") == "Hello world"
