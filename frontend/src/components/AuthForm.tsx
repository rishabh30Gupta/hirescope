"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Wordmark } from "@/components/Brand";
import { Sift } from "@/components/Sift";
import { api, auth } from "@/lib/api";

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

      <aside className="auth-aside">
        <Sift />
        <p className="sift-cap">
          Every posting gets a score from 0 to 100.
          <span className="ink-3"> Only the ones that fit you come through</span>
        </p>
      </aside>
    </main>
  );
}
