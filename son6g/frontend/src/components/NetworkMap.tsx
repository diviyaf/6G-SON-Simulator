import { useEffect, useMemo, useRef, useState } from "react";
import type { Cell, Snapshot } from "../api";

const SKY = "#8fd3ff", SIGNAL = "#ff5c8a", DEG = Math.PI / 180;
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Signal, users and cells on one canvas. Users glide between updates. */
export function NetworkMap({ snap, selected, onSelect }: { snap: Snapshot; selected: string | null; onSelect: (id: string) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const last = useRef<{ x: number[]; y: number[] } | null>(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<{ cell: Cell; x: number; y: number } | null>(null);

  const ground = useMemo(() => {
    const n = snap.map.size, c = document.createElement("canvas"); c.width = c.height = n;
    const ctx = c.getContext("2d")!, img = ctx.createImageData(n, n), raw = atob(snap.map.signal);
    for (let i = 0; i < n * n; i++) { const v = raw.charCodeAt(i) / 255; img.data.set([7 + 42 * v, 27 + 88 * v, 48 + 114 * v, 255], i * 4); }
    ctx.putImageData(img, 0, 0); return c;
  }, [snap.map]);

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width)); ro.observe(canvas.current!); return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const el = canvas.current; if (!el || !width) return;
    const dpr = Math.min(2, devicePixelRatio || 1), size = Math.round(width * dpr); if (el.width !== size) el.width = el.height = size;
    const ctx = el.getContext("2d")!, { x: ux, y: uy, served } = snap.users;
    const from = last.current && last.current.x.length === ux.length ? last.current : snap.users;
    const t0 = performance.now(), T = still() ? 0 : 650; let frame = 0;
    const draw = (now: number) => {
      const p = T ? Math.min(1, (now - t0) / T) : 1, px: number[] = [], py: number[] = [];
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.imageSmoothingQuality = "high"; ctx.drawImage(ground, 0, 0, width, width);
      const k = width / (2 * snap.map.half_m), X = (m: number) => (m + snap.map.half_m) * k, Y = (m: number) => width - (m + snap.map.half_m) * k;
      for (let i = 0; i < ux.length; i++) {
        px[i] = from.x[i] + (ux[i] - from.x[i]) * p; py[i] = from.y[i] + (uy[i] - from.y[i]) * p;
        ctx.fillStyle = served[i] ? "rgba(255,255,255,.65)" : SIGNAL; ctx.beginPath(); ctx.arc(X(px[i]), Y(py[i]), served[i] ? 1.7 : 2.9, 0, 7); ctx.fill();
      }
      last.current = { x: px, y: py };
      for (const c of snap.cells) drawCell(ctx, c, X(c.x), Y(c.y), width, c.id === selected);
      if (p < 1) frame = requestAnimationFrame(draw);
    };
    draw(t0); return () => cancelAnimationFrame(frame);
  }, [snap, ground, width, selected]);

  const pick = (e: { clientX: number; clientY: number }, reach: number) => {
    const b = canvas.current!.getBoundingClientRect(), k = (2 * snap.map.half_m) / b.width, x = (e.clientX - b.left) * k - snap.map.half_m, y = snap.map.half_m - (e.clientY - b.top) * k;
    const away = (c: Cell) => { const r = c.layer === "macro" ? 55 : 0; return Math.hypot(c.x + r * Math.cos(c.azimuth * DEG) - x, c.y + r * Math.sin(c.azimuth * DEG) - y); };
    const best = snap.cells.reduce((a, c) => (away(c) < away(a) ? c : a)); return away(best) < reach ? best : null;
  };
  return (
    <div className="relative">
      <canvas ref={canvas} role="img" aria-label={`Map of ${snap.cells.length} cells and ${snap.users.x.length} users. Use the cell list below to open a cell.`}
        className={`block aspect-square w-full rounded-xl bg-sea ${hover ? "cursor-pointer" : ""}`}
        onClick={(e) => { const c = pick(e, 90); if (c) onSelect(c.id); }} onPointerLeave={() => setHover(null)}
        onPointerMove={(e) => { if (e.pointerType === "touch") return; const c = pick(e, 60), b = e.currentTarget.getBoundingClientRect(); setHover(c && { cell: c, x: e.clientX - b.left, y: e.clientY - b.top }); }} />
      {hover && (
        <div className="pointer-events-none absolute z-10 rounded-md bg-white px-2.5 py-1.5 text-sm whitespace-nowrap text-deep shadow-lg" style={{ left: Math.min(hover.x + 14, Math.max(0, width - 210)), top: Math.max(0, hover.y - 46) }}>
          <b>{hover.cell.name}</b> ({hover.cell.id}): {hover.cell.state === "active" ? `${hover.cell.load_pct}% load, ${hover.cell.users} users` : hover.cell.state}
        </div>
      )}
    </div>
  );
}

function drawCell(ctx: CanvasRenderingContext2D, c: Cell, x: number, y: number, width: number, selected: boolean) {
  const macro = c.layer === "macro", R = Math.max(21, width * 0.056), r = macro ? R : R * 0.44, a = -c.azimuth * DEG, load = Math.min(1, c.load_pct / 100), down = c.state === "down";
  const shape = (s: number) => { ctx.beginPath(); if (macro) { ctx.moveTo(x, y); ctx.arc(x, y, s, a - 0.95, a + 0.95); ctx.closePath(); } else ctx.arc(x, y, s, 0, 7); };
  shape(r); ctx.fillStyle = "rgba(7,27,48,.8)"; ctx.fill();
  if (c.state === "active") { shape(r * Math.sqrt(load)); ctx.fillStyle = load > 0.97 ? SIGNAL : SKY; ctx.fill(); }
  shape(r); ctx.setLineDash(c.state === "asleep" ? [3, 3] : []); ctx.lineWidth = selected || down ? 3 : 1.25; ctx.strokeStyle = down ? SIGNAL : "rgba(255,255,255,.85)"; ctx.stroke(); ctx.setLineDash([]);
  if (c.just_changed) { shape(r + 5); ctx.lineWidth = 2; ctx.strokeStyle = SKY; ctx.stroke(); }
  const font = Math.max(11, Math.min(14, width / 48)); ctx.font = `650 ${font}px "Hanken Grotesk Variable", sans-serif`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  const tx = macro ? x + Math.cos(a) * R * 0.66 : x, ty = macro ? y + Math.sin(a) * R * 0.66 : y + r + font * 0.8, text = down ? `${c.id.slice(1)} off` : macro ? c.id.slice(1) : c.name;
  ctx.lineJoin = "round"; ctx.lineWidth = 3.5; ctx.strokeStyle = "rgba(7,27,48,.92)"; ctx.strokeText(text, tx, ty); ctx.fillStyle = "#fff"; ctx.fillText(text, tx, ty);
}
