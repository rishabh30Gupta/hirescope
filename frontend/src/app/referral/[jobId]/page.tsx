"use client";

import { ArrowUpRight, Check, Copy, Users } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { api, type Referral } from "@/lib/api";
import { useUser } from "@/lib/useUser";

const NOTE_LIMIT = 300;

/** Puts their first name into the draft's greeting ("Hi," becomes "Hi Asha,"). The name stays in this window. */
function greet(text: string, name: string): string {
  return text.replace(/^Hi[^,\n]*,/, name.trim() ? `Hi ${name.trim()},` : "Hi,");
}

function day(iso: string): string {
  const t = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
  return t.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** Small window for asking a connection for a referral. Hirescope drafts; you pick the person and send it. */
export default function ReferralWindow() {
  const user = useUser({ requireOnboarded: true });
  const { jobId } = useParams<{ jobId: string }>();
  const [ref, setRef] = useState<Referral | null>(null);
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const [note, setNote] = useState("");
  const [copied, setCopied] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) return;
    api.referral(Number(jobId))
      .then((r) => { setRef(r); setMessage(r.message); setNote(r.connection_note); document.title = `Referral · ${r.company}`; })
      .catch((e) => setError(e instanceof Error ? e.message : "Couldn't load the referral draft"));
  }, [user, jobId]);

  function rename(v: string) {
    setName(v);
    setMessage((m) => greet(m, v));
    setNote((n) => greet(n, v));
  }

  async function copy(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(id);
      setTimeout(() => setCopied((c) => (c === id ? "" : c)), 1500);
    } catch {
      setError("Your browser blocked copying. Select the text and copy it instead");
    }
  }

  async function mark(asked: boolean) {
    if (!ref) return;
    setBusy(true);
    try {
      setRef(await api.setReferralAsked(ref.job_id, asked));
      window.opener?.postMessage({ type: "hirescope:referral" }, window.location.origin);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save that");
    } finally {
      setBusy(false);
    }
  }

  const CopyBtn = ({ id, text, label }: { id: string; text: string; label: string }) => (
    <button className="icon-btn" onClick={() => copy(id, text)} aria-label={`Copy ${label}`} title={`Copy ${label}`}>
      {copied === id ? <Check className="icon" style={{ color: "var(--accent)" }} /> : <Copy className="icon" />}
    </button>
  );

  if (!user) return null;
  if (error && !ref) return <main className="answers"><p className="error" role="alert">{error}</p></main>;
  if (!ref) return <main className="answers" aria-busy="true" />;

  return (
    <main className="answers">
      <header className="stack-8">
        <span className="meta ink-3">Referral for</span>
        <h1 className="answers-title">{ref.title}</h1>
        <span className="small ink-2">{ref.company}</span>
      </header>

      <section className="stack-8">
        <h2 className="side-title">1. Find someone you know there</h2>
        <a className="btn btn-sm btn-primary" style={{ justifySelf: "start" }} href={ref.people_search_url}
          target="_blank" rel="noopener noreferrer">
          <Users className="icon" />People at {ref.company} on LinkedIn <ArrowUpRight className="icon" />
        </a>
        <p className="meta ink-3">Opens LinkedIn&apos;s own search for your 1st and 2nd connections there</p>
        <label className="field">
          <span className="meta ink-3">Their first name, to fill in the greeting</span>
          <input className="input" value={name} onChange={(e) => rename(e.target.value)} autoComplete="off"
            placeholder="Optional" />
        </label>
      </section>

      <section className="stack-8">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 className="side-title">2. Message a connection</h2>
          <CopyBtn id="message" text={message} label="message" />
        </div>
        <textarea className="input textarea" rows={10} value={message} onChange={(e) => setMessage(e.target.value)}
          aria-label="Referral message, editable" />
      </section>

      <section className="stack-8">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 className="side-title">Or a note with a connection request</h2>
          <CopyBtn id="note" text={note} label="connection note" />
        </div>
        <textarea className="input textarea" rows={4} value={note} onChange={(e) => setNote(e.target.value)}
          aria-label="Connection note, editable" />
        <p className={`meta num ${note.length > NOTE_LIMIT ? "error" : "ink-3"}`}>
          {note.length}/{NOTE_LIMIT} characters, LinkedIn&apos;s limit for a note
        </p>
      </section>

      {error && <p className="error" role="alert">{error}</p>}

      <section className="stack-8">
        <h2 className="side-title">3. Keep track</h2>
        {ref.asked_this_job ? (
          <div className="row" style={{ justifyContent: "space-between" }}>
            <span className="small ink-2"><Check className="icon" /> Asked on {ref.asked_at && day(ref.asked_at)}</span>
            <button className="btn btn-sm" disabled={busy} onClick={() => mark(false)}>Undo</button>
          </div>
        ) : (
          <>
            {ref.asked_at && (
              <p className="small ink-2">You asked someone at {ref.company} on {day(ref.asked_at)}, for another role</p>
            )}
            <button className="btn btn-sm" style={{ justifySelf: "start" }} disabled={busy} onClick={() => mark(true)}>
              I asked for a referral
            </button>
          </>
        )}
      </section>

      <p className="meta ink-3">
        Hirescope only drafts. You choose who to ask and send it from LinkedIn yourself; nothing about them is saved
      </p>
    </main>
  );
}
