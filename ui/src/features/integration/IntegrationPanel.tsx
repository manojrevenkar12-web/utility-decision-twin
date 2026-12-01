import type { Snapshot } from "../../data/types";

const ISSUE: Record<string, string> = {
  duplicate_pipe: "Duplicate pipe records under old asset IDs, merged",
  missing_diameter: "Missing diameters, imputed from the same street",
  flow_unit_inferred: "Flow tags exported without a unit, read as m³/h",
  pressure_unit_inferred: "Loggers reporting in bar, converted to metres",
  work_order_unresolved: "Work orders whose text matched no pipe",
};

export function IntegrationPanel({ snap }: { snap: Snapshot }) {
  const q = snap.integration.quality;
  const inches = snap.lineage_examples.find((e) => e.lineage.diameter?.rule.startsWith("inches"));
  const alias = snap.lineage_examples.find((e) => e.lineage.material);
  return (
    <section className="panel" aria-labelledby="int-h">
      <header>
        <h2 id="int-h">What integration fixed</h2>
        <span className="small soft">GIS, SCADA, loggers, work orders → one model</span>
      </header>
      <table className="facts num">
        <tbody>
          {Object.entries(snap.integration.issues).map(([k, v]) => (
            <tr key={k}><td>{ISSUE[k] ?? k}</td><td>{v}</td></tr>
          ))}
          <tr><td>Loggers matched to a junction (raw exports)</td><td>{String(q.loggers_matched)}/{String(q.loggers)} ({String(q.loggers_matched_raw)})</td></tr>
          <tr><td>Work orders attached to a pipe (raw exports)</td><td>{String(q.work_orders_attached)}/{String(q.work_orders)} ({String(q.work_orders_attached_raw)})</td></tr>
          <tr><td>Schema violations after integration</td><td>{snap.integration.validation_errors}</td></tr>
        </tbody>
      </table>
      <h3 className="sub">Every changed value keeps its lineage</h3>
      <ul className="lineage small">
        {inches && <li><strong className="num">{inches.id}</strong> diameter {String(inches.lineage.diameter.original)} → {Number(inches.attrs.diameter_m).toFixed(4)} m: {inches.lineage.diameter.rule} (row {inches.lineage.diameter.row} of {inches.lineage.diameter.source})</li>}
        {alias && <li><strong className="num">{alias.id}</strong> material “{String(alias.lineage.material.original)}” → {String(alias.attrs.material)}: {alias.lineage.material.rule} (row {alias.lineage.material.row} of {alias.lineage.material.source})</li>}
      </ul>
    </section>
  );
}
