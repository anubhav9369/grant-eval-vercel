// Hand-rolled SVG charts — the original used Plotly (6 charts); the same
// data is rendered here with plain SVG so the frontend bundle stays tiny
// (no plotly.js). Colours mirror the originals where they had meaning
// (gauge steps 0–50 lightgray, 50–90 gray, 90–100 red, threshold at 95).
import React from "react";

const PALETTE = ["#0d7a6d", "#4285f4", "#f9a825", "#a50e0e", "#7b1fa2", "#5d4037"];

export function BarChart({
  data,
  height = 300,
  yLabel,
}: {
  data: { label: string; value: number }[];
  height?: number;
  yLabel?: string;
}) {
  const width = 640;
  const padL = 48;
  const padB = 90;
  const padT = 16;
  const max = Math.max(1, ...data.map((d) => d.value));
  const plotH = height - padT - padB;
  const plotW = width - padL - 16;
  const bw = Math.min(64, (plotW / Math.max(1, data.length)) * 0.6);
  const gap = plotW / Math.max(1, data.length);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img">
      {yLabel && (
        <text x={10} y={14} fontSize="11" fill="#4b5e5a">{yLabel}</text>
      )}
      {[0, 0.25, 0.5, 0.75, 1].map((f) => {
        const y = padT + plotH * (1 - f);
        return (
          <g key={f}>
            <line x1={padL} y1={y} x2={width - 16} y2={y} stroke="#e5e5e5" />
            <text x={padL - 6} y={y + 4} fontSize="11" textAnchor="end" fill="#4b5e5a">
              {(max * f).toFixed(0)}
            </text>
          </g>
        );
      })}
      {data.map((d, i) => {
        const h = (d.value / max) * plotH;
        const x = padL + i * gap + (gap - bw) / 2;
        const y = padT + plotH - h;
        return (
          <g key={d.label}>
            <rect x={x} y={y} width={bw} height={h} fill={PALETTE[i % PALETTE.length]} rx={2} />
            <text x={x + bw / 2} y={y - 5} fontSize="11" textAnchor="middle" fill="#1c2b28">
              {d.value.toFixed(1)}
            </text>
            <text
              x={x + bw / 2} y={height - padB + 14} fontSize="11" textAnchor="middle" fill="#1c2b28"
              transform={`rotate(-35 ${x + bw / 2} ${height - padB + 14})`}
            >
              {d.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function GaugeChart({ value }: { value: number }) {
  // Semicircle gauge, 0–100. Steps: 0–50 lightgray, 50–90 gray, 90–100 red.
  const width = 320;
  const height = 190;
  const cx = width / 2;
  const cy = 165;
  const r = 130;
  const angle = (v: number) => Math.PI - (Math.min(100, Math.max(0, v)) / 100) * Math.PI;
  const pt = (v: number, rad: number) => ({
    x: cx + rad * Math.cos(angle(v)),
    y: cy - rad * Math.sin(angle(v)),
  });
  const arc = (from: number, to: number, rad: number) => {
    const a = pt(from, rad);
    const b = pt(to, rad);
    return `M ${a.x} ${a.y} A ${rad} ${rad} 0 0 1 ${b.x} ${b.y}`;
  };
  const needle = pt(value, r - 18);
  const thresh = pt(95, r + 6);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img">
      <path d={arc(0, 50, r)} stroke="#d3d3d3" strokeWidth={22} fill="none" />
      <path d={arc(50, 90, r)} stroke="#808080" strokeWidth={22} fill="none" />
      <path d={arc(90, 100, r)} stroke="#d32f2f" strokeWidth={22} fill="none" />
      <line x1={cx} y1={cy} x2={needle.x} y2={needle.y} stroke="#1c2b28" strokeWidth={3} />
      <circle cx={cx} cy={cy} r={6} fill="#1c2b28" />
      <line
        x1={thresh.x} y1={thresh.y}
        x2={pt(95, r - 16).x} y2={pt(95, r - 16).y}
        stroke="#d32f2f" strokeWidth={4}
      />
      <text x={cx} y={cy - 34} fontSize="26" fontWeight={700} textAnchor="middle" fill="#1c2b28">
        {value.toFixed(1)}%
      </text>
      <text x={cx} y={height - 4} fontSize="12" textAnchor="middle" fill="#4b5e5a">
        Budget Utilization % (red line = 95% threshold)
      </text>
    </svg>
  );
}

export function LineChart({
  data,
  height = 260,
}: {
  data: { x: string; y: number }[];
  height?: number;
}) {
  const width = 640;
  const padL = 44;
  const padB = 36;
  const padT = 16;
  const plotH = height - padT - padB;
  const plotW = width - padL - 16;
  if (data.length === 0) return <p className="muted">No data yet.</p>;
  const xs = data.map((_, i) => padL + (i / Math.max(1, data.length - 1)) * plotW);
  const ys = data.map((d) => padT + plotH * (1 - d.y / 100));
  const points = xs.map((x, i) => `${x},${ys[i]}`).join(" ");
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img">
      {[0, 25, 50, 75, 100].map((v) => {
        const y = padT + plotH * (1 - v / 100);
        return (
          <g key={v}>
            <line x1={padL} y1={y} x2={width - 16} y2={y} stroke="#e5e5e5" />
            <text x={padL - 6} y={y + 4} fontSize="11" textAnchor="end" fill="#4b5e5a">{v}</text>
          </g>
        );
      })}
      <polyline points={points} fill="none" stroke="#0d7a6d" strokeWidth={3} />
      {xs.map((x, i) => (
        <g key={i}>
          <circle cx={x} cy={ys[i]} r={4} fill="#0d7a6d" />
          <text x={x} y={height - 8} fontSize="10" textAnchor="middle" fill="#4b5e5a">
            {data[i].x.slice(0, 10)}
          </text>
        </g>
      ))}
    </svg>
  );
}

export function GroupedBarChart({
  data,
  height = 300,
}: {
  data: { label: string; allocated: number; used: number }[];
  height?: number;
}) {
  const width = 640;
  const padL = 56;
  const padB = 40;
  const padT = 16;
  const max = Math.max(1, ...data.flatMap((d) => [d.allocated, d.used]));
  const plotH = height - padT - padB;
  const plotW = width - padL - 16;
  const gap = plotW / Math.max(1, data.length);
  const bw = Math.min(40, gap * 0.3);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img">
      {[0, 0.25, 0.5, 0.75, 1].map((f) => {
        const y = padT + plotH * (1 - f);
        return (
          <g key={f}>
            <line x1={padL} y1={y} x2={width - 16} y2={y} stroke="#e5e5e5" />
            <text x={padL - 6} y={y + 4} fontSize="11" textAnchor="end" fill="#4b5e5a">
              {(max * f).toFixed(0)}
            </text>
          </g>
        );
      })}
      {data.map((d, i) => {
        const x0 = padL + i * gap + gap / 2;
        const ha = (d.allocated / max) * plotH;
        const hu = (d.used / max) * plotH;
        return (
          <g key={d.label}>
            <rect x={x0 - bw - 2} y={padT + plotH - ha} width={bw} height={ha} fill="#0d7a6d" />
            <rect x={x0 + 2} y={padT + plotH - hu} width={bw} height={hu} fill="#f9a825" />
            <text x={x0} y={height - padB + 16} fontSize="11" textAnchor="middle" fill="#1c2b28">
              {d.label}
            </text>
          </g>
        );
      })}
      <g fontSize="12" fill="#1c2b28">
        <rect x={padL} y={4} width={12} height={12} fill="#0d7a6d" />
        <text x={padL + 16} y={14}>Allocated</text>
        <rect x={padL + 90} y={4} width={12} height={12} fill="#f9a825" />
        <text x={padL + 106} y={14}>Used</text>
      </g>
    </svg>
  );
}

export function PieChart({
  data,
  height = 300,
}: {
  data: { label: string; value: number }[];
  height?: number;
}) {
  const size = height;
  const cx = size / 2;
  const cy = size / 2;
  const r = size / 2 - 24;
  const total = data.reduce((s, d) => s + d.value, 0) || 1;
  let acc = 0;
  const slices = data.map((d, i) => {
    const start = (acc / total) * 2 * Math.PI;
    acc += d.value;
    const end = (acc / total) * 2 * Math.PI;
    const large = end - start > Math.PI ? 1 : 0;
    const x1 = cx + r * Math.cos(start - Math.PI / 2);
    const y1 = cy + r * Math.sin(start - Math.PI / 2);
    const x2 = cx + r * Math.cos(end - Math.PI / 2);
    const y2 = cy + r * Math.sin(end - Math.PI / 2);
    const mid = (start + end) / 2;
    const lx = cx + (r * 0.65) * Math.cos(mid - Math.PI / 2);
    const ly = cy + (r * 0.65) * Math.sin(mid - Math.PI / 2);
    return { d, i, path: `M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} Z`, lx, ly };
  });
  return (
    <div>
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} role="img" style={{ display: "block", margin: "0 auto" }}>
        {slices.map((s) => (
          <g key={s.d.label}>
            <path d={s.path} fill={PALETTE[s.i % PALETTE.length]} stroke="#fff" strokeWidth={1} />
            <text x={s.lx} y={s.ly} fontSize="13" fontWeight={700} textAnchor="middle" fill="#fff">
              {s.d.value}
            </text>
          </g>
        ))}
      </svg>
      <div style={{ textAlign: "center", marginTop: 8 }}>
        {data.map((d, i) => (
          <span key={d.label} style={{ marginRight: 16, fontSize: "0.9rem" }}>
            <span style={{ display: "inline-block", width: 12, height: 12, background: PALETTE[i % PALETTE.length], marginRight: 4 }} />
            {d.label} ({d.value})
          </span>
        ))}
      </div>
    </div>
  );
}
