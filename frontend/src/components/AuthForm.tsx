"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Wordmark } from "@/components/Brand";
import { JobCard } from "@/components/JobCard";
import { api, auth, type Job } from "@/lib/api";

// Example rows for the preview beside the form. Labelled as an example on screen.
const day = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString();
const base = { url: "#", remote: false, salary_min: null, salary_max: null, currency: null, status: null, reasons: [],
  first_seen_at: day(0), years_max: null, referral_asked_at: null, in_india: true };
const EXAMPLE: Job[] = [
  { ...base, id: 1, source: "greenhouse", title: "DevOps Engineer", company: "Postman", location: "Bengaluru",
    level: "mid", years_min: 2, posted_at: day(0), score: 91, matched_skills: ["Kubernetes", "AWS", "Terraform", "Jenkins"], missing_skills: ["Prometheus"],
    breakdown: { skills: 36, title: 30, location: 15, experience: 10 } },
  { ...base, id: 2, source: "lever", title: "Site Reliability Engineer", company: "Razorpay", location: "Bengaluru",
    level: "senior", years_min: 5, posted_at: day(1), score: 73, matched_skills: ["Kubernetes", "Prometheus"], missing_skills: ["Go"],
    breakdown: { skills: 18, title: 30, location: 15, experience: 10 } },
  { ...base, id: 3, source: "adzuna", title: "Cloud Engineer", company: "Infosys", location: "Hyderabad",
    salary_min: 1_000_000, salary_max: 1_600_000, currency: "INR", level: null, years_min: null,
    posted_at: day(2), score: 43, matched_skills: ["AWS"], missing_skills: ["Azure"],
    breakdown: { skills: 18, title: 15, location: 0, experience: 10 } },
];

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const { access_token } = signup ? await api.register(name, email, password) : await api.login(email, password);
      auth.set(access_token);
      const me = await api.me();
      router.replace(me.onboarded ? "/dashboard" : "/onboarding");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <section className="auth-form">
        <Wordmark href={signup ? "/signup" : "/login"} />
        <form onSubmit={submit} noValidate={false}>
          <div className="auth-head">
            <h1 className="auth-title">{signup ? "Jobs ranked by how well they fit you" : "Sign in to Hirescope"}</h1>
            <p className="auth-sub">
              {signup
                ? "Company career pages and job boards in one list, scored against your skills, titles and cities"
                : "Your matches, saved jobs and applications are where you left them"}
            </p>
          </div>
          {signup && (
            <label className="field">
              Name
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} required autoComplete="name" />
            </label>
          )}
          <label className="field">
            Email
            <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required
              autoComplete="email" />
          </label>
          <label className="field">
            <span>Password {signup && <span className="field-hint">at least 8 characters</span>}</span>
            <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
              required minLength={signup ? 8 : undefined} autoComplete={signup ? "new-password" : "current-password"} />
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn btn-ink btn-lg" disabled={busy} type="submit">
            {busy ? "Signing in" : signup ? "Create account" : "Sign in"} {!busy && <ArrowRight className="icon" />}
          </button>
          <p className="small ink-2">
            {signup ? "Already have an account? " : "New to Hirescope? "}
            <Link href={signup ? "/login" : "/signup"} style={{ color: "var(--accent)", fontWeight: 500 }}>
              {signup ? "Sign in" : "Create an account"}
            </Link>
          </p>
        </form>
      </section>

      <aside className="auth-aside" aria-label="Example of a Hirescope job list">
        <div className="preview">
          <div className="sheet">
            {EXAMPLE.map((j, i) => <JobCard key={j.id} job={j} lead={i === 0} />)}
          </div>
          <p className="preview-cap meta ink-3">Example list for a DevOps engineer in Bengaluru with 2 years of experience</p>
        </div>
      </aside>
    </main>
  );
}
