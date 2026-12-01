"""Turn leak hypotheses, reports and known leaks into a day of crew work.

Jobs: repair a located leak, locate a reported one, or survey a chunk of pipes in an alarmed DMA. Each job has hours and
an expected value in cubic metres of water saved. The day's plan is chosen by a mixed-integer programme (HiGHS via
SciPy): maximise value within crew hours, with survey chunks of a DMA taken in rank order. Baselines: first-in
first-out, and greedy by value per hour.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from udt.paths import load


@dataclass
class Job:
    kind: str                  # burst | repair | locate | steptest | survey
    ref: str                   # leak id, contact id or DMA/chunk id
    hours: float
    value_m3: float
    dma: str = ""
    pipes: list[str] = field(default_factory=list)
    order: int = 0             # chunk position within its DMA
    created: int = 0


def crew_hours(crews: int) -> float:
    return crews * load("platform")["crews"]["hours"]


def plan(jobs: list[Job], crews: int, policy: str) -> list[Job]:
    H = crew_hours(crews)
    urgent = [j for j in jobs if j.kind == "burst"]
    rest = [j for j in jobs if j.kind != "burst"]
    used = sum(j.hours for j in urgent)
    budget = max(H - used, 0.0)
    if policy == "fifo":
        chosen, t = [], 0.0
        order = {"locate": 0, "repair": 1, "steptest": 2, "survey": 3}
        for j in sorted(rest, key=lambda j: (order[j.kind], j.created, j.dma, j.order)):
            if t + j.hours <= budget:
                chosen.append(j)
                t += j.hours
        return urgent + chosen
    if policy == "greedy":
        chosen, t, taken = [], 0.0, set()
        for j in sorted(rest, key=lambda j: -j.value_m3 / max(j.hours, 0.1)):
            if j.kind == "survey" and j.order > 0 and (j.dma, j.order - 1) not in taken:
                continue
            if t + j.hours <= budget:
                chosen.append(j)
                t += j.hours
                taken.add((j.dma, j.order))
        return urgent + chosen
    if policy != "milp":
        raise ValueError(policy)
    if not rest:
        return urgent
    n = len(rest)
    c = -np.array([j.value_m3 for j in rest])
    A = [np.array([j.hours for j in rest])]
    lb, ub = [0.0], [budget]
    pos = {(j.dma, j.order): i for i, j in enumerate(rest) if j.kind == "survey"}
    for i, j in enumerate(rest):
        if j.kind == "survey" and j.order > 0 and (j.dma, j.order - 1) in pos:
            row = np.zeros(n)
            row[i], row[pos[(j.dma, j.order - 1)]] = 1, -1       # chunk k only after chunk k-1
            A.append(row)
            lb.append(-np.inf)
            ub.append(0.0)
    res = milp(c, constraints=LinearConstraint(np.array(A), lb, ub), integrality=np.ones(n), bounds=Bounds(0, 1))
    x = np.round(res.x) if res.x is not None else np.zeros(n)
    return urgent + [j for j, v in zip(rest, x, strict=True) if v > 0.5]


def survey_jobs(dma: str, ranked: list[tuple[str, float]], lengths: dict[str, float], flow_ls: float, day: int, skip: set[str]) -> list[Job]:
    """Chunk a DMA's ranked pipes into survey jobs of about chunk_km, valued by the chance of finding the leak in them."""
    c = load("platform")["crews"]
    jobs, cur, km, mass, k = [], [], 0.0, 0.0, 0
    remaining = [(p, w) for p, w in ranked if p not in skip]
    tot = sum(w for _, w in remaining) or 1.0
    for pid, w in remaining:
        cur.append(pid)
        km += lengths[pid] / 1000
        mass += w / tot
        if km >= c["chunk_km"]:
            jobs.append(_survey(dma, cur, km, mass, flow_ls, day, k))
            cur, km, mass, k = [], 0.0, 0.0, k + 1
        if k >= 6:
            break
    if cur and k < 6:
        jobs.append(_survey(dma, cur, km, mass, flow_ls, day, k))
    return jobs


def _survey(dma, pipes, km, mass, flow_ls, day, k) -> Job:
    c = load("platform")["crews"]
    hours = km / c["survey_km_per_h"] + c["travel_h"]
    value = mass * c["find_probability"] * flow_ls / 1000 * 86400 * c["value_horizon_days"]
    return Job("survey", f"{dma}#{k}", hours, value, dma, list(pipes), k, day)
