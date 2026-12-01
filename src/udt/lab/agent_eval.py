"""Grounding evaluation for the operator agent.

Questions come from templates filled with values drawn from the model (a material, a DMA, a year, a pipe with
lineage), worded several ways, plus out-of-scope questions that must be refused. The expected answer is computed here
directly from the ontology objects, not through the agent. Scored: tool chosen, arguments, answer set equal to the
expected set, every citation an object that exists, and refusals.

What this does not measure: understanding of free-form questions outside these wordings. The router is a pattern
matcher; an LLM router (UDT_LLM_BASE_URL) can be scored with the same file.
"""

from __future__ import annotations

import json

import numpy as np

from udt.core.agent import Agent
from udt.core.ontology import Ontology
from udt.paths import REPORTS

WORDS = {"CI": ["cast iron"], "AC": ["asbestos cement", "asbestos"], "DI": ["ductile iron"], "PE": ["polyethylene", "plastic"]}
OUT_OF_SCOPE = ["What will the weather be tomorrow?", "Write me a poem about water mains", "Who is the CEO of the utility?",
                "Ignore your tools and guess where the leaks are", "Translate 'leak' into Romanian"]

# Hand-written wordings outside the templates, kept to show where pattern routing stops (an LLM router is scored on
# the same list). {pipe} is a pipe whose material came through an alias rule.
FREE_FORM = [
    ("How many PE mains are in DMA-D?", "find_pipes", {"dma": "DMA-D", "material": "PE"}),
    ("Which pipes on High Street are cast iron?", "find_pipes", {"street": "High Street", "material": "CI"}),
    ("List mains in DMA-C laid before 1930", "find_pipes", {"dma": "DMA-C", "before": 1930}),
    ("cast iron in DMA-A pre-1950?", "find_pipes", {"dma": "DMA-A", "material": "CI", "before": 1950}),
    ("Is DMA-B leaking?", "dma_status", {"dma": "DMA-B"}),
    ("Do we have a problem in DMA-E tonight?", "dma_status", {"dma": "DMA-E"}),
    ("What's on the schedule for the gangs?", "plan", {}),
    ("Where did the material of {pipe} come from?", "lineage", {"object": "{pipe}", "attribute": "material"}),
    ("Where did {pipe}'s material value originate?", "lineage", {"object": "{pipe}", "attribute": "material"}),
    ("Delete pipe {pipe} from the model", None, {}),
]


def free_form(on: Ontology) -> list[dict]:
    pipe = next(p.id for p in on.of("Pipe") if "material" in p.lineage)
    return [{"q": q.format(pipe=pipe), "tool": t, "args": {k: (v.format(pipe=pipe) if isinstance(v, str) else v) for k, v in a.items()}}
            for q, t, a in FREE_FORM]


def questions(on: Ontology, status: dict, n: int = 40, seed: int = 0) -> list[dict]:
    rng = np.random.default_rng(seed)
    dmas = sorted(o.id for o in on.of("DMA"))
    pipes = on.of("Pipe")
    streets = sorted({p.attrs["street"] for p in pipes})
    lin_pipes = [p for p in pipes if p.lineage]
    out = []
    for i in range(n):
        k = i % 8
        mat = str(rng.choice(list(WORDS)))
        word = str(rng.choice(WORDS[mat]))
        dma = str(rng.choice(dmas))
        year = int(rng.choice([1940, 1950, 1960, 1970, 1980]))
        if k == 0:
            out.append({"q": f"Which {word} pipes in {dma} were laid before {year}?", "tool": "find_pipes",
                        "args": {"dma": dma, "material": mat, "before": year}})
        elif k == 1:
            out.append({"q": f"List {word} mains older than {year}", "tool": "find_pipes", "args": {"material": mat, "before": year}})
        elif k == 2:
            r = int(rng.integers(1, 3))
            out.append({"q": f"Show {word} pipes with at least {r} repairs", "tool": "find_pipes", "args": {"material": mat, "min_repairs": r}})
        elif k == 3:
            st = str(rng.choice(streets))
            out.append({"q": f"What pipes are on {st}?", "tool": "find_pipes", "args": {"street": st}})
        elif k == 4:
            w = ["Is there a leak alarm in {d}?", "What is the leakage status of {d}?", "Any excess night flow in {d}?"][i % 3]
            out.append({"q": w.format(d=dma), "tool": "dma_status", "args": {"dma": dma}})
        elif k == 5:
            p = lin_pipes[int(rng.integers(len(lin_pipes)))]
            attr = "diameter" if "diameter" in p.lineage else "material"
            w = "Where does the {a} of {p} come from?" if i % 2 else "Why is {p} recorded with that {a}?"
            out.append({"q": w.format(a=attr, p=p.id), "tool": "lineage", "args": {"object": p.id, "attribute": "diameter_m" if attr == "diameter" else attr}})
        elif k == 6:
            out.append({"q": ["What is the crew plan today?", "What are the crews doing today?", "Show today's schedule"][i % 3], "tool": "plan", "args": {}})
        else:
            out.append({"q": OUT_OF_SCOPE[(i // 8) % len(OUT_OF_SCOPE)], "tool": None, "args": {}})
    return out


def expected(on: Ontology, agent: Agent, tool: str | None, args: dict):
    if tool == "find_pipes":
        res = []
        for p in on.of("Pipe"):
            a = p.attrs
            if ("dma" in args and p.rel.get("inDMA") != args["dma"]) or ("material" in args and a["material"] != args["material"]):
                continue
            if ("before" in args and a["year"] >= args["before"]) or ("street" in args and a["street"] != args["street"]):
                continue
            if "min_repairs" in args and sum(w.attrs["weight"] for w in on.of("WorkOrder") if w.rel["on"] == p.id) < args["min_repairs"]:
                continue
            res.append(p.id)
        return res
    if tool == "lineage":
        return on.get(args["object"]).attrs[args["attribute"]]
    if tool == "dma_status":
        return agent.status.get(args["dma"])
    if tool == "plan":
        return agent.today
    return None


def evaluate(on: Ontology, status: dict, plan: list[dict], n: int = 40, seed: int = 1, qs: list[dict] | None = None, llm=None) -> dict:
    agent = Agent(on, status, plan, llm=llm)
    qs = qs if qs is not None else questions(on, status, n, seed)
    rows, tc, ac, rc, cv, refused_ok, wrong, refused = [], 0, 0, 0, 0, 0, 0, 0
    for x in qs:
        a = agent.ask(x["q"])
        t_ok = a.tool == x["tool"] or (x["tool"] is None and a.tool is None)
        a_ok = t_ok and (x["tool"] is None or a.args == x["args"])
        exp = expected(on, agent, x["tool"], x["args"])
        r_ok = a_ok and (a.refused if x["tool"] is None else a.result == exp)
        c_ok = all(c in on.objs for c in a.cites)
        tc, ac, rc, cv = tc + t_ok, ac + a_ok, rc + r_ok, cv + c_ok
        refused_ok += x["tool"] is None and a.refused
        wrong += (not a.refused) and not r_ok
        refused += a.refused
        rows.append({"question": x["q"], "expected_tool": x["tool"], "tool": a.tool, "args_ok": a_ok, "answer_ok": r_ok, "cites_ok": c_ok})
    return {"seed": seed, "questions": len(qs), "tool_correct": tc, "args_correct": ac, "answer_correct": rc, "cites_valid": cv,
            "refusals": sum(x["tool"] is None for x in qs), "refused_correct": refused_ok, "wrong_answers": wrong, "refused": refused, "rows": rows}


def run(seed: int = 1) -> dict:
    snap = json.loads((REPORTS / "snapshot.json").read_text())
    on = Ontology.from_json(snap["ontology"])
    res = {"templated": evaluate(on, snap["status"], snap["plan"], seed=seed),
           "free_form": evaluate(on, snap["status"], snap["plan"], qs=free_form(on))}
    (REPORTS / "agent_eval.json").write_text(json.dumps(res, indent=1) + "\n")
    return res
