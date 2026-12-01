import { useRef, useState } from "react";
import { Tooltip, type Tip } from "../../components/Tooltip";
import type { Dma } from "../../data/types";
import { color } from "../../theme/tokens";

const THRESHOLD = 0.45;
const W = 300, H = 120, L = 34, R = 8, T = 10, B = 22;

export function NightFlow({ dmas }: { dmas: Dma[] }) {
  return (
    <section className="panel" aria-labelledby="nf-h">
      <header>
        <h2 id="nf-h">Night flow nobody is paying for</h2>
        <span className="small soft">03:00 inflow − metered night use − background, l/s</span>
      </header>
      <div className="multiples">
        {dmas.map((d) => <Small key={d.id} d={d} />)}
      </div>
      <p className="small soft note">
        Each chart has its own scale. The dashed line is the alarm level ({THRESHOLD} l/s on two of the last three complete meter nights, marked red when over). Smart-meter batches arrive late, so
        the last two days have no value yet.
      </p>
    </section>
  );
}

function Small({ d }: { d: Dma }) {
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip | null>(null);
  const pts = d.night_flow.map((p, i) => ({ ...p, i })).filter((p) => p.excess_ls !== null) as { date: string; excess_ls: number; i: number }[];
  const n = d.night_flow.length;
  const top = Math.max(1, Math.ceil(Math.max(...pts.map((p) => p.excess_ls), 0) * 2) / 2);
  const x = (i: number) => L + (i / Math.max(n - 1, 1)) * (W - L - R);
  const y = (v: number) => T + (1 - Math.max(0, Math.min(v, top)) / top) * (H - T - B);
  const path = pts.map((p, k) => `${k ? "L" : "M"}${x(p.i).toFixed(1)},${y(p.excess_ls).toFixed(1)}`).join("");
  const hover = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const near = pts.reduce((a, b) => (Math.abs(x(b.i) - px) < Math.abs(x(a.i) - px) ? b : a), pts[0]);
    if (!near) return;
    const br = box.current!.getBoundingClientRect();
    setTip({ x: (x(near.i) / W) * r.width + (r.left - br.left), y: (y(near.excess_ls) / H) * r.height + (r.top - br.top),
             body: <>{near.date}: <strong>{near.excess_ls.toFixed(2)} l/s</strong></> });
  };
  return (
    <figure className="small-multiple" ref={box}>
      <figcaption>
        <strong style={{ color: d.alarm ? color.alarm : color.ink }}>{d.id}</strong>
        <span className="small soft num">{d.alarm ? "alarm" : d.excess_ls > THRESHOLD ? "watch" : "clear"} · {d.km.toFixed(1)} km · {Math.round(d.metered_share * 100)}% metered</span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${d.id} excess night flow, latest ${d.excess_ls.toFixed(2)} l/s`}
        onPointerMove={hover} onPointerLeave={() => setTip(null)}>
        {[0, top / 2, top].map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke={color.rule} strokeWidth={1} />
            <text x={L - 6} y={y(v) + 4} textAnchor="end" fontSize={10} fill={color.muted} className="num">{v.toFixed(1)}</text>
          </g>
        ))}
        <line x1={L} x2={W - R} y1={y(THRESHOLD)} y2={y(THRESHOLD)} stroke={color.alarm} strokeWidth={1.5} strokeDasharray="4 4" />
        <path d={path} fill="none" stroke={color.main} strokeWidth={2} strokeLinejoin="round" />
        {pts.slice(-3).map((p) => p.excess_ls > THRESHOLD && <circle key={p.date} cx={x(p.i)} cy={y(p.excess_ls)} r={3.5} fill={color.alarm} stroke={color.surface} strokeWidth={1.5} />)}
        <text x={L} y={H - 6} fontSize={10} fill={color.muted}>{d.night_flow[0]?.date.slice(5)}</text>
        <text x={W - R} y={H - 6} fontSize={10} fill={color.muted} textAnchor="end">{d.night_flow[n - 1]?.date.slice(5)}</text>
      </svg>
      <Tooltip tip={tip} />
    </figure>
  );
}
