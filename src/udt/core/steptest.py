"""Night step tests planned on the twin.

A crew closes valves at night to shut off the DMA section by section, farthest from the inlet first, each section staying
shut while the next is closed; each step's fall in inlet flow is what that section was taking. Subtract the section's
metered night use and what is left is the leakage in that section.
The twin plans the sections: about equal pipe length each, every remaining part of the DMA still connected to the inlet
while a section is shut, and no remaining customer below the minimum pressure.
"""

from __future__ import annotations

import warnings

import networkx as nx
import numpy as np
from scipy.sparse.linalg import MatrixRankWarning

from udt.core.ontology import Ontology
from udt.core.twin import Twin
from udt.hydraulics import solve

MIN_PRESSURE_M = 15.0


def plan_sections(on: Ontology, twin: Twin, dma: str, k: int = 4) -> list[dict]:
    """-> [{junctions, pipes, closures}] in shut-off order (farthest from the inlet first)."""
    pipes = on.pipes_in(dma)
    g = nx.Graph()
    inlet = None
    for p in on.of("Pipe"):
        if p.rel["from"] == "SOURCE" and on.get(p.rel["to"]).rel["inDMA"] == dma:
            inlet = p.rel["to"]
    for p in pipes:
        g.add_edge(p.rel["from"], p.rel["to"], pid=p.id, length=p.attrs["length_m"])
    if inlet is None or inlet not in g:
        return []
    dist = nx.single_source_dijkstra_path_length(g, inlet, weight="length")
    order = sorted(dist, key=lambda j: -dist[j])
    total = sum(p.attrs["length_m"] for p in pipes)
    sections, assigned = [], set()
    cur, cur_len = [], 0.0
    for j in order:
        if j == inlet:
            continue
        cur.append(j)
        cur_len += sum(d["length"] for _, _, d in g.edges(j, data=True)) / 2
        if cur_len >= total / k and len(sections) < k - 1:
            sections.append(cur)
            cur, cur_len = [], 0.0
    sections.append(cur)
    out = []
    for sec in sections:
        s = set(sec) - assigned
        shut = assigned | s
        rest = set(g.nodes) - shut
        if not s or inlet not in rest or not nx.is_connected(g.subgraph(rest)):
            continue
        closures = [d["pid"] for a, b, d in g.edges(shut, data=True) if (a in shut) != (b in shut)]
        inner = [d["pid"] for a, b, d in g.edges(s, data=True) if a in s or b in s]
        if not _feasible(twin, closures, rest, dma):
            continue
        assigned = shut
        out.append({"junctions": sorted(s), "pipes": sorted(set(inner)), "closures": closures})
    return out


def _feasible(twin: Twin, closures: list[str], rest: set[str], dma: str) -> bool:
    net = twin.network()
    ids = [p.id for p in twin.pipes]
    r = net.r.copy()
    for pid in closures:
        r[ids.index(pid)] *= 1e9                 # a closed valve
    net.r = r
    dem = np.zeros(len(twin.junctions))
    sel = np.array([j in rest for j in twin.junctions]) & (twin.dma == dma)
    dem[sel] = twin.props[sel] * 350 / 1000 / 86400 * 0.4
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", MatrixRankWarning)    # shut-off isolates part of the grid: no solution, so infeasible
        sol = solve(net, dem)
    return bool(sol.converged and np.all(sol.pressure[sel] >= MIN_PRESSURE_M))


def infer(sections: list[dict], drops_ls: list[float], expected_ls: list[float], sigma_ls: float = 0.15) -> list[float]:
    """Share of the leakage in each section, from measured drops minus expected (metered) use."""
    ex = np.maximum(np.array(drops_ls) - np.array(expected_ls), 0.0)
    w = ex + sigma_ls * 0.1
    w = np.where(ex > 2 * sigma_ls, w, w * 0.15)
    return (w / w.sum()).tolist() if w.sum() > 0 else [1 / len(sections)] * len(sections)
