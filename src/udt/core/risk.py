"""Pipe failure risk from the utility's own repair history (Poisson regression on material, age, diameter, length).

The history arrives through integration: work orders that referenced retired IDs or only a street are attached to pipes
there, ambiguous text matches with fractional weight. A model fitted to the raw exports sees only part of the history.
"""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import PoissonRegressor

from udt.core.ontology import Ontology

MATS = ["CI", "AC", "DI", "PE"]


def features(on: Ontology) -> tuple[list[str], np.ndarray]:
    ids, X = [], []
    for p in on.of("Pipe"):
        if "inDMA" not in p.rel:
            continue
        a = p.attrs
        age = max(2026 - a["year"], 1)
        X.append([a["material"] == m for m in MATS] + [np.log(age), a["diameter_m"] <= 0.1, np.log(max(a["length_m"], 1))])
        ids.append(p.id)
    return ids, np.array(X, float)


def fit(on: Ontology) -> dict[str, float]:
    """Expected repairs per year per pipe."""
    ids, X = features(on)
    counts = dict.fromkeys(ids, 0.0)
    years = 3.0
    for wo in on.of("WorkOrder"):
        if wo.rel["on"] in counts:
            counts[wo.rel["on"]] += wo.attrs["weight"]
    y = np.array([counts[i] for i in ids])
    model = PoissonRegressor(alpha=1e-3, max_iter=500).fit(X, y / years)
    pred = model.predict(X)
    for i, v in zip(ids, pred, strict=True):
        on.objs[i].attrs["risk"] = float(v)
    return dict(zip(ids, pred.tolist(), strict=True))


def age_order(on: Ontology, dma: str) -> list[str]:
    """The status quo's survey order: oldest pipes first."""
    return [p.id for p in sorted(on.pipes_in(dma), key=lambda p: (p.attrs["year"], p.id))]
