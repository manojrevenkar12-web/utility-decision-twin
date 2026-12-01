import { motion, useReducedMotion } from "framer-motion";
import { useMemo, useRef, useState } from "react";
import { Tooltip, type Tip } from "../../components/Tooltip";
import type { Snapshot } from "../../data/types";
import { color, motion as m, riskRamp } from "../../theme/tokens";

interface Props {
  snap: Snapshot;
  highlight: Set<string>;
  focused: boolean;
  showTruth: boolean;
}

const PAD = 120;

export function NetworkMap({ snap, highlight, focused, showTruth }: Props) {
  const reduce = useReducedMotion();
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip | null>(null);
  const { junctions, pipes, loggers } = snap.network;

  const geo = useMemo(() => {
    const at = new Map(junctions.map((j) => [j.id, j]));
    const xs = junctions.map((j) => j.x);
    const ys = junctions.map((j) => j.y);
    const x0 = Math.min(...xs) - PAD, y0 = Math.min(...ys) - PAD;
    const w = Math.max(...xs) - x0 + PAD, h = Math.max(...ys) - y0 + PAD;
    const sorted = [...pipes].map((p) => p.risk).sort((a, b) => a - b);
    const bin = (r: number) => {
      const q = sorted.findIndex((v) => v >= r) / sorted.length;
      return riskRamp[Math.min(riskRamp.length - 1, Math.floor(q * riskRamp.length))];
    };
    const segs = pipes
      .filter((p) => at.has(p.a) && at.has(p.b))
      .map((p) => {
        const a = at.get(p.a)!, b = at.get(p.b)!;
        return { p, x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: bin(p.risk), delay: ((a.x - x0) / w + (a.y - y0) / h) * 0.35 };
      });
    const labels = snap.dmas.map((d) => {
      const js = junctions.filter((j) => j.dma === d.id);
      return { d, x: js.reduce((s, j) => s + j.x, 0) / js.length, y: js.reduce((s, j) => s + j.y, 0) / js.length };
    });
    return { at, x0, y0, w, h, segs, labels };
  }, [junctions, pipes, snap.dmas]);

  const hasHighlight = focused && highlight.size > 0;
  const truth = new Set(snap.lab_truth.running_leak_pipes);

  const onPipe = (e: React.PointerEvent, p: (typeof pipes)[number]) => {
    const r = box.current!.getBoundingClientRect();
    setTip({
      x: e.clientX - r.left,
      y: e.clientY - r.top,
      body: (
        <>
          <strong>{p.id}</strong> · {p.dma}
          <br />
          {p.material}, {p.year}, {Math.round(p.diameter_m * 1000)} mm · risk {p.risk.toFixed(3)}
        </>
      ),
    });
  };

  return (
    <div ref={box} style={{ position: "relative" }}>
      <svg viewBox={`${geo.x0} ${geo.y0} ${geo.w} ${geo.h}`} role="img" aria-label={`Network map: ${pipes.length} pipes in ${snap.dmas.length} DMAs`}
        style={{ width: "100%", height: "auto", display: "block" }} onPointerLeave={() => setTip(null)}>
        {/* today's plan: yellow underlay, like the hydrant plate a crew looks for */}
        {geo.segs.filter((s) => highlight.has(s.p.id)).map((s) => (
          <line key={`h-${s.p.id}`} x1={s.x1} y1={s.y1} x2={s.x2} y2={s.y2} stroke={color.plate} strokeWidth={34} strokeLinecap="round" />
        ))}
        {geo.segs.map((s, i) => (
          <motion.path key={s.p.id} d={`M${s.x1},${s.y1}L${s.x2},${s.y2}`} stroke={s.stroke}
            strokeWidth={9 + s.p.diameter_m * 70} strokeLinecap="round"
            initial={reduce ? false : ({ pathLength: 0, opacity: 0.2 } as never)}
            animate={{ pathLength: 1, opacity: hasHighlight && !highlight.has(s.p.id) ? 0.35 : 1 } as never}
            transition={{ pathLength: { duration: m.emphasised * 0.55, delay: reduce ? 0 : s.delay + (i % 7) * 0.004, ease: m.easeOut },
                          opacity: { duration: m.quick } }} />
        ))}
        {geo.segs.map((s) => (
          <line key={`hit-${s.p.id}`} x1={s.x1} y1={s.y1} x2={s.x2} y2={s.y2} stroke="transparent" strokeWidth={40}
            onPointerMove={(e) => onPipe(e, s.p)} />
        ))}
        {loggers.map((l) => {
          const j = geo.at.get(l.node);
          return j ? <rect key={l.id} x={j.x - 16} y={j.y - 16} width={32} height={32} fill={color.surface} stroke={color.ink} strokeWidth={6}>
            <title>{`Pressure logger ${l.id} at ${l.node}`}</title></rect> : null;
        })}
        {showTruth && geo.segs.filter((s) => truth.has(s.p.id)).map((s) => (
          <circle key={`t-${s.p.id}`} cx={(s.x1 + s.x2) / 2} cy={(s.y1 + s.y2) / 2} r={70} fill="none" stroke={color.alarm} strokeWidth={12} strokeDasharray="22 14" />
        ))}
        {geo.labels.map(({ d, x, y }) => (
          <motion.g key={d.id} initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: reduce ? 0 : 0.75, duration: m.standard }}>
            <text x={x} y={y} textAnchor="middle" fontSize={118} fontWeight={800} fill={color.surface} stroke={color.surface} strokeWidth={26}
              style={{ fontVariationSettings: '"wdth" 75' }}>{d.id}</text>
            <text x={x} y={y} textAnchor="middle" fontSize={118} fontWeight={800} fill={d.alarm ? color.alarm : color.ink}
              style={{ fontVariationSettings: '"wdth" 75' }}>{d.id}</text>
            <text x={x} y={y + 100} textAnchor="middle" fontSize={78} fill={d.alarm ? color.alarm : color.inkSoft} stroke={color.surface} strokeWidth={18}
              paintOrder="stroke" className="num">{d.alarm ? `alarm · ${d.excess_ls.toFixed(2)} l/s` : d.excess_ls > 0.45 ? `watch · ${d.excess_ls.toFixed(2)} l/s` : `clear · ${d.excess_ls.toFixed(2)} l/s`}</text>
          </motion.g>
        ))}
      </svg>
      <Tooltip tip={tip} />
    </div>
  );
}

export function MapKey({ showTruth }: { showTruth: boolean }) {
  return (
    <div className="map-key small soft">
      <span><i className="ramp" aria-hidden />Pipe risk, low to high (Poisson model on age, material, size, repairs)</span>
      <span><i className="sw plate" aria-hidden />Today's survey</span>
      <span><i className="sw logger" aria-hidden />Pressure logger</span>
      {showTruth && <span><i className="sw truth" aria-hidden />Leak really running (simulation truth, not visible to the platform)</span>}
    </div>
  );
}
