"use client";

import { useEffect, useRef } from "react";

// Looping picture for the sign-in side: postings drift down as graphite dots, a thin ruler sifts them,
// and only the few that fit (teal) carry on below it. Canvas only, no libraries. Under
// prefers-reduced-motion it draws one still frame.

const INK = "23, 23, 23";
const TEAL = "15, 118, 110";
const FIT_SHARE = 0.12;
const RULER_AT = 0.58;

type Dot = { x: number; y: number; r: number; v: number; sway: number; phase: number; fit: boolean };

function spawn(w: number, h: number, anywhere: boolean): Dot {
  const fit = Math.random() < FIT_SHARE;
  return {
    x: Math.random() * w,
    y: anywhere ? Math.random() * h : -8 - Math.random() * h * 0.3,
    r: fit ? 2.6 + Math.random() * 1.2 : 1.2 + Math.random() * 1.4,
    v: 18 + Math.random() * 26,
    sway: 4 + Math.random() * 10,
    phase: Math.random() * Math.PI * 2,
    fit,
  };
}

export function Sift() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const mono = getComputedStyle(document.documentElement).getPropertyValue("--font-geist-mono").trim() || "monospace";
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let w = 0, h = 0, dots: Dot[] = [], frame = 0, last = performance.now(), t = 0;

    const size = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.round(Math.min(160, (w * h) / 4200));
      dots = Array.from({ length: count }, () => spawn(w, h, true));
    };

    const draw = () => {
      ctx.clearRect(0, 0, w, h);
      const line = h * RULER_AT;

      // The ruler: a hairline with ticks every 10 of 100, like the score ruler on each card.
      ctx.fillStyle = `rgba(${INK}, 0.18)`;
      ctx.fillRect(w * 0.12, line, w * 0.76, 1);
      for (let i = 0; i <= 10; i++) {
        const tx = w * 0.12 + (w * 0.76 * i) / 10;
        const tall = i % 5 === 0 ? 7 : 4;
        ctx.fillRect(Math.round(tx), line - tall, 1, tall);
      }
      ctx.font = `11px ${mono}, ui-monospace, monospace`;
      ctx.fillStyle = `rgba(${INK}, 0.45)`;
      ctx.textAlign = "center";
      ctx.fillText("0", w * 0.12, line + 18);
      ctx.fillText("100", w * 0.88, line + 18);

      for (const d of dots) {
        const x = d.x + Math.sin(t * 0.6 + d.phase) * d.sway;
        let alpha: number;
        if (d.fit) {
          alpha = d.y < line ? 0.55 : 0.9;
          if (d.y > line) {
            // A soft ring once a fit has passed the ruler.
            ctx.beginPath();
            ctx.arc(x, d.y, d.r + 4, 0, Math.PI * 2);
            ctx.fillStyle = `rgba(${TEAL}, 0.08)`;
            ctx.fill();
          }
        } else {
          // Graphite dots fade out as they reach the ruler.
          const left = (line - d.y) / (h * 0.18);
          alpha = 0.36 * Math.max(0, Math.min(1, left));
        }
        if (alpha <= 0) continue;
        ctx.beginPath();
        ctx.arc(x, d.y, d.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${d.fit ? TEAL : INK}, ${alpha})`;
        ctx.fill();
      }
    };

    const step = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      t += dt;
      const line = h * RULER_AT;
      for (let i = 0; i < dots.length; i++) {
        const d = dots[i];
        d.y += d.v * dt;
        const gone = d.fit ? d.y > h + 8 : d.y > line + 2;
        if (gone) dots[i] = spawn(w, h, false);
      }
      draw();
      frame = requestAnimationFrame(step);
    };

    size();
    if (still) {
      draw();
    } else {
      frame = requestAnimationFrame(step);
    }

    const ro = new ResizeObserver(() => {
      size();
      if (still) draw();
    });
    ro.observe(canvas);
    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
    };
  }, []);

  return <canvas ref={ref} className="sift" aria-hidden="true" />;
}
