// Copies the generated reports into public/data. The UI never reads the simulator directly.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const src = new URL("../../reports/", import.meta.url);
const out = new URL("../public/data/", import.meta.url);
mkdirSync(out, { recursive: true });

const snap = JSON.parse(readFileSync(new URL("snapshot.json", src), "utf8"));
const lineage = snap.ontology.objects
  .filter((o) => o.type === "Pipe" && Object.keys(o.lineage).length)
  .slice(0, 400)
  .map((o) => ({ id: o.id, attrs: o.attrs, lineage: o.lineage }));
delete snap.ontology;
snap.lineage_examples = lineage;
writeFileSync(new URL("snapshot.json", out), JSON.stringify(snap));

const results = {};
for (const name of ["dev", "heldout"]) {
  const p = new URL(`${name}.json`, src);
  if (existsSync(p)) results[name] = JSON.parse(readFileSync(p, "utf8"));
}
writeFileSync(new URL("results.json", out), JSON.stringify(results));
console.log(`data: snapshot (${snap.network.pipes.length} pipes), results (${Object.keys(results).join(", ")})`);
