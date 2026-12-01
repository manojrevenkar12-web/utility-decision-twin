"""Daily SCADA and logger feeds into the units the platform works in (l/s and metres), using integration's unit factors."""

from __future__ import annotations

from collections import defaultdict

import pandas as pd

from udt.core.integrate import Integrated


def parse_scada(scada: pd.DataFrame, I: Integrated) -> tuple[dict[int, dict[str, float]], dict[int, dict[str, float]]]:  # noqa: E741
    """-> (inflow l/s by hour by DMA code, pressure m by hour by logger id)."""
    inflow: dict[int, dict[str, float]] = defaultdict(dict)
    press: dict[int, dict[str, float]] = defaultdict(dict)
    for r in scada.itertuples(index=False):
        h = int(r.ts[11:13])
        if r.tag.endswith("_INLET_FLOW"):
            inflow[h]["DMA-" + r.tag[3]] = float(r.value) * I.flow_unit_factor.get(r.tag, 1.0)
        elif r.tag.endswith("_PRESSURE"):
            lid = r.tag.split("_")[0]
            if lid in I.logger_node:
                press[h][lid] = float(r.value) * I.logger_factor.get(lid, 1.0)
    return dict(inflow), dict(press)


def geocode(text: str, on) -> list[str]:
    """A public report ('... on the corner of Mill Road and Oak Street') -> candidate pipes, most specific first."""
    import re

    m = re.search(r"corner of (.+?) and (.+)$", text)
    if m:
        js = on.junctions_where(m[1], m[2])
        pipes = {p.id for j in js for p in on.pipes_at(j)}
        if pipes:
            return sorted(pipes)
    m = re.search(r"on (.+)$", text)
    if m:
        st = m[1].replace("the corner of ", "").split(" and ")[0]
        return sorted(p.id for p in on.pipes_on_street(st))
    return []
