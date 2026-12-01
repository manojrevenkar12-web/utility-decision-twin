"""Where in the DMA the excess flow is escaping: hydraulic evidence from the loggers times the pipe risk prior.

For each candidate junction the twin predicts how the DMA's loggers would read if the excess were escaping there rather
than spread over the DMA by properties; the residuals the loggers actually show are compared with each prediction.
The posterior over junctions is spread onto the pipes that meet there, in proportion to their risk.
"""

from __future__ import annotations

import numpy as np

from udt.core.ontology import Ontology
from udt.core.twin import Twin
from udt.paths import load


def pipe_prior(on: Ontology, dma: str) -> dict[str, float]:
    pipes = on.pipes_in(dma)
    r = np.array([max(p.attrs.get("risk", 0.0), 1e-4) for p in pipes])
    return {p.id: float(v) for p, v in zip(pipes, r / r.sum(), strict=True)}


def rank(on: Ontology, twin: Twin | None, dma: str, flow_ls: float, residuals: list[dict[int, dict[str, float]]] | None,
         inflow: dict[int, dict[str, float]] | None, use_prior: bool = True) -> list[tuple[str, float]]:
    """Pipes in the DMA ranked by the probability that they carry the leak. residuals: per recent day, per hour, per
    logger, observed minus twin-predicted pressure (offsets removed)."""
    c = load("platform")["localisation"]
    prior = pipe_prior(on, dma) if use_prior else {p.id: 1.0 for p in on.pipes_in(dma)}
    if twin is None or not residuals or inflow is None:
        return sorted(prior.items(), key=lambda kv: -kv[1])
    cand_ll = None
    cand = None
    for h in (3, 13):
        lg, cand, sig = twin.signature(dma, h, inflow[h])
        if not lg:
            continue
        for day in residuals:
            r = np.array([day[h].get(x, np.nan) for x in lg])
            ok = ~np.isnan(r)
            if ok.sum() == 0:
                continue
            pred = sig[ok] * flow_ls
            ll = -((r[ok][:, None] - pred) ** 2).sum(0) / (2 * c["logger_sigma_m"] ** 2)
            cand_ll = ll if cand_ll is None else cand_ll + ll
    if cand_ll is None:
        return sorted(prior.items(), key=lambda kv: -kv[1])
    ll = cand_ll - cand_ll.max()
    node_post = np.exp(ll / max(1, len(residuals)))   # tempered: days are not independent
    node_post /= node_post.sum()
    post = {}
    j_of = {twin.junctions[j]: k for k, j in enumerate(cand)}
    for p in on.pipes_in(dma):
        ev = 0.5 * sum(node_post[j_of[e]] for e in (p.rel["from"], p.rel["to"]) if e in j_of)
        post[p.id] = ev * (prior[p.id] ** c["prior_weight"])
    s = sum(post.values()) or 1.0
    return sorted(((k, v / s) for k, v in post.items()), key=lambda kv: -kv[1])
