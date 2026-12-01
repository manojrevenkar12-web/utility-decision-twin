"""One operator day, frozen: the integrated model, every DMA's night-flow picture, the day's crew plan and the agent's
answers, taken from the TWIN design partway through a dev utility. The engine API, the operator API and the UI all
read this file, so they run without the simulator (and without a network connection).

The hidden truth (which pipes really leak) is kept in a separate `lab_truth` block so the UI can show how close the
plan was; the engine API never serves it.
"""

from __future__ import annotations

import json
from collections import Counter

import numpy as np

from udt.core.agent import Agent
from udt.lab.run import DESIGNS, prepare, run_design
from udt.paths import REPORTS

QUESTIONS = [
    "Which cast iron pipes in DMA-B were laid before 1960?",
    "Show me asbestos cement mains with at least 2 repairs",
    "Is there a leak alarm in DMA-C?",
    "What is the crew plan today?",
    "Where does the diameter of {lineage_pipe} come from?",
    "What will the weather be tomorrow?",
]


class _Stop(Exception):
    pass


def _jsonable(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def build(split: str = "dev", seed: int = 1, day: int = 24) -> dict:
    prep = prepare(split, seed)
    I, on, _ = prep.data["integrated"]
    seen: dict = {}

    def hook(state):
        if state["day"] == day:
            seen.update(state)
            raise _Stop

    try:
        run_design(prep, "TWIN", seed, hook=hook)
    except _Stop:
        pass
    nf, t = seen["nightflow"], seen["truth"]
    dmas = []
    for d in on.of("DMA"):
        dates = sorted(nf.mnf[d.id])
        dmas.append({"id": d.id, "properties": d.attrs["properties"], "metered_share": round(d.attrs["metered_share"], 3),
                     "km": round(sum(p.attrs["length_m"] for p in on.pipes_in(d.id)) / 1000, 2),
                     "night_flow": [{"date": x, "ls": round(nf.mnf[d.id][x], 3), "excess_ls": round(nf.excess[d.id].get(x, float("nan")), 3)
                                     if x in nf.excess[d.id] else None} for x in dates],
                     "alarm": d.id in seen["alarms"], "excess_ls": round(seen["alarms"].get(d.id, 0.0), 3)})
    status = {}
    for x in dmas:
        ex = sorted(nf.excess[x["id"]].items())
        last_date, last = ex[-1] if ex else (seen["date"], 0.0)
        status[x["id"]] = {"date": last_date, "alarm": x["alarm"], "excess_ls": round(x["excess_ls"] if x["alarm"] else last, 3)}
        x["excess_ls"] = status[x["id"]]["excess_ls"]
    plan = [{"kind": j.kind, "ref": j.ref, "hours": round(j.hours, 2), "value_m3": round(j.value_m3, 1), "dma": j.dma, "pipes": list(j.pipes)}
            for j in seen["plan"]]
    for dma in seen["night_tests"]:
        plan.append({"kind": "steptest", "ref": f"ST-{dma}", "hours": 0.0, "value_m3": 0.0, "dma": dma, "pipes": []})
    agent = Agent(on, status, plan)
    lineage_pipe = next((p.id for p in on.of("Pipe") if "diameter" in p.lineage), on.of("Pipe")[0].id)
    qa = []
    for q in QUESTIONS:
        q = q.format(lineage_pipe=lineage_pipe)
        a = agent.ask(q)
        qa.append({"question": q, "tool": a.tool, "args": a.args, "answer": a.text, "cites": a.cites[:12], "refused": a.refused})
    true_pipe = {i: p.id for i, p in enumerate(t.pipes)}
    issues = Counter(i["kind"] for i in I.issues)
    return {
        "meta": {"split": split, "seed": seed, "day": day, "date": seen["date"], "design": DESIGNS["TWIN"]["label"]},
        "network": {
            "junctions": [{"id": j.id, "x": float(I.nodes.set_index("node_id").at[j.id, "x"]), "y": float(I.nodes.set_index("node_id").at[j.id, "y"]),
                           "dma": j.rel["inDMA"]} for j in on.of("Junction")],
            "pipes": [{"id": p.id, "a": p.rel["from"], "b": p.rel["to"], "dma": p.rel.get("inDMA", "TRUNK"), "material": p.attrs["material"],
                       "year": p.attrs["year"], "diameter_m": p.attrs["diameter_m"], "risk": round(p.attrs["risk"], 4)} for p in on.of("Pipe")],
            "loggers": [{"id": lg.id, "node": lg.rel["observes"]} for lg in on.of("Logger")],
        },
        "dmas": dmas,
        "status": status,
        "plan": plan,
        "integration": {"issues": dict(issues), "quality": prep.integration_quality, "validation_errors": len(on.validate())},
        "agent": qa,
        "ontology": on.to_json(),
        "lab_truth": {"running_leak_pipes": sorted({true_pipe[lk.pipe] for lk in seen["running"]}),
                      "located_awaiting_repair": sorted(set(seen["known"].values()))},
    }


def write(split: str = "dev", seed: int = 1, day: int = 24) -> str:
    snap = build(split, seed, day)
    path = REPORTS / "snapshot.json"
    path.write_text(json.dumps(snap, default=_jsonable, separators=(",", ":")))
    return str(path)
