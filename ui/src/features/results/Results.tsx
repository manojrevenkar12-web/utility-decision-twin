import { useRef, useState } from "react";
import { Empty } from "../../components/State";
import { Tooltip, type Tip } from "../../components/Tooltip";
import type { Results as R } from "../../data/types";
import { color } from "../../theme/tokens";

const ORDER = ["STATUS_QUO", "ANALYTICS", "TWIN", "A1", "A2", "A3", "A4", "A5", "ORACLE"];
const SHORT: Record<string, string> = {
  STATUS_QUO: "Today", ANALYTICS: "Analytics add-on", TWIN: "This platform", A1: "…from raw exports", A2: "…without step tests",
  A3: "…with a greedy plan", A4: "…without smart meters", A5: "…plus pressure localisation", ORACLE: "Oracle (knows every leak)",
};

export function Results({ results }: { results: R }) {
  const splits = (["heldout", "dev"] as const).filter((s) => results[s]);
  const [split, setSplit] = useState<"heldout" | "dev" | undefined>(splits[0]);
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip | null>(null);
  if (!split) return <section className="panel"><Empty>No results yet. Run <code>udt dev</code> to compare the designs.</Empty></section>;
  const rep = results[split]!;
  const max = Math.max(...ORDER.map((d) => rep.designs[d]?.water_ml ?? 0));
  const BAR = 26, GAP = 10, LW = 210, W = 760;
  const rows = ORDER.filter((d) => rep.designs[d]);
  return (
    <section className="panel" aria-labelledby="res-h">
      <header>
        <h2 id="res-h">Water lost over 60 days, {rep.utilities} utilities</h2>
        <div role="tablist" className="seg">
          {splits.map((s) => (
            <button key={s} role="tab" aria-selected={s === split} className={s === split ? "on" : ""} onClick={() => setSplit(s)}>
              {s === "heldout" ? "Held-out (run once)" : "Dev (tuned here)"}
            </button>
          ))}
        </div>
      </header>
      <div ref={box} style={{ position: "relative" }}>
        <svg viewBox={`0 0 ${W} ${rows.length * (BAR + GAP)}`} role="img" aria-label="Water lost per design" style={{ width: "100%", maxWidth: 820, height: "auto", display: "block" }}
          onPointerLeave={() => setTip(null)}>
          {rows.map((d, i) => {
            const x = rep.designs[d];
            const w = ((W - LW - 120) * x.water_ml) / max;
            const y = i * (BAR + GAP);
            const fill = d === "TWIN" ? color.main : d === "ORACLE" ? color.rule : d === "STATUS_QUO" ? color.ink : "#9AA8B0";
            return (
              <g key={d} onPointerMove={(e) => {
                const r = box.current!.getBoundingClientRect();
                setTip({ x: e.clientX - r.left, y: e.clientY - r.top, body: d === "STATUS_QUO" ? <>{x.water_ml.toFixed(1)} ML · leaks run {x.mean_running_days} d</> :
                  <>{x.saving_vs_status_quo_pct.toFixed(1)}% less than today (95% CI {x.saving_ci95[0]}–{x.saving_ci95[1]}%) · wins {x.wins_vs_status_quo}/{rep.utilities}</> });
              }}>
                <rect x={0} y={y} width={W} height={BAR} fill="transparent" />
                <text x={LW - 10} y={y + BAR / 2 + 5} textAnchor="end" fontSize={14} fontWeight={d === "TWIN" ? 700 : 400} fill={color.ink}>{SHORT[d]}</text>
                <rect x={LW} y={y} width={Math.max(w, 2)} height={BAR} rx={4} fill={fill} />
                <text x={LW + w + 8} y={y + BAR / 2 + 5} fontSize={13} fill={color.inkSoft} className="num">
                  {x.water_ml.toFixed(0)} ML{d !== "STATUS_QUO" ? `  (−${x.saving_vs_status_quo_pct.toFixed(0)}%)` : ""}
                </text>
              </g>
            );
          })}
        </svg>
        <Tooltip tip={tip} />
      </div>
      <p className="small soft note">
        Same utilities, same leaks, same sensor noise for every design. Against the analytics add-on:{" "}
        {rep.twin_vs_analytics.ci95[0] <= 0 && rep.twin_vs_analytics.ci95[1] >= 0 ? "no clear difference" : `${rep.twin_vs_analytics.saving_pct}% less water`}{" "}
        (95% CI {rep.twin_vs_analytics.ci95[0]} to {rep.twin_vs_analytics.ci95[1]}% saved, better on {rep.twin_vs_analytics.wins} of {rep.utilities} utilities).
      </p>
    </section>
  );
}
