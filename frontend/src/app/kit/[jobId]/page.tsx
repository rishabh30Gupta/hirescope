"use client";

import { ArrowUpRight, Check, Copy } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { api, type JobKit } from "@/lib/api";
import { useUser } from "@/lib/useUser";

/** Small window that sits beside an application form: every answer with a copy button. */
export default function JobAnswers() {
  const user = useUser({ requireOnboarded: true });
  const { jobId } = useParams<{ jobId: string }>();
  const [kit, setKit] = useState<JobKit | null>(null);
  const [note, setNote] = useState("");
  const [copied, setCopied] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) return;
    api.jobKit(Number(jobId))
      .then((k) => { setKit(k); setNote(k.note); document.title = `Answers · ${k.company}`; })
      .catch((e) => setError(e instanceof Error ? e.message : "Couldn't load your answers"));
  }, [user, jobId]);

  async function copy(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(id);
      setTimeout(() => setCopied((c) => (c === id ? "" : c)), 1500);
    } catch {
      setError("Your browser blocked copying. Select the text and copy it instead");
    }
  }

  const CopyBtn = ({ id, text, label }: { id: string; text: string; label: string }) => (
    <button className="icon-btn" onClick={() => copy(id, text)} aria-label={`Copy ${label}`} title={`Copy ${label}`}>
      {copied === id ? <Check className="icon" style={{ color: "var(--accent)" }} /> : <Copy className="icon" />}
    </button>
  );

  if (!user) return null;
  if (error && !kit) return <main className="answers"><p className="error" role="alert">{error}</p></main>;
  if (!kit) return <main className="answers" aria-busy="true" />;

  return (
    <main className="answers">
      <header className="stack-8">
        <span className="meta ink-3">Answers for</span>
        <h1 className="answers-title">{kit.title}</h1>
        <div className="row" style={{ justifyContent: "space-between" }}>
          <span className="small ink-2">{kit.company}</span>
          <a className="btn btn-sm btn-primary" href={kit.url} target="_blank" rel="noopener noreferrer">
            Open application <ArrowUpRight className="icon" />
          </a>
        </div>
      </header>

      {!kit.saved && (
        <p className="answers-hint small">
          Only your account details so far.{" "}
          <a href="/kit" target="_blank" rel="noopener">Add phone, notice period and pay once</a> and they show up here
          for every job
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}

      <section className="answers-list" aria-label="Your details">
        {kit.fields.map((f) => (
          <div className="answer-row" key={f.key}>
            <div className="stack-4" style={{ minWidth: 0 }}>
              <span className="meta ink-3">{f.label}</span>
              <span className={`small answer-value ${f.key === "phone" ? "num" : ""}`}>{f.value}</span>
            </div>
            <CopyBtn id={f.key} text={f.value} label={f.label.toLowerCase()} />
          </div>
        ))}
      </section>

      <section className="stack-8">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 className="side-title">Cover note</h2>
          <CopyBtn id="note" text={note} label="cover note" />
        </div>
        <textarea className="input textarea" rows={9} value={note} onChange={(e) => setNote(e.target.value)}
          aria-label="Cover note, editable" />
        <p className="meta ink-3">Drafted from this job and your profile. Edit it before you paste it</p>
      </section>

      {kit.answers.length > 0 && (
        <section className="answers-list" aria-label="Your own answers">
          {kit.answers.map((a, i) => (
            <div className="answer-row" key={i}>
              <div className="stack-4" style={{ minWidth: 0 }}>
                <span className="meta ink-3">{a.question}</span>
                <span className="small answer-value">{a.answer}</span>
              </div>
              <CopyBtn id={`a${i}`} text={a.answer} label={`answer to ${a.question}`} />
            </div>
          ))}
        </section>
      )}

      <p className="meta ink-3">Keep this window beside the application form and copy each answer across</p>
    </main>
  );
}
