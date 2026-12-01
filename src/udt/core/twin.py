"""The hydraulic twin: the network as the platform believes it is, calibrated against pressure loggers.

Built from the ontology (so every integration error becomes a modelling error), with Hazen-Williams C assumed from
material and age, then one roughness multiplier per DMA fitted to logger pressures. Its job here is the leak signature:
how much each logger should drop if the excess night flow were escaping at a given junction.
"""

from __future__ import annotations

import numpy as np

from udt.core.ontology import Ontology
from udt.hydraulics import Network, hw_resistance, sensitivity, solve
from udt.paths import load

HOURS = (3, 13)


class Twin:
    def __init__(self, on: Ontology, source_head: float):
        c = load("platform")
        self.on = on
        self.junctions = [o.id for o in on.of("Junction")]
        self.idx = {j: i for i, j in enumerate(self.junctions)}
        J = on.of("Junction")
        self.elev = np.array([o.attrs["elevation_m"] for o in J])
        self.props = np.array([o.attrs["properties"] for o in J], float)
        self.dma = np.array([o.rel["inDMA"] for o in J])
        self.pipes = on.of("Pipe")
        start, end, c0, L, D, pdma = [], [], [], [], [], []
        for p in self.pipes:
            a, b = p.rel["from"], p.rel["to"]
            start.append(-1 if a == "SOURCE" else self.idx[a])
            end.append(self.idx[b])
            m = c["materials"][p.attrs["material"]]
            c0.append(max(40.0, m["c_new"] - m["c_loss_per_year"] * max(0, 2026 - p.attrs["year"])))
            L.append(p.attrs["length_m"])
            D.append(p.attrs["diameter_m"])
            pdma.append(p.rel.get("inDMA", "TRUNK"))
        self.start, self.end = np.array(start), np.array(end)
        self.c0, self.L, self.D, self.pdma = np.array(c0), np.array(L), np.array(D), np.array(pdma)
        self.mult = {d: 1.0 for d in set(self.dma)}
        self.source_head = source_head
        self.loggers = {o.id: self.idx[o.rel["observes"]] for o in on.of("Logger") if o.rel.get("observes") in self.idx}
        self.offset: dict[str, float] = {}
        self._sens: dict = {}

    def network(self) -> Network:
        m = np.array([self.mult.get(d, 1.0) for d in self.pdma])
        return Network(len(self.junctions), self.elev, self.start, self.end, hw_resistance(self.L, self.D, self.c0 * m), np.array([self.source_head]))

    def demand(self, inflow_ls: dict[str, float]) -> np.ndarray:
        """Spread each DMA's measured inflow over its junctions by properties (the twin does not know where leaks are)."""
        q = np.zeros(len(self.junctions))
        for d, v in inflow_ls.items():
            sel = self.dma == d
            if sel.any() and self.props[sel].sum() > 0:
                q[sel] = v / 1000 * self.props[sel] / self.props[sel].sum()
        return q

    def predict(self, inflow_ls: dict[str, float]) -> dict[str, float]:
        sol = solve(self.network(), self.demand(inflow_ls))
        return {lid: float(sol.pressure[j]) for lid, j in self.loggers.items()}

    def calibrate(self, days: list[tuple[dict[int, dict[str, float]], dict[int, dict[str, float]]]]) -> None:
        """days: [(inflow by hour by DMA, observed logger pressure by hour)]. Fits one C multiplier per DMA, then a
        per-logger offset (survey datum errors, slow drift) from the median remaining residual."""
        grid = np.linspace(0.5, 1.5, 11)
        for d in sorted(self.mult):
            lg = [lid for lid, j in self.loggers.items() if self.dma[j] == d]
            if not lg:
                continue
            best, best_err = 1.0, np.inf
            for gm in grid:
                self.mult[d] = gm
                err = []
                for inflow, obs in days:
                    for h in HOURS:
                        pred = self.predict(inflow[h])
                        dd = [obs[h][x] - pred[x] for x in lg if x in obs[h]]
                        if len(dd) > 1:
                            err.append(np.var(dd) + 0.0)
                        # day minus night difference removes datum offsets: that is what roughness explains
                    if len(lg) and all(x in obs[3] and x in obs[13] for x in lg):
                        p3, p13 = self.predict(inflow[3]), self.predict(inflow[13])
                        err.append(np.mean([((obs[3][x] - obs[13][x]) - (p3[x] - p13[x])) ** 2 for x in lg]) * 4)
                e = float(np.mean(err)) if err else np.inf
                if e < best_err:
                    best, best_err = gm, e
            self.mult[d] = best
        res = {lid: [] for lid in self.loggers}
        for inflow, obs in days:
            for h in HOURS:
                pred = self.predict(inflow[h])
                for lid in self.loggers:
                    if lid in obs[h]:
                        res[lid].append(obs[h][lid] - pred[lid])
        self.offset = {lid: float(np.median(v)) if v else 0.0 for lid, v in res.items()}
        self._sens = {}

    def signature(self, dma: str, hour: int, inflow_ls: dict[str, float]) -> tuple[list[str], np.ndarray, np.ndarray]:
        """(loggers in the DMA, candidate junction indices, [logger, candidate] pressure change per l/s of leak at the
        candidate, relative to the same flow spread over the DMA by properties)."""
        key = (dma, hour)
        if key not in self._sens:
            lg = [lid for lid, j in self.loggers.items() if self.dma[j] == dma]
            cand = np.where(self.dma == dma)[0]
            if not lg:
                self._sens[key] = (lg, cand, np.zeros((0, len(cand))))
            else:
                net = self.network()
                S = sensitivity(net, self.demand(inflow_ls), None, [self.loggers[x] for x in lg]) / 1000   # per l/s
                w = self.props[cand] / max(self.props[cand].sum(), 1)
                self._sens[key] = (lg, cand, S[:, cand] - (S[:, cand] @ w)[:, None])
        return self._sens[key]
