"use client";
import { useMemo, useRef, useState } from "react";

export type Pt = { t: number; v: number | null };

// One series, one y-axis, time on x. Hover shows a crosshair + tooltip on the nearest point.
export default function LineChart({ data, color, unit, label, fmtTime }: {
  data: Pt[]; color: string; unit: string; label: string; fmtTime: (t: number) => string;
}) {
  const W = 640, H = 220, L = 44, R = 12, T = 12, B = 28;
  const ref = useRef<SVGSVGElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const pts = data.filter((d) => d.v !== null) as { t: number; v: number }[];
  const geo = useMemo(() => {
    if (!pts.length) return null;
    const t0 = pts[0].t, t1 = pts[pts.length - 1].t === t0 ? t0 + 3600e3 : pts[pts.length - 1].t;
    const vmax = Math.max(...pts.map((p) => p.v));
    const step = niceStep(vmax || 1);
    const ymax = Math.ceil((vmax || 1) / step) * step;
    const x = (t: number) => L + ((t - t0) / (t1 - t0)) * (W - L - R);
    const y = (v: number) => T + (1 - v / ymax) * (H - T - B);
    const ticks = [];
    for (let v = 0; v <= ymax + 1e-9; v += step) ticks.push(v);
    return { x, y, ticks, t0, t1 };
  }, [pts]);
  if (!geo) return null;
  const path = pts.map((p, i) => `${i ? "L" : "M"}${geo.x(p.t).toFixed(1)},${geo.y(p.v).toFixed(1)}`).join("");
  const onMove = (e: React.MouseEvent) => {
    const r = ref.current!.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    let best = 0;
    pts.forEach((p, i) => { if (Math.abs(geo.x(p.t) - px) < Math.abs(geo.x(pts[best].t) - px)) best = i; });
    setHover(best);
  };
  const h = hover !== null ? pts[hover] : null;
  return (
    <div className="relative">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={label}
        onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {geo.ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={geo.y(v)} y2={geo.y(v)} stroke="#e2e8f0" strokeWidth={1} />
            <text x={L - 6} y={geo.y(v) + 4} textAnchor="end" fontSize={11} fill="#64748b">{v}</text>
          </g>
        ))}
        <text x={L} y={H - 8} fontSize={11} fill="#64748b">{fmtTime(geo.t0)}</text>
        <text x={W - R} y={H - 8} fontSize={11} fill="#64748b" textAnchor="end">{fmtTime(geo.t1)}</text>
        <path d={path} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {pts.length <= 60 && pts.map((p) => (
          <circle key={p.t} cx={geo.x(p.t)} cy={geo.y(p.v)} r={4} fill={color} stroke="#fff" strokeWidth={2} />
        ))}
        {h && (
          <g pointerEvents="none">
            <line x1={geo.x(h.t)} x2={geo.x(h.t)} y1={T} y2={H - B} stroke="#94a3b8" strokeDasharray="3 3" />
            <circle cx={geo.x(h.t)} cy={geo.y(h.v)} r={5} fill={color} stroke="#fff" strokeWidth={2} />
          </g>
        )}
      </svg>
      {h && (
        <div className="pointer-events-none absolute top-0 rounded border border-slate-200 bg-white px-2 py-1 text-xs shadow"
          style={{ left: `${Math.min(80, (geo.x(h.t) / W) * 100)}%` }}>
          <div className="text-slate-500">{fmtTime(h.t)}</div>
          <div className="font-semibold text-slate-900">{h.v} {unit}</div>
        </div>
      )}
    </div>
  );
}

function niceStep(max: number): number {
  const raw = max / 4;
  const p = Math.pow(10, Math.floor(Math.log10(raw)));
  const n = raw / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
}
