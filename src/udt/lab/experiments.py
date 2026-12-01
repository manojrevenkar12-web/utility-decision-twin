"""Every design on every utility of a split, in parallel over utilities."""

from __future__ import annotations

import multiprocessing as mp

from udt.lab.run import DESIGNS, prepare, run_design
from udt.paths import load


def _one(args) -> dict:
    split, seed = args
    prep = prepare(split, seed)
    runs = []
    for d in DESIGNS:
        m = run_design(prep, d, seed)
        m["seed"] = seed
        runs.append(m)
    return {"seed": seed, "runs": runs, "integration": prep.integration_quality, "network": _network_facts(prep)}


def _network_facts(prep) -> dict:
    t = prep.truth
    return {"junctions": t.n, "pipes": len(t.pipes), "km": round(sum(p.length for p in t.pipes) / 1000, 1), "dmas": int(t.dma.max()) + 1,
            "loggers": len(t.loggers), "crews": t.crews, "properties": int(t.properties.sum())}


def run_split(split: str, procs: int = 2, log=print) -> dict:
    seeds = load("world")["splits"][split]["seeds"]
    with mp.get_context("fork").Pool(procs) as pool:
        out = []
        for r in pool.imap(_one, [(split, s) for s in seeds]):
            log(f"[{split}] utility {r['seed']} done")
            out.append(r)
    return {"split": split, "seeds": seeds, "utilities": out}
