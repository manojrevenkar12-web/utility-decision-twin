"""A simulated water utility: its true network, its leaks, and what its systems export.

`Utility` holds the truth (pipes as they are, every leak with its start, size, surfacing and burst). A design never sees
it: it sees the exports (`world.exports`) and the daily feeds (`Utility.feeds`), and acts through crews (`Field`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from udt.hydraulics import Network, hw_resistance, solve
from udt.paths import load

STREETS = ["Mill", "Church", "Station", "High", "Park", "Victoria", "King", "Queen", "Bridge", "Water", "Mount", "Grove", "Albert", "Elm",
           "Oak", "Cedar", "Chapel", "Market", "North", "South", "West", "East", "Manor", "Orchard", "Meadow", "River", "Forge", "Abbey"]
HOURS = (3, 13)   # representative night and day hours the hydraulics is solved at


@dataclass
class Pipe:
    id: str
    a: int                       # junction index; -1 for the source
    b: int
    length: float
    diameter: float
    material: str
    year: int
    c: float
    dma: int                     # -1 for trunk mains
    street: str


@dataclass
class Leak:
    id: str
    pipe: int
    node: int
    start: float
    k: float                     # emitter coefficient, m3/s per sqrt(m)
    surface: float               # day it becomes visible (inf if never)
    burst: float                 # day it bursts (inf if never)
    burst_k: float
    preexisting: bool = False


@dataclass
class Truth:
    n: int
    xy: np.ndarray
    elevation: np.ndarray
    dma: np.ndarray
    properties: np.ndarray
    metered: np.ndarray
    pipes: list[Pipe]
    inlet_pipe: dict[int, int]   # dma -> pipe index of its inlet meter
    loggers: list[int]           # junction index per pressure logger
    logger_fault: dict[int, str]
    legacy_dmas: set[int]
    m3h_dmas: set[int]
    bar_loggers: set[int]
    leaks: list[Leak]
    history: list[tuple[float, int]]   # (day before window, pipe index) past repairs
    crews: int
    repair_gangs: int
    background_k: np.ndarray


def _hazard(p: Pipe, mats: dict, today_year: int = 2026) -> float:
    age = max(today_year - p.year, 1)
    small = 1.4 if p.diameter <= 0.1 else 1.0
    return mats[p.material]["hazard"] * (age / 50) ** 1.3 * small * p.length / 1000


def build(split: str, seed: int) -> Truth:
    w = load("world")
    sp = w["splits"][split]
    net, mats, lk = w["network"], w["materials"], w["leaks"]
    dq = {**w["data_quality"], **{k: v for k, v in sp.items() if k in w["data_quality"]}}
    rng = np.random.default_rng([seed, 17])
    R, C = sp["grid"]
    br, bc = sp["dma_blocks"]
    s = net["spacing_m"]
    idx = np.arange(R * C).reshape(R, C)
    xy = np.stack(np.meshgrid(np.arange(C) * s, np.arange(R) * s), -1).reshape(-1, 2).astype(float) + rng.normal(0, s * 0.12, (R * C, 2))
    dma = ((np.arange(R)[:, None] * br // R) * bc + (np.arange(C)[None, :] * bc // C)).reshape(-1)
    n = R * C
    # smooth elevation field
    f = np.zeros(n)
    for _ in range(6):
        c0 = rng.uniform(0, [C * s, R * s])
        f += rng.normal(0, 1) * np.exp(-((xy - c0) ** 2).sum(1) / (2 * (s * rng.uniform(3, 7)) ** 2))
    lo, hi = net["elevation_m"]
    elevation = lo + (f - f.min()) / (np.ptp(f) + 1e-9) * (hi - lo)
    n_dma = br * bc
    old = rng.random(n_dma) < sp["old_town"]
    street_of_row = [STREETS[i % len(STREETS)] + " Road" for i in rng.permutation(len(STREETS))[:R]]
    street_of_col = [STREETS[i % len(STREETS)] + " Street" for i in rng.permutation(len(STREETS))[:C]]

    pipes: list[Pipe] = []

    def add(a, b, diameter, d, street):
        length = float(np.linalg.norm(xy[a] - xy[b]) * rng.uniform(1.0, 1.15)) if a >= 0 else float(rng.uniform(300, 900))
        if old[d] or rng.random() < 0.15:
            mat = str(rng.choice(["CI", "AC"], p=[0.6, 0.4]))
        else:
            mat = str(rng.choice(["DI", "PE"], p=[0.4, 0.6]))
        y0, y1 = mats[mat]["years"]
        year = int(rng.integers(y0, y1))
        cc = mats[mat]["c"] - (0.25 * max(0, 2026 - year - 30) if mat == "CI" else 0) + rng.normal(0, 4)
        pipes.append(Pipe(f"P{len(pipes) + 1:05d}", a, b, length, diameter, mat, year, float(max(cc, 40)), d, street))

    edges = []
    for r in range(R):
        for c in range(C):
            if c + 1 < C and dma[idx[r, c]] == dma[idx[r, c + 1]]:
                edges.append((idx[r, c], idx[r, c + 1], street_of_row[r]))
            if r + 1 < R and dma[idx[r, c]] == dma[idx[r + 1, c]]:
                edges.append((idx[r, c], idx[r + 1, c], street_of_col[c]))
    # drop a share of internal edges while keeping every DMA connected
    import networkx as nx

    g = nx.Graph()
    g.add_nodes_from(range(n))
    for a, b, st in edges:
        g.add_edge(a, b, street=st)
    for e in rng.permutation(len(edges)):
        a, b, _ = edges[e]
        if rng.random() < net["drop_edges"]:
            g.remove_edge(a, b)
            if not nx.has_path(g, a, b):
                g.add_edge(a, b, street=edges[e][2])
    inlet_node = {}
    for d in range(n_dma):
        members = np.where(dma == d)[0]
        cen = xy[members].mean(0)
        inlet_node[d] = int(members[np.argmin(((xy[members] - cen) ** 2).sum(1))])
        spine = set()
        for t in members[rng.choice(len(members), 4, replace=False)]:
            path = nx.shortest_path(g, inlet_node[d], int(t))
            spine |= {frozenset(p) for p in zip(path[:-1], path[1:], strict=True)}
        for a, b, data in g.subgraph(members).edges(data=True):
            dia = 0.15 if frozenset((a, b)) in spine else float(rng.choice([0.075, 0.1], p=[0.5, 0.5]))
            add(int(a), int(b), dia, d, data["street"])
    inlet_pipe = {}
    for d in range(n_dma):
        add(-1, inlet_node[d], 0.25, d, "Trunk Main")
        pipes[-1].dma = -1
        pipes[-1].material, pipes[-1].c = "DI", 125.0
        inlet_pipe[d] = len(pipes) - 1

    props = rng.poisson(net["properties_per_junction"], n).astype(float)
    share = rng.uniform(*net["smart_meter_share"], n_dma)
    metered = rng.binomial(props.astype(int), share[dma]).astype(float)
    loggers = sorted(int(x) for x in rng.choice(n, max(n_dma * 2, n // net["logger_every"]), replace=False))
    faults = {}
    for li in range(len(loggers)):
        if rng.random() < w["sensors"]["logger_fault_share"]:
            faults[li] = str(rng.choice(["drift", "stuck"]))
    legacy = set(range(net["legacy_dmas"]))
    m3h = set(int(x) for x in rng.choice(n_dma, dq["flow_units_m3h_dmas"], replace=False))
    bar = set(int(x) for x in rng.choice(len(loggers), dq["pressure_bar_loggers"], replace=False)) if dq["pressure_bar_loggers"] else set()

    # background leakage: tiny emitters proportional to connected main length (unavoidable losses)
    bg = np.zeros(n)
    for p in pipes:
        for node in (p.a, p.b):
            if node >= 0:
                bg[node] += 2.5e-9 * p.length
    # leaks during the window and before it
    days = w["days"]
    leaks: list[Leak] = []
    haz = np.array([_hazard(p, mats) if p.dma >= 0 else 0.0 for p in pipes])
    rel = haz / np.array([max(p.length, 1.0) / 1000 for p in pipes])          # hazard per km
    rate = lk["per_km_day"] * rel / rel[haz > 0].mean() * np.array([p.length / 1000 for p in pipes])

    def new_leak(pi, start, pre=False):
        p = pipes[pi]
        q50 = np.exp(rng.uniform(np.log(lk["size_ls"][0]), np.log(lk["size_ls"][1]))) / 1000
        surface = start + rng.uniform(*lk["surface_days"]) if rng.random() < lk["surface_share"] else np.inf
        burst = max(start, 0.0) + rng.geometric(lk["burst_per_day"]) if rng.random() < 0.5 else np.inf
        bk = rng.uniform(*lk["burst_ls"]) / 1000 / np.sqrt(50)
        leaks.append(Leak(f"LK{len(leaks) + 1:04d}", pi, p.a if rng.random() < 0.5 else p.b, start, q50 / np.sqrt(50), surface, burst, bk, pre))

    km = sum(p.length for p in pipes if p.dma >= 0) / 1000
    for _ in range(rng.poisson(lk["preexisting_per_km"] * km)):
        pi = int(rng.choice(len(pipes), p=haz / haz.sum()))
        new_leak(pi, -rng.uniform(5, 120), pre=True)
    for d in range(days):
        for pi in np.where(rng.random(len(pipes)) < rate)[0]:
            new_leak(int(pi), d + rng.uniform(0, 1))
    hist = []
    for pi, h in enumerate(haz):
        for _ in range(rng.poisson(h * 0.0012 * 365 * w["history_years"])):
            hist.append((-rng.uniform(0, 365 * w["history_years"]), pi))
    return Truth(n, xy, elevation, dma, props, metered, pipes, inlet_pipe, loggers, faults, legacy, m3h, bar, leaks, hist, sp["crews"], sp["repair_gangs"], bg)


def pattern(hour: int) -> float:
    """Diurnal demand factor (mean 1)."""
    base = np.array([0.45, 0.35, 0.3, 0.28, 0.3, 0.5, 1.0, 1.6, 1.7, 1.4, 1.2, 1.1, 1.05, 1.0, 0.95, 0.95, 1.05, 1.3, 1.5, 1.45, 1.3, 1.1, 0.8, 0.6])
    return float(base[hour] / base.mean())


@dataclass
class DayTruth:
    """What happened in the network on one day, for one design's repair history."""
    inflow: np.ndarray           # [dma, 24] m3/s
    pressure: dict[int, np.ndarray]   # hour -> [n]
    leak_flow: dict[str, float]  # leak id -> mean m3/s over the day
    demand_night: np.ndarray     # [n] true consumption at the night hour (m3/s)
    demand_day_total: np.ndarray # [n] m3 per day


@dataclass
class Field:
    """One design's view of the physical network: which leaks are running, found, repaired."""
    truth: Truth
    repaired: dict[str, float] = field(default_factory=dict)
    found: dict[str, float] = field(default_factory=dict)
    _cache: dict = field(default_factory=dict)

    def network(self) -> Network:
        t = self.truth
        start = np.array([p.a if p.a >= 0 else -1 for p in t.pipes])
        end = np.array([p.b for p in t.pipes])
        r = hw_resistance(np.array([p.length for p in t.pipes]), np.array([p.diameter for p in t.pipes]), np.array([p.c for p in t.pipes]))
        return Network(t.n, t.elevation, start, end, r, np.array([load("world")["network"]["source_head_m"]], float))

    def active(self, day: float) -> list[Leak]:
        return [lk for lk in self.truth.leaks if lk.start <= day + 1 and lk.id not in self.repaired]

    def k_of(self, lk: Leak, day: float) -> float:
        g = load("world")["leaks"]["growth_per_day"]
        k = lk.k * (1 + g) ** max(0.0, day - lk.start)
        return lk.burst_k if day >= lk.burst else k

    def simulate(self, day: int, rng: np.random.Generator) -> DayTruth:
        t = self.truth
        net = self._cache.setdefault("net", self.network())
        base = t.properties * load("world")["network"]["litres_per_property_day"] / 1000 / 86400
        daily = rng.normal(1, 0.04, int(t.dma.max()) + 1)[t.dma] * rng.normal(1, 0.08, t.n)
        ek = t.background_k.copy()
        act = self.active(day)
        for lk in act:
            ek[lk.node] += self.k_of(lk, day + 0.5)
        press, leakq = {}, {}
        for h in HOURS:
            dem = base * daily * pattern(h)
            sol = solve(net, dem, ek, _cache=self._cache)
            press[h] = sol.pressure
            leakq[h] = sol.leak_flow
        inflow = np.zeros((int(t.dma.max()) + 1, 24))
        for h in range(24):
            lf = leakq[3] if (h < 6 or h >= 23) else leakq[13]
            per_node = base * daily * pattern(h) + lf
            inflow[:, h] = np.bincount(t.dma, weights=per_node, minlength=inflow.shape[0])
        lflow = {}
        for lk in act:
            p = 0.5 * (press[3][lk.node] + press[13][lk.node])
            lflow[lk.id] = self.k_of(lk, day + 0.5) * np.sqrt(max(p, 0.0))
        return DayTruth(inflow, press, lflow, base * daily * pattern(3), base * daily * 86400)
