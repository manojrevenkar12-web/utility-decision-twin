import { useMemo, useState } from "react";
import { Failed, Loading } from "./components/State";
import type { Results as ResultsT, Snapshot } from "./data/types";
import { useJson } from "./data/useJson";
import { Assistant } from "./features/assistant/Assistant";
import { IntegrationPanel } from "./features/integration/IntegrationPanel";
import { MapKey, NetworkMap } from "./features/network/NetworkMap";
import { NightFlow } from "./features/nightflow/NightFlow";
import { DmaList } from "./features/plan/DmaList";
import { PlanPanel } from "./features/plan/PlanPanel";
import { Results } from "./features/results/Results";

const HINT = "Run `udt snapshot` and `npm run data` to generate it.";

export function App() {
  const snap = useJson<Snapshot>("./data/snapshot.json");
  const results = useJson<ResultsT>("./data/results.json");
  if (snap.state === "loading") return <main className="page"><Loading what="today's operator view" /></main>;
  if (snap.state === "error") return <main className="page"><Failed message={snap.message} hint={HINT} /></main>;
  return <Day snap={snap.data} results={results.state === "ready" ? results.data : null} resultsError={results.state === "error" ? results.message : null} />;
}

function Day({ snap, results, resultsError }: { snap: Snapshot; results: ResultsT | null; resultsError: string | null }) {
  const [focus, setFocus] = useState<string[]>([]);
  const [showTruth, setShowTruth] = useState(false);
  const planned = useMemo(() => new Set(snap.plan.flatMap((j) => j.pipes)), [snap.plan]);
  const highlight = focus.length ? new Set(focus) : planned;
  const date = new Date(snap.meta.date + "T00:00:00").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const alarms = snap.dmas.filter((d) => d.alarm).length;
  return (
    <main className="page">
      <header className="masthead">
        <div>
          <p className="small soft">DMA operations</p>
          <h1>{date}</h1>
        </div>
        <div className="meta num">
          <span>{snap.dmas.length} DMAs · {alarms} in alarm</span>
          <span>{snap.network.pipes.length} pipes · {snap.network.loggers.length} pressure loggers</span>
          <span className="sim-tag">Simulated utility (dev seed {snap.meta.seed}, day {snap.meta.day})</span>
        </div>
      </header>
      <div className="ops">
        <section className="panel" aria-labelledby="map-h">
          <header>
            <h2 id="map-h">Network</h2>
            <label className="toggle">
              <input type="checkbox" checked={showTruth} onChange={(e) => setShowTruth(e.target.checked)} />
              Show where the leaks really were
            </label>
          </header>
          <NetworkMap snap={snap} highlight={highlight} focused={focus.length > 0} showTruth={showTruth} />
          <MapKey showTruth={showTruth} />
        </section>
        <div className="side">
          <PlanPanel snap={snap} onFocusJob={setFocus} />
          <DmaList dmas={snap.dmas} />
        </div>
      </div>
      <NightFlow dmas={snap.dmas} />
      <div className="two">
        <Assistant examples={snap.agent} />
        <IntegrationPanel snap={snap} />
      </div>
      {results ? <Results results={results} /> : resultsError ? <Failed message={resultsError} /> : <Loading what="results" />}
    </main>
  );
}
