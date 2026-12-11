"use client";

import { Bookmark, BookmarkCheck, Briefcase, Check, ClipboardList, EyeOff, Eye, MapPin, ArrowUpRight, Clock, IndianRupee, Building2, Users } from "lucide-react";

import { Reading } from "@/components/Brand";
import { LEVELS, PLATFORM_LABEL, type Job, type JobStatus } from "@/lib/api";

const FACTORS = [
  { key: "skills", label: "Skills", max: 45 },
  { key: "title", label: "Title", max: 30 },
  { key: "location", label: "Location", max: 15 },
  { key: "experience", label: "Experience", max: 10 },
] as const;

export function ago(iso: string | null): string {
  if (!iso) return "";
  // API sends UTC without a zone suffix; treat it as UTC.
  const t = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z").getTime();
  const mins = Math.max(0, Math.floor((Date.now() - t) / 60_000));
  if (mins < 60) return mins <= 1 ? "Just now" : `${mins} min ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} h ago`;
  const days = Math.floor(hrs / 24);
  return days === 1 ? "Yesterday" : `${days} days ago`;
}

function salary(job: Job): string | null {
  if (job.currency !== "INR" || (!job.salary_min && !job.salary_max)) return null;
  const lpa = (n: number) => (n / 100_000).toFixed(n % 100_000 ? 1 : 0);
  if (job.salary_min && job.salary_max) return `${lpa(job.salary_min)}–${lpa(job.salary_max)} LPA`;
  return `${lpa((job.salary_max || job.salary_min) as number)} LPA`;
}

function experience(job: Job): string | null {
  const level = LEVELS.find((l) => l.key === job.level)?.label;
  const yrs = job.years_min == null ? null
    : job.years_max == null ? `${job.years_min}+ yrs` : `${job.years_min}–${job.years_max} yrs`;
  if (level && yrs) return `${level} · ${yrs}`;
  return level ?? yrs;
}

/** Opens the answers for this job in a small window beside the browser, to sit next to the application form. */
function openAnswers(jobId: number) {
  const w = 440;
  const h = Math.min(820, window.screen.availHeight - 80);
  const left = Math.max(0, window.screenX + window.outerWidth - w - 24);
  window.open(`/kit/${jobId}`, "hirescope-answers", `popup,width=${w},height=${h},left=${left},top=${window.screenY + 64}`);
}

/** Opens the referral drafts for this job in the same kind of small window. */
function openReferral(jobId: number) {
  const w = 460;
  const h = Math.min(860, window.screen.availHeight - 80);
  const left = Math.max(0, window.screenX + window.outerWidth - w - 24);
  window.open(`/referral/${jobId}`, "hirescope-referral", `popup,width=${w},height=${h},left=${left},top=${window.screenY + 64}`);
}

function shortDay(iso: string): string {
  const t = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
  return t.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

type Props = { job: Job; onStatus?: (job: Job, status: JobStatus | null) => void; lead?: boolean };

export function JobCard({ job, onStatus, lead = false }: Props) {
  const pay = salary(job);
  const exp = experience(job);
  const set = (s: JobStatus | null) => onStatus?.(job, s);

  const saved = job.status === "saved";

  return (
    <article className={lead ? "lead" : "job"}>
      <Reading score={job.score} />

      <div className="stack-8" style={{ minWidth: 0 }}>
        {lead && <span className="lead-label">Best fit right now</span>}
        <div className="stack-4">
          <h3 className="job-title">
            <a href={job.url} target="_blank" rel="noopener noreferrer" onClick={() => !job.status && set("saved")}>
              {job.title}
            </a>
          </h3>
          <div className="job-meta">
            <span className="row" style={{ gap: 4 }}><Building2 className="icon" />{job.company}</span>
            <span className="row" style={{ gap: 4 }}>
              <MapPin className="icon" />{job.location || "Location not listed"}{job.remote && job.location !== "Remote" ? " or remote" : ""}
            </span>
            {exp && <span className="row" style={{ gap: 4 }}><Briefcase className="icon" />{exp}</span>}
            {pay && <span className="row num" style={{ gap: 4 }}><IndianRupee className="icon" />{pay}</span>}
            {job.posted_at && <span className="row" style={{ gap: 4 }} title="When the company posted it"><Clock className="icon" />Posted {ago(job.posted_at).toLowerCase()}</span>}
          </div>
          <p className="meta ink-3">
            From {PLATFORM_LABEL[job.source] ?? job.source} · fetched {ago(job.first_seen_at).toLowerCase()}
            {job.referral_asked_at && <> · referral asked at {job.company} on {shortDay(job.referral_asked_at)}</>}
          </p>
        </div>

        {(job.matched_skills.length > 0 || job.missing_skills.length > 0) && (
          <div className="skills" aria-label="Skills">
            {job.matched_skills.map((s) => (
              <span className="skill-have" key={s}><Check className="icon" />{s}</span>
            ))}
            {job.missing_skills.slice(0, 3).map((s) => (
              <span className="skill-miss" key={s} title="Mentioned in the job, not in your profile">{s}</span>
            ))}
          </div>
        )}

        {lead && (
          <div className="breakdown" aria-label="Why this score">
            {FACTORS.map((f) => {
              const pts = job.breakdown?.[f.key] ?? 0;
              return (
                <div className="factor" key={f.key}>
                  <div className="row small" style={{ justifyContent: "space-between" }}>
                    <span className="ink-2">{f.label}</span>
                    <span className="mono meta ink-3">{pts}/{f.max}</span>
                  </div>
                  <span className={`factor-bar ${pts >= f.max ? "full" : ""}`}>
                    <i style={{ width: `${(pts / f.max) * 100}%` }} />
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {onStatus && (
        <div className="job-actions">
          {job.status === "applied" ? (
            <button className="btn btn-sm" onClick={() => set("interviewing")}>Got an interview</button>
          ) : job.status === "interviewing" ? (
            <button className="btn btn-sm" onClick={() => set("offer")}>Got an offer</button>
          ) : (
            <button className="btn btn-sm" onClick={() => set("applied")}>Mark applied</button>
          )}
          <button className="btn btn-sm" onClick={() => openAnswers(job.id)} title="Your answers for this form, in a small window">
            <ClipboardList className="icon" />Answers
          </button>
          <button className="btn btn-sm" onClick={() => openReferral(job.id)} title="Draft a referral request and find people there">
            <Users className="icon" />Referral
          </button>
          <a className={`btn btn-sm ${lead ? "btn-primary" : ""}`} href={job.url} target="_blank" rel="noopener noreferrer"
            onClick={() => !job.status && set("saved")}>
            Apply <ArrowUpRight className="icon" />
          </a>
          {(!job.status || saved) && (
            <button className="icon-btn" aria-pressed={saved} aria-label={saved ? "Unsave" : "Save"} title={saved ? "Unsave" : "Save"}
              onClick={() => set(saved ? null : "saved")}>
              {saved ? <BookmarkCheck className="icon" /> : <Bookmark className="icon" />}
            </button>
          )}
          {job.status === "hidden" ? (
            <button className="icon-btn" aria-label="Show again" title="Show again" onClick={() => set(null)}>
              <Eye className="icon" />
            </button>
          ) : (
            <button className="icon-btn" aria-label="Hide" title="Hide" onClick={() => set("hidden")}>
              <EyeOff className="icon" />
            </button>
          )}
        </div>
      )}
    </article>
  );
}
