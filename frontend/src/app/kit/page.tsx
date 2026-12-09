"use client";

import { ArrowLeft, Plus, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Wordmark } from "@/components/Brand";
import { api, type Kit, type KitAnswer } from "@/lib/api";
import { useUser } from "@/lib/useUser";

const EMPTY: Kit = {
  phone: "", current_city: "", linkedin_url: "", github_url: "", portfolio_url: "", notice_period: "",
  current_ctc_lpa: null, expected_ctc_lpa: null, work_authorization: "", willing_to_relocate: null, intro: "",
  answers: [],
};
const NOTICE = ["Immediate", "15 days", "30 days", "60 days", "90 days"];
const INTRO_MAX = 1200;

export default function KitPage() {
  const user = useUser({ requireOnboarded: true });
  const [kit, setKit] = useState<Kit>(EMPTY);
  const [saved, setSaved] = useState(false);
  const [state, setState] = useState<{ busy: boolean; note: string; error: string }>({ busy: false, note: "", error: "" });

  useEffect(() => {
    if (!user) return;
    api.kit().then(({ saved: s, updated_at: _u, ...k }) => { setKit(k); setSaved(s); });
  }, [user]);

  const set = <K extends keyof Kit>(key: K, value: Kit[K]) => setKit((k) => ({ ...k, [key]: value }));
  const setAnswer = (i: number, patch: Partial<KitAnswer>) =>
    set("answers", kit.answers.map((a, j) => (j === i ? { ...a, ...patch } : a)));
  const num = (v: string) => (v === "" ? null : Number(v));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setState({ busy: true, note: "", error: "" });
    try {
      const answers = kit.answers.filter((a) => a.question.trim());
      const { saved: s, updated_at: _u, ...k } = await api.putKit({ ...kit, answers });
      setKit(k);
      setSaved(s);
      setState({ busy: false, note: "Saved", error: "" });
    } catch (err) {
      setState({ busy: false, note: "", error: err instanceof Error ? err.message : "Couldn't save" });
    }
  }

  async function remove() {
    if (!confirm("Delete your saved answers? This can't be undone")) return;
    await api.deleteKit();
    setKit(EMPTY);
    setSaved(false);
    setState({ busy: false, note: "Deleted", error: "" });
  }

  if (!user) return null;

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Wordmark href="/dashboard" />
          <span className="spacer" />
          <Link href="/dashboard" className="btn btn-ghost btn-sm"><ArrowLeft className="icon" />Back to jobs</Link>
        </div>
      </header>

      <main className="onb">
        <form className="stack-24" onSubmit={save}>
          <div className="onb-head">
            <h1 className="page-title">Application kit</h1>
            <p className="ink-2">
              The answers job forms keep asking for. Fill them in once, then copy them into any application from the
              Answers button on a job. Your name, email, experience and skills come from your account and profile
            </p>
            <p className="small ink-3">Stored encrypted. Only you can see them, and you can delete them at any time</p>
          </div>

          <section className="panel">
            <h2 className="panel-title">Contact</h2>
            <div className="grid-2">
              <label className="field">Phone
                <input className="input num" type="tel" value={kit.phone} onChange={(e) => set("phone", e.target.value)}
                  placeholder="+91 90000 00000" maxLength={20} />
              </label>
              <label className="field">Current city
                <input className="input" value={kit.current_city} onChange={(e) => set("current_city", e.target.value)}
                  placeholder="Bengaluru" maxLength={80} />
              </label>
            </div>
            <label className="field">LinkedIn
              <input className="input" value={kit.linkedin_url} onChange={(e) => set("linkedin_url", e.target.value)}
                placeholder="linkedin.com/in/your-name" maxLength={300} />
            </label>
            <div className="grid-2">
              <label className="field"><span>GitHub <span className="field-hint">optional</span></span>
                <input className="input" value={kit.github_url} onChange={(e) => set("github_url", e.target.value)}
                  placeholder="github.com/your-name" maxLength={300} />
              </label>
              <label className="field"><span>Portfolio or website <span className="field-hint">optional</span></span>
                <input className="input" value={kit.portfolio_url} onChange={(e) => set("portfolio_url", e.target.value)}
                  placeholder="your-site.dev" maxLength={300} />
              </label>
            </div>
          </section>

          <section className="panel">
            <h2 className="panel-title">Notice and pay</h2>
            <div className="grid-2">
              <label className="field">Notice period
                <input className="input" list="notice-options" value={kit.notice_period}
                  onChange={(e) => set("notice_period", e.target.value)} placeholder="30 days" maxLength={40} />
                <datalist id="notice-options">{NOTICE.map((n) => <option key={n} value={n} />)}</datalist>
              </label>
              <label className="field">Willing to relocate
                <select className="input" value={kit.willing_to_relocate == null ? "" : String(kit.willing_to_relocate)}
                  onChange={(e) => set("willing_to_relocate", e.target.value === "" ? null : e.target.value === "true")}>
                  <option value="">Not set</option>
                  <option value="true">Yes</option>
                  <option value="false">No</option>
                </select>
              </label>
              <label className="field"><span>Current CTC <span className="field-hint">LPA</span></span>
                <input className="input num" type="number" min={0} max={500} step={0.1} value={kit.current_ctc_lpa ?? ""}
                  onChange={(e) => set("current_ctc_lpa", num(e.target.value))} />
              </label>
              <label className="field"><span>Expected CTC <span className="field-hint">LPA</span></span>
                <input className="input num" type="number" min={0} max={500} step={0.1} value={kit.expected_ctc_lpa ?? ""}
                  onChange={(e) => set("expected_ctc_lpa", num(e.target.value))} />
              </label>
            </div>
            <label className="field"><span>Work authorization <span className="field-hint">optional</span></span>
              <input className="input" value={kit.work_authorization} onChange={(e) => set("work_authorization", e.target.value)}
                placeholder="Indian citizen, no sponsorship needed" maxLength={120} />
            </label>
          </section>

          <section className="panel">
            <h2 className="panel-title">About you</h2>
            <label className="field">
              <span className="row" style={{ justifyContent: "space-between" }}>
                Short intro <span className="field-hint mono">{kit.intro.length}/{INTRO_MAX}</span>
              </span>
              <textarea className="input textarea" rows={4} maxLength={INTRO_MAX} value={kit.intro}
                onChange={(e) => set("intro", e.target.value)}
                placeholder="Two or three sentences on what you work on. It's added to the cover note drafted for each job" />
            </label>
          </section>

          <section className="panel">
            <div className="stack-4">
              <h2 className="panel-title">Your own answers</h2>
              <p className="small ink-3">Questions you keep seeing, like &quot;Why do you want to join us?&quot;</p>
            </div>
            {kit.answers.map((a, i) => (
              <div className="kit-answer" key={i}>
                <div className="row">
                  <input className="input" value={a.question} onChange={(e) => setAnswer(i, { question: e.target.value })}
                    placeholder="Question" maxLength={200} aria-label={`Question ${i + 1}`} />
                  <button type="button" className="icon-btn" aria-label={`Remove question ${i + 1}`} title="Remove"
                    onClick={() => set("answers", kit.answers.filter((_, j) => j !== i))}>
                    <X className="icon" />
                  </button>
                </div>
                <textarea className="input textarea" rows={3} value={a.answer} maxLength={2000}
                  onChange={(e) => setAnswer(i, { answer: e.target.value })} placeholder="Your answer"
                  aria-label={`Answer ${i + 1}`} />
              </div>
            ))}
            {kit.answers.length < 20 && (
              <button type="button" className="btn btn-sm" style={{ justifySelf: "start" }}
                onClick={() => set("answers", [...kit.answers, { question: "", answer: "" }])}>
                <Plus className="icon" />Add a question
              </button>
            )}
          </section>

          <div className="onb-foot">
            {saved && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={remove}>
                <Trash2 className="icon" />Delete my answers
              </button>
            )}
            <span className="spacer" />
            {state.error && <p className="error" role="alert">{state.error}</p>}
            {state.note && <p className="small ink-3" role="status">{state.note}</p>}
            <button className="btn btn-primary btn-lg" disabled={state.busy}>{state.busy ? "Saving" : "Save answers"}</button>
          </div>
        </form>
      </main>
    </>
  );
}
