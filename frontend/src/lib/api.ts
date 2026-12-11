// Thin client for the Hirescope API. The same endpoints will serve the mobile apps.

export type User = { id: number; name: string; email: string; onboarded: boolean };
export type Profile = {
  target_titles: string[];
  skills: string[];
  years_experience: number;
  locations: string[];
  remote_ok: boolean;
  min_salary_lpa: number | null;
  job_types: string[];
  exclude_companies: string[];
};
export type ResumeSuggestion = {
  target_titles: string[]; skills: string[]; years_experience: number | null; locations: string[];
};
export type Source = { key: string; name: string; kind: "feed" | "link"; description: string; selected: boolean };
export type QuickLink = { source: string; name: string; title: string; url: string };
export type Level = "entry" | "mid" | "senior" | "lead";
export const LEVELS: { key: Level | "unknown"; label: string }[] = [
  { key: "entry", label: "Entry" },
  { key: "mid", label: "Mid" },
  { key: "senior", label: "Senior" },
  { key: "lead", label: "Lead" },
  { key: "unknown", label: "Not stated" },
];
export const PLATFORM_LABEL: Record<string, string> = {
  adzuna: "Adzuna", greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby",
};
export type JobStatus = "saved" | "applied" | "interviewing" | "offer" | "rejected" | "hidden";
export type Job = {
  id: number;
  source: string;
  title: string;
  company: string;
  location: string;
  remote: boolean;
  url: string;
  salary_min: number | null;
  salary_max: number | null;
  currency: string | null;
  posted_at: string | null;
  first_seen_at: string;
  level: Level | null;
  years_min: number | null;
  years_max: number | null;
  score: number;
  matched_skills: string[];
  missing_skills: string[];
  reasons: string[];
  breakdown: { skills: number; title: number; location: number; experience: number };
  status: JobStatus | null;
  referral_asked_at: string | null;   // latest referral ask at this company
  in_india: boolean;
};
export type Feed = { jobs: Job[]; total: number; last_updated: string | null };

export type KitAnswer = { question: string; answer: string };
export type Kit = {
  phone: string;
  current_city: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  notice_period: string;
  current_ctc_lpa: number | null;
  expected_ctc_lpa: number | null;
  work_authorization: string;
  willing_to_relocate: boolean | null;
  intro: string;
  answers: KitAnswer[];
};
export type KitOut = Kit & { saved: boolean; updated_at: string | null };
export type JobKit = {
  job_id: number; title: string; company: string; url: string; saved: boolean;
  fields: { key: string; label: string; value: string }[];
  note: string;
  answers: KitAnswer[];
};

export type Referral = {
  job_id: number; title: string; company: string; url: string;
  message: string;
  connection_note: string;      // fits LinkedIn's 300-character connection note
  people_search_url: string;    // LinkedIn's own people search; the user picks the person
  asked_at: string | null;
  asked_this_job: boolean;
};

const TOKEN_KEY = "hirescope_token";

export const auth = {
  get token(): string | null {
    if (typeof window === "undefined") return null;
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set(token: string) {
    try {
      localStorage.setItem(TOKEN_KEY, token);
    } catch {
      /* storage unavailable */
    }
  },
  clear() {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* storage unavailable */
    }
  },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = auth.token;
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && typeof init.body === "string") headers.set("Content-Type", "application/json");

  const res = await fetch(path, { ...init, headers });
  if (res.status === 401) {
    auth.clear();
    if (typeof window !== "undefined" && !location.pathname.startsWith("/login")) location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : body.detail?.[0]?.msg ?? msg;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const api = {
  register: (name: string, email: string, password: string) =>
    request<{ access_token: string }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    }),
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/api/auth/login", {
      method: "POST",
      body: new URLSearchParams({ username: email, password }),
    }),
  me: () => request<User>("/api/auth/me"),
  getProfile: () => request<Profile>("/api/profile"),
  putProfile: (p: Profile) => request<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(p) }),
  parseResume: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<ResumeSuggestion>("/api/profile/resume", { method: "POST", body });
  },
  sources: () => request<Source[]>("/api/sources"),
  putSources: (keys: string[]) =>
    request<Source[]>("/api/sources", { method: "PUT", body: JSON.stringify({ sources: keys }) }),
  quickLinks: (hours = 168) => request<QuickLink[]>(`/api/quick-links?hours=${hours}`),
  feed: (params: Record<string, string | number | boolean>) =>
    request<Feed>("/api/jobs?" + new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]))),
  setStatus: (id: number, status: JobStatus | null) =>
    request<Job>(`/api/jobs/${id}/status`, { method: "PUT", body: JSON.stringify({ status }) }),
  kit: () => request<KitOut>("/api/kit"),
  putKit: (k: Kit) => request<KitOut>("/api/kit", { method: "PUT", body: JSON.stringify(k) }),
  deleteKit: () => request<void>("/api/kit", { method: "DELETE" }),
  jobKit: (jobId: number) => request<JobKit>(`/api/jobs/${jobId}/kit`),
  referral: (jobId: number) => request<Referral>(`/api/jobs/${jobId}/referral`),
  setReferralAsked: (jobId: number, asked: boolean) =>
    request<Referral>(`/api/jobs/${jobId}/referral`, { method: asked ? "PUT" : "DELETE" }),
  stats: () => request<{ tracker: Record<string, number>; jobs_indexed: number }>("/api/jobs/stats"),
};
