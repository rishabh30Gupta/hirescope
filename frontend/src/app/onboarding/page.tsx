"use client";

import { ArrowLeft, ArrowRight, Building2, FileText, Globe, Rss, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Wordmark } from "@/components/Brand";
import { TagInput } from "@/components/TagInput";
import { api, type Profile, type ResumeSuggestion, type Source } from "@/lib/api";
import { useUser } from "@/lib/useUser";

const TITLE_SUGGESTIONS = ["DevOps Engineer", "Site Reliability Engineer", "Cloud Engineer", "Platform Engineer",
  "Backend Engineer", "Software Engineer", "Data Engineer"];
const SKILL_SUGGESTIONS = ["Kubernetes", "AWS", "GCP", "Azure", "Terraform", "Docker", "Jenkins", "CI/CD", "Python",
  "Linux", "Helm", "Prometheus", "Ansible", "Go"];
const CITY_SUGGESTIONS = ["Bengaluru", "Hyderabad", "Pune", "Chennai", "Gurugram", "Noida", "Mumbai"];
const SOURCE_ICON: Record<string, typeof Rss> = { adzuna: Rss, greenhouse: Building2, lever: Building2, ashby: Building2 };

const EMPTY: Profile = {
  target_titles: [], skills: [], years_experience: 0, locations: [], remote_ok: true,
  min_salary_lpa: null, job_types: ["full_time"], exclude_companies: [],
};

export default function Onboarding() {
  const user = useUser();
  const router = useRouter();
  const [step, setStep] = useState<1 | 2>(1);
  const [profile, setProfile] = useState<Profile>(EMPTY);
  const [sources, setSources] = useState<Source[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [resume, setResume] = useState<{ state: "idle" | "reading" | "done" | "error"; note: string }>(
    { state: "idle", note: "" });
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!user) return;
    api.getProfile().then(setProfile).catch(() => undefined); // editing an existing profile
    api.sources().then((list) => {
      const anySelected = list.some((s) => s.selected);
      // First time: pre-select every source so the dashboard isn't empty.
      setSources(anySelected ? list : list.map((s) => ({ ...s, selected: true })));
    });
  }, [user]);

  async function readResume(file: File) {
    setResume({ state: "reading", note: `Reading ${file.name}` });
    try {
      const s: ResumeSuggestion = await api.parseResume(file);
      const merge = (a: string[], b: string[]) => [...a, ...b.filter((x) => !a.some((y) => y.toLowerCase() === x.toLowerCase()))];
      const p = profile;
      const t = merge(p.target_titles, s.target_titles), k = merge(p.skills, s.skills), l = merge(p.locations, s.locations);
      const added = { titles: t.length - p.target_titles.length, skills: k.length - p.skills.length,
        cities: l.length - p.locations.length };
      setProfile({ ...p, target_titles: t, skills: k, locations: l,
        years_experience: p.years_experience || s.years_experience || 0 });
      const parts = [
        added.titles && `${added.titles} title${added.titles > 1 ? "s" : ""}`,
        added.skills && `${added.skills} skill${added.skills > 1 ? "s" : ""}`,
        added.cities && `${added.cities} cit${added.cities > 1 ? "ies" : "y"}`,
        !p.years_experience && s.years_experience != null && `${s.years_experience} years of experience`,
      ].filter(Boolean);
      setResume({ state: "done", note: parts.length
        ? `Filled ${parts.join(", ")} from ${file.name}. Check them below`
        : `Nothing new found in ${file.name}` });
    } catch (err) {
      setResume({ state: "error", note: err instanceof Error ? err.message : "Couldn't read this file" });
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const set = <K extends keyof Profile>(key: K, value: Profile[K]) => setProfile((p) => ({ ...p, [key]: value }));

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!profile.target_titles.length) return setError("Add at least one job title");
    setError("");
    setBusy(true);
    try {
      await api.putProfile(profile);
      setStep(2);
      window.scrollTo(0, 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  async function saveSources() {
    const keys = sources.filter((s) => s.selected).map((s) => s.key);
    if (!keys.length) return setError("Pick at least one source");
    setError("");
    setBusy(true);
    try {
      await api.putSources(keys);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
      setBusy(false);
    }
  }

  const toggle = (key: string) =>
    setSources((all) => all.map((x) => (x.key === key ? { ...x, selected: !x.selected } : x)));

  if (!user) return null;

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner"><Wordmark href="/dashboard" /></div>
      </header>
      <main className="onb">
        {step === 1 ? (
          <form className="stack-24" onSubmit={saveProfile}>
            <div className="onb-head">
              <span className="onb-steps mono">Step 1 of 2</span>
              <h1 className="page-title">What you&apos;re looking for</h1>
              <p className="ink-2">Every job is scored out of 100 against this. You can change it later</p>
            </div>
            <div className="resume-row">
              <FileText className="icon" />
              <div className="stack-4" style={{ minWidth: 0 }}>
                <span style={{ fontWeight: 500 }}>Fill from your resume</span>
                <span className={`small ${resume.state === "error" ? "error" : "ink-2"}`} role="status">
                  {resume.note || "PDF, DOCX or TXT up to 2 MB. Read once to fill the form, never stored"}
                </span>
              </div>
              <span className="spacer" />
              <input ref={fileRef} type="file" hidden accept=".pdf,.docx,.txt"
                onChange={(e) => e.target.files?.[0] && readResume(e.target.files[0])} />
              <button type="button" className="btn btn-sm" disabled={resume.state === "reading"}
                onClick={() => fileRef.current?.click()}>
                {resume.state === "reading" ? "Reading" : resume.state === "done" ? "Choose another" : "Upload resume"}
              </button>
            </div>
            <div className="panel">
              <TagInput label="Job titles" value={profile.target_titles} onChange={(v) => set("target_titles", v)}
                placeholder="DevOps Engineer" suggestions={TITLE_SUGGESTIONS} />
              <TagInput label="Skills" value={profile.skills} onChange={(v) => set("skills", v)}
                placeholder="Kubernetes" suggestions={SKILL_SUGGESTIONS} />
              <div className="grid-2">
                <label className="field">
                  Years of experience
                  <input className="input num" type="number" min={0} max={50} step={0.5} value={profile.years_experience}
                    onChange={(e) => set("years_experience", Number(e.target.value))} />
                </label>
                <label className="field">
                  <span>Minimum salary <span className="field-hint">LPA, optional</span></span>
                  <input className="input num" type="number" min={0} max={500} value={profile.min_salary_lpa ?? ""}
                    onChange={(e) => set("min_salary_lpa", e.target.value === "" ? null : Number(e.target.value))} />
                </label>
              </div>
              <div className="stack-12">
                <TagInput label="Cities" value={profile.locations} onChange={(v) => set("locations", v)}
                  placeholder="Bengaluru" suggestions={CITY_SUGGESTIONS} />
                <label className="check">
                  <input type="checkbox" checked={profile.remote_ok} onChange={(e) => set("remote_ok", e.target.checked)} />
                  Include remote jobs
                </label>
              </div>
              <TagInput label="Companies to hide" hint="optional" value={profile.exclude_companies}
                onChange={(v) => set("exclude_companies", v)} placeholder="Your current employer" />
            </div>
            <div className="onb-foot">
              {error && <p className="error" role="alert">{error}</p>}
              <span className="spacer" />
              <button className="btn btn-primary btn-lg" disabled={busy}>
                Choose sources <ArrowRight className="icon" />
              </button>
            </div>
          </form>
        ) : (
          <div className="stack-24">
            <div className="onb-head">
              <span className="onb-steps mono">Step 2 of 2</span>
              <h1 className="page-title">Where to look</h1>
              <p className="ink-2">
                Feeds fill your list automatically. Sites that don&apos;t allow other apps to list their jobs get a
                one-click search, pre-filled with your titles and city.
              </p>
            </div>
            {(["feed", "link"] as const).map((kind) => (
              <section key={kind} className="stack-8">
                <h2 className="side-title">{kind === "feed" ? "Feeds in your list" : "One-click searches"}</h2>
                <div className="choice-list">
                  {sources.filter((s) => s.kind === kind).map((s) => {
                    const Icon = kind === "feed" ? SOURCE_ICON[s.key] ?? Globe : Search;
                    return (
                      <label key={s.key} className="choice">
                        <input type="checkbox" checked={s.selected} onChange={() => toggle(s.key)} />
                        <Icon className="icon" />
                        <span className="stack-4">
                          <span style={{ fontWeight: 500 }}>{s.name}</span>
                          <span className="small ink-2">{s.description}</span>
                        </span>
                      </label>
                    );
                  })}
                </div>
              </section>
            ))}
            <div className="onb-foot">
              <button className="btn btn-ghost" onClick={() => setStep(1)}><ArrowLeft className="icon" /> Back</button>
              {error && <p className="error" role="alert">{error}</p>}
              <span className="spacer" />
              <button className="btn btn-primary btn-lg" disabled={busy} onClick={saveSources}>
                Show my jobs <ArrowRight className="icon" />
              </button>
            </div>
          </div>
        )}
      </main>
    </>
  );
}
