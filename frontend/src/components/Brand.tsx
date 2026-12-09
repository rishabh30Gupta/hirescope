import Link from "next/link";

/** Flat mark: a ruler with one reading, the same idea as the fit scores. */
export function Wordmark({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="wordmark" aria-label="Hirescope home">
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <rect x="1.75" y="1.75" width="16.5" height="16.5" rx="4.25" stroke="currentColor" strokeWidth="1.5" />
        <path d="M5 13h10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        <path d="M12.5 6v7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
      Hirescope
    </Link>
  );
}

/** The signature: a mono score on a thin 0–100 ruler. */
export function Reading({ score }: { score: number }) {
  const strong = score >= 70;
  return (
    <div className="reading" title={`Fit ${score} out of 100`}>
      <span className={`reading-value mono ${strong ? "strong" : ""}`}>{score}</span>
      <span className={`ruler ${strong ? "strong" : ""}`} aria-hidden="true">
        <i style={{ left: `${Math.max(2, Math.min(98, score))}%` }} />
      </span>
    </div>
  );
}
