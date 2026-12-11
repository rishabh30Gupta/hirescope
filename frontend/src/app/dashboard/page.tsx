"use client";

import { ArrowUpRight, ChevronLeft, ChevronRight, ClipboardList, Inbox, LogOut, Search, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Wordmark } from "@/components/Brand";
import { JobCard } from "@/components/JobCard";
import { api, auth, LEVELS, PLATFORM_LABEL, type Feed, type Job, type JobStatus, type QuickLink } from "@/lib/api";
import { useUser } from "@/lib/useUser";

const TABS = [
  { key: "matches", label: "Matches" },
  { key: "saved", label: "Saved" },
  { key: "applied", label: "Applied" },
  { key: "interviewing", label: "Interviewing" },
  { key: "offer", label: "Offers" },
  { key: "hidden", label: "Hidden" },
] as const;
type Tab = (typeof TABS)[number]["key"];
const PAGE = 30;
const FRESHNESS = [[1, "1 hour"], [6, "6 hours"], [24, "24 hours"], [72, "3 days"], [168, "7 days"]] as const;
const PIPELINE = [["saved", "Saved"], ["applied", "Applied"], ["interviewing", "Interviewing"], ["offer", "Offers"]] as const;

function updated(iso: string | null) {
  if (!iso) return "";
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
  if (mins < 1) return "Updated just now";
  if (mins < 60) return `Updated ${mins} min ago`;
  return `Updated ${Math.round(mins / 60)} h ago`;
}

function toggle(list: string[], key: string): string[] {
  return list.includes(key) ? list.filter((k) => k !== key) : [...list, key];
}

export default function Dashboard() {
  const user = useUser({ requireOnboarded: true });
  const router = useRouter();
  const [tab, setTab] = useState<Tab>("matches");
  const [q, setQ] = useState("");
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [minScore, setMinScore] = useState(40);
  const [hours, setHours] = useState(168);
  const [platforms, setPlatforms] = useState<string[]>([]);     // the user's feed sources
  const [offPlatforms, setOffPlatforms] = useState<string[]>([]); // unticked in the filter
  const [offLevels, setOffLevels] = useState<string[]>([]);
  const [region, setRegion] = useState("india_first");     // India first, India only or anywhere
  const [maxYears, setMaxYears] = useState("");            // "" = any; else the most years a job may ask for
  const [includeUnstated, setIncludeUnstated] = useState(true);
  const [myYears, setMyYears] = useState<number | null>(null);
  const [feed, setFeed] = useState<Feed | null>(null);
  const [page, setPage] = useState(0);
  const [links, setLinks] = useState<QuickLink[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [indexed, setIndexed] = useState(0);
  const [loading, setLoading] = useState(false);
  const [sourcesReady, setSourcesReady] = useState(false);
  const [slow, setSlow] = useState(false); // first load still running after a few seconds (API waking up)
  const requestId = useRef(0);

  const load = useCallback(async () => {
    const id = ++requestId.current;
    setLoading(true);
    try {
      const params: Record<string, string | number | boolean> = { tab, q, remote_only: remoteOnly,
        min_score: tab === "matches" ? minScore : 0, posted_within_hours: hours, limit: PAGE, offset: page * PAGE };
      if (offPlatforms.length) params.sources = platforms.filter((p) => !offPlatforms.includes(p)).join(",");
      params.region = region;
      if (maxYears !== "") {
        params.max_years = maxYears;
        params.include_unstated = includeUnstated;
      }
      if (offLevels.length) params.levels = LEVELS.map((l) => l.key).filter((l) => !offLevels.includes(l)).join(",");
      // Everything unticked means nothing can match; skip the request.
      const none = (offPlatforms.length && offPlatforms.length >= platforms.length) || offLevels.length >= LEVELS.length;
      const next = none ? { jobs: [], total: 0, last_updated: null } : await api.feed(params);
      if (id === requestId.current) setFeed(next); // a newer request (filters changed) wins
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, [tab, q, remoteOnly, minScore, hours, page, platforms, offPlatforms, offLevels, maxYears, includeUnstated, region]);

  // Quick links carry the same "Posted within" (LinkedIn to the hour, Naukri and Indeed in days).
  useEffect(() => {
    if (!user) return;
    api.quickLinks(hours).then(setLinks).catch(() => setLinks([]));
  }, [user, hours]);

  // The referral window tells us when you mark an ask, so the card shows it without a reload.
  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (e.origin === window.location.origin && e.data?.type === "hirescope:referral") load();
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [load]);

  const loadStats = useCallback(() => {
    api.stats().then((s) => { setCounts(s.tracker); setIndexed(s.jobs_indexed); });
  }, []);

  useEffect(() => {
    if (!user) return;
    api.getProfile().then((p) => setMyYears(p.years_experience ?? null));
    api.sources().then((all) => {
      setPlatforms(all.filter((s) => s.kind === "feed" && s.selected).map((s) => s.key));
      setSourcesReady(true);
    });
    loadStats();
  }, [user, loadStats]);

  useEffect(() => {
    if (!user || !sourcesReady) return; // the feed depends on the user's sources; one request, not two
    const t = setTimeout(load, q ? 300 : 0); // debounce search typing
    return () => clearTimeout(t);
  }, [user, sourcesReady, load, q]);

  // The free API sleeps when idle; say so if the first load takes a while.
  useEffect(() => {
    if (feed) return setSlow(false);
    const t = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(t);
  }, [feed]);

  useEffect(() => setPage(0), [tab, q, remoteOnly, minScore, hours, offPlatforms, offLevels, maxYears, includeUnstated, region]);

  async function onStatus(job: Job, status: JobStatus | null) {
    await api.setStatus(job.id, status);
    setFeed((f) => {
      if (!f) return f;
      const stays = tab === "matches" ? status !== "hidden" : status === tab;
      const jobs = stays ? f.jobs.map((j) => (j.id === job.id ? { ...j, status } : j)) : f.jobs.filter((j) => j.id !== job.id);
      return { ...f, jobs, total: stays ? f.total : f.total - 1 };
    });
    loadStats();
  }

  if (!user) return null;
  const pages = feed ? Math.ceil(feed.total / PAGE) : 0;
  const showLead = tab === "matches" && page === 0 && !q && (feed?.jobs[0]?.score ?? 0) >= 70;

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Wordmark href="/dashboard" />
          <span className="spacer" />
          <Link href="/kit" className="btn btn-ghost btn-sm"><ClipboardList className="icon" />Application kit</Link>
          <Link href="/onboarding" className="btn btn-ghost btn-sm"><SlidersHorizontal className="icon" />Preferences</Link>
          <button className="btn btn-ghost btn-sm" onClick={() => { auth.clear(); router.replace("/login"); }}>
            <LogOut className="icon" />Sign out
          </button>
        </div>
      </header>

      <div className="shell">
        <aside className="side">
          <section className="side-group">
            <label className="field">
              <span className="side-title">Search</span>
              <span style={{ position: "relative" }}>
                <Search className="icon ink-3" style={{ position: "absolute", left: 12, top: 12 }} />
                <input className="input" style={{ paddingLeft: 36 }} value={q} onChange={(e) => setQ(e.target.value)}
                  placeholder="Title, company or city" />
              </span>
            </label>
            {tab === "matches" && (
              <>
                <label className="field">
                  <span className="row side-title" style={{ justifyContent: "space-between" }}>
                    Minimum fit <span className="mono" style={{ color: "var(--ink)" }}>{minScore}</span>
                  </span>
                  <input type="range" min={0} max={90} step={5} value={minScore}
                    onChange={(e) => setMinScore(Number(e.target.value))} />
                </label>
                <label className="field">
                  <span className="side-title">Posted within</span>
                  <select className="input" value={hours} onChange={(e) => setHours(Number(e.target.value))}>
                    {FRESHNESS.map(([h, label]) => <option key={h} value={h}>{label}</option>)}
                  </select>
                </label>
              </>
            )}
            <label className="field">
              <span className="side-title">Jobs in</span>
              <select className="input" value={region} onChange={(e) => setRegion(e.target.value)}>
                <option value="india_first">India first, then abroad</option>
                <option value="india">India only</option>
                <option value="anywhere">Anywhere, by fit</option>
              </select>
            </label>
            <label className="check">
              <input type="checkbox" checked={remoteOnly} onChange={(e) => setRemoteOnly(e.target.checked)} />
              Remote only
            </label>
          </section>

          <fieldset className="side-group filter-group">
            <legend className="side-title">Experience level</legend>
            {LEVELS.map((l) => (
              <label className="check" key={l.key}>
                <input type="checkbox" checked={!offLevels.includes(l.key)}
                  onChange={() => setOffLevels((o) => toggle(o, l.key))} />
                {l.label}
              </label>
            ))}
          </fieldset>

          <div className="side-group filter-group">
            <label className="field">
              <span className="side-title">Years asked</span>
              <select className="input" value={maxYears} onChange={(e) => setMaxYears(e.target.value)}>
                <option value="">Any</option>
                {myYears !== null && ![2, 5, 8].includes(myYears) && (
                  <option value={String(myYears)}>Up to my {myYears} years</option>
                )}
                {[2, 5, 8].map((y) => (
                  <option key={y} value={String(y)}>{`Up to ${y} years${myYears === y ? " (yours)" : ""}`}</option>
                ))}
              </select>
            </label>
            {maxYears !== "" && (
              <label className="check">
                <input type="checkbox" checked={includeUnstated} onChange={(e) => setIncludeUnstated(e.target.checked)} />
                Include jobs that don&apos;t say
              </label>
            )}
          </div>

          {platforms.length > 1 && (
            <fieldset className="side-group filter-group">
              <legend className="side-title">Platform</legend>
              {platforms.map((p) => (
                <label className="check" key={p}>
                  <input type="checkbox" checked={!offPlatforms.includes(p)}
                    onChange={() => setOffPlatforms((o) => toggle(o, p))} />
                  {PLATFORM_LABEL[p] ?? p}
                </label>
              ))}
            </fieldset>
          )}

          <section className="side-group" style={{ gap: 4 }}>
            <h2 className="side-title" style={{ marginBottom: 4 }}>Pipeline</h2>
            {PIPELINE.map(([k, label]) => (
              <div className="pipe-row" key={k}>
                <span>{label}</span><span className="mono" style={{ color: "var(--ink)" }}>{counts[k] ?? 0}</span>
              </div>
            ))}
          </section>

          {links.length > 0 && (
            <section className="side-group" style={{ gap: 4 }}>
              <h2 className="side-title">Search elsewhere</h2>
              <p className="meta ink-3" style={{ marginBottom: 4 }}>
                These sites don&apos;t share listings, so they open in a new tab, filtered to the same posted-within time
                where the site allows it
              </p>
              {links.map((l) => (
                <a key={l.url} href={l.url} target="_blank" rel="noopener noreferrer" className="side-link">
                  <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {l.name} <span className="ink-3">· {l.title}</span>
                  </span>
                  <span className="spacer" />
                  <ArrowUpRight className="icon" />
                </a>
              ))}
            </section>
          )}
        </aside>

        <main>
          <div className="page-head">
            <div className="stack-4">
              <h1 className="page-title">{TABS.find((t) => t.key === tab)?.label}</h1>
              <p className="small ink-3">
                {feed ? `${feed.total} of ${indexed.toLocaleString("en-IN")} indexed jobs` : " "}
                {tab === "matches" && feed?.last_updated ? ` · ${updated(feed.last_updated)}` : ""}
              </p>
            </div>
          </div>

          <nav className="tabs" role="tablist" aria-label="Job lists">
            {TABS.map((t) => (
              <button key={t.key} role="tab" className="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}>
                {t.label}
                {t.key !== "matches" && counts[t.key] ? <span className="mono">{counts[t.key]}</span> : null}
              </button>
            ))}
          </nav>

          <div className="sheet" aria-busy={loading || !feed} style={{ opacity: feed && loading ? 0.6 : 1, transition: "opacity 150ms" }}>
            {!feed && (
              <div role="status">
                <p className="loading-note">
                  {slow ? "Waking the server up. After a quiet spell the first load can take up to a minute" : "Loading matches"}
                </p>
                {[0, 1, 2, 3].map((i) => (
                  <div key={i} className="skeleton-row" aria-hidden="true">
                    <div className="skel" style={{ width: 32, height: 20 }} />
                    <div style={{ display: "grid", gap: 8 }}>
                      <div className="skel" style={{ width: "45%", height: 14 }} />
                      <div className="skel" style={{ width: "70%" }} />
                      <div className="skel" style={{ width: "35%" }} />
                    </div>
                  </div>
                ))}
              </div>
            )}
            {feed?.jobs.map((job, i) => (
              <JobCard key={job.id} job={job} onStatus={onStatus} lead={showLead && i === 0} />
            ))}
            {feed && feed.jobs.length === 0 && !loading && (
              <div className="empty">
                <Inbox className="icon" />
                <p style={{ fontWeight: 500 }}>{tab === "matches" ? "No matches with these filters" : "Nothing here yet"}</p>
                <p className="small ink-2" style={{ maxWidth: "44ch" }}>
                  {tab === "matches"
                    ? "New jobs come in every hour. Lower the minimum fit, widen the date range or add sources in Preferences."
                    : "Jobs you save or mark as applied show up here."}
                </p>
              </div>
            )}
          </div>

          {pages > 1 && (
            <div className="pager">
              <button className="icon-btn" aria-label="Previous page" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
                <ChevronLeft className="icon" />
              </button>
              <span className="small ink-2 mono">{page + 1} / {pages}</span>
              <button className="icon-btn" aria-label="Next page" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
                <ChevronRight className="icon" />
              </button>
            </div>
          )}
        </main>
      </div>
    </>
  );
}
