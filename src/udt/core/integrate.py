"""Heterogeneous data integration: GIS, logger and SCADA metadata, work orders and meter feeds into canonical records.

Every value that a rule changed carries lineage: the source file, the source row, the rule and the original value, so
an operator (or the agent) can say where a number came from.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from udt.paths import load

CURRENT_ID = re.compile(r"^P\d{5}$")
NODE_REF = re.compile(r"^NODE_(-?\d+)_(-?\d+)$")


@dataclass
class Lineage:
    source: str
    row: int
    rule: str = "as exported"
    original: object = None


@dataclass
class Integrated:
    pipes: pd.DataFrame                       # canonical pipes: id, a, b, length_m, diameter_m, material, year, street, dma
    nodes: pd.DataFrame
    logger_node: dict[str, str]
    old_to_new: dict[str, str]
    repairs: list[tuple[str, float, float]]   # (pipe id, weight, day) from work orders; weight < 1 when a text match was ambiguous
    flow_unit_factor: dict[str, float]        # tag -> multiplier to l/s
    logger_factor: dict[str, float]           # logger -> multiplier to m
    lineage: dict[tuple[str, str], Lineage] = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)


def canonical_material(raw: str, cfg: dict) -> str | None:
    s = str(raw).strip().lower()
    for code, m in cfg.items():
        if s == code.lower() or s in m["aliases"]:
            return code
    return None


def integrate(gis_pipes: pd.DataFrame, gis_nodes: pd.DataFrame, loggers: pd.DataFrame, scada_tags: pd.DataFrame, work_orders: pd.DataFrame,
              id_history: pd.DataFrame, first_day_scada: pd.DataFrame | None = None) -> Integrated:
    c = load("platform")
    ic, mats = c["integration"], c["materials"]
    lin: dict[tuple[str, str], Lineage] = {}
    issues: list[dict] = []
    P = gis_pipes.copy()
    P["row"] = np.arange(len(P))

    # materials
    canon = []
    for _, r in P.iterrows():
        m = canonical_material(r["material"], mats)
        if m is None:
            issues.append({"kind": "unknown_material", "pipe": r["pipe_id"], "value": r["material"]})
        elif m != r["material"]:
            lin[(r["pipe_id"], "material")] = Lineage("gis_pipes", int(r["row"]), "material alias", r["material"])
        canon.append(m)
    P["material"] = canon

    # diameters: unit column, then magnitude, then impute from neighbours on the same street
    dia = []
    for _, r in P.iterrows():
        v, u = r["diameter"], str(r["diameter_unit"] or "").strip().lower()
        if pd.isna(v):
            dia.append(np.nan)
            continue
        v = float(v)
        if u == "mm" or (not u and v > ic["imperial_max_value"]):
            dia.append(v / 1000)
        else:
            dia.append(v * 0.0254)
            lin[(r["pipe_id"], "diameter")] = Lineage("gis_pipes", int(r["row"]), "inches (unit blank, value below 30)", v)
    P["diameter_m"] = dia
    for i in np.where(P["diameter_m"].isna())[0]:
        r = P.iloc[i]
        same = P[(P["street"] == r["street"]) & P["diameter_m"].notna()]
        guess = float(same["diameter_m"].median()) if len(same) else 0.1
        P.iat[i, P.columns.get_loc("diameter_m")] = guess
        lin[(r["pipe_id"], "diameter")] = Lineage("gis_pipes", int(r["row"]), "imputed: median diameter on the same street", None)
        issues.append({"kind": "missing_diameter", "pipe": r["pipe_id"]})

    # duplicates: same unordered endpoints, length within tolerance; keep the current-scheme id
    key = P.apply(lambda r: tuple(sorted((r["from_node"], r["to_node"]))), axis=1)
    P["key"] = key
    old_to_new: dict[str, str] = {}
    drop = set()
    for _, grp in P.groupby("key"):
        if len(grp) < 2:
            continue
        keep = grp[grp["pipe_id"].str.match(CURRENT_ID)]
        if keep.empty:
            continue
        k = keep.iloc[0]
        for _, r in grp.iterrows():
            if r["pipe_id"] == k["pipe_id"]:
                continue
            if abs(r["length_m"] - k["length_m"]) / k["length_m"] <= ic["duplicate_length_tolerance"]:
                drop.add(r["pipe_id"])
                old_to_new[r["pipe_id"]] = k["pipe_id"]
                issues.append({"kind": "duplicate_pipe", "pipe": r["pipe_id"], "kept": k["pipe_id"]})
    P = P[~P["pipe_id"].isin(drop)].copy()
    for _, r in id_history.iterrows():
        old_to_new.setdefault(r["old_id"], r["new_id"])
    pipes = pd.DataFrame({"id": P["pipe_id"], "a": P["from_node"], "b": P["to_node"], "length_m": P["length_m"].astype(float),
                          "diameter_m": P["diameter_m"].astype(float), "material": P["material"], "year": P["install_year"].astype(int),
                          "street": P["street"], "dma": P["dma_code"]}).sort_values("id").reset_index(drop=True)

    # logger sites: NODE_x_y (rounded coordinates) -> nearest junction
    xy = gis_nodes[["x", "y"]].to_numpy()
    logger_node, logger_factor = {}, {}
    for _, r in loggers.iterrows():
        m = NODE_REF.match(str(r["site_ref"]))
        if not m:
            issues.append({"kind": "unparsed_logger_site", "logger": r["logger_id"]})
            continue
        d = np.hypot(xy[:, 0] - int(m[1]), xy[:, 1] - int(m[2]))
        j = int(np.argmin(d))
        if d[j] <= ic["logger_match_m"]:
            logger_node[r["logger_id"]] = gis_nodes["node_id"].iloc[j]
        else:
            issues.append({"kind": "logger_unmatched", "logger": r["logger_id"]})
        logger_factor[r["logger_id"]] = 1.0

    # flow tag units: a blank unit is resolved from the first day's volumes against the properties served
    flow_factor = {}
    props = gis_nodes.groupby("dma_code")["properties"].sum()
    for _, r in scada_tags.iterrows():
        unit = str(r["unit"] or "").strip().lower()
        if unit == "l/s":
            flow_factor[r["tag"]] = 1.0
            continue
        factor = 1.0
        if first_day_scada is not None:
            code = "DMA-" + r["tag"][3]
            mean = first_day_scada.loc[first_day_scada["tag"] == r["tag"], "value"].mean()
            expected = props.get(code, 0) * c["demand"]["litres_per_property_day"] / 86400 * 1.15
            if expected > 0 and mean > 0 and abs(np.log(mean / expected / 3.6)) < abs(np.log(mean / expected)):
                factor = 1 / 3.6
        flow_factor[r["tag"]] = factor
        issues.append({"kind": "flow_unit_inferred", "tag": r["tag"], "factor": factor})
    if first_day_scada is not None:
        for lid in logger_factor:
            v = first_day_scada.loc[first_day_scada["tag"] == f"{lid}_PRESSURE", "value"]
            if len(v) and v.median() < 15:
                logger_factor[lid] = 10.197
                issues.append({"kind": "pressure_unit_inferred", "logger": lid, "unit": "bar"})

    # work orders -> pipes (direct, through retired ids, or by street and approximate length)
    current = set(pipes["id"])
    by_street = defaultdict(list)
    for _, r in pipes.iterrows():
        by_street[r["street"]].append((r["id"], r["length_m"]))
    repairs = []
    for _, r in work_orders.iterrows():
        ref = str(r["asset_ref"] or "")
        day = float((pd.Timestamp(r["raised"]) - pd.Timestamp("2026-03-02")).days)
        if ref in current:
            repairs.append((ref, 1.0, day))
        elif ref in old_to_new:
            repairs.append((old_to_new[ref], 1.0, day))
        else:
            m = re.search(r"leak on (.+?) near .* approx (\d+)m", str(r["notes"]))
            if not m:
                issues.append({"kind": "work_order_unresolved", "wo": r["wo_id"]})
                continue
            street, approx = m[1], float(m[2])
            cands = [pid for pid, ln in by_street.get(street, []) if abs(ln - approx) / max(ln, 1) <= ic["wo_length_tolerance"]]
            if not cands:
                issues.append({"kind": "work_order_unresolved", "wo": r["wo_id"]})
                continue
            for pid in cands:
                repairs.append((pid, 1.0 / len(cands), day))
    return Integrated(pipes, gis_nodes.copy(), logger_node, old_to_new, repairs, flow_factor, logger_factor, lin, issues)


def raw(gis_pipes: pd.DataFrame, gis_nodes: pd.DataFrame, loggers: pd.DataFrame, scada_tags: pd.DataFrame, work_orders: pd.DataFrame) -> Integrated:
    """What a model built straight from the exports looks like: units taken at face value, duplicates kept, only direct
    work-order references, logger sites matched by exact coordinates only. Used by the ablation that skips integration."""
    P = gis_pipes.copy()
    mats = load("platform")["materials"]
    P["material"] = [canonical_material(m, mats) or "DI" for m in P["material"]]
    dia = [(float(v) / 1000 if not pd.isna(v) else 0.1) for v in P["diameter"]]   # every number read as millimetres
    pipes = pd.DataFrame({"id": P["pipe_id"], "a": P["from_node"], "b": P["to_node"], "length_m": P["length_m"].astype(float), "diameter_m": dia,
                          "material": P["material"], "year": P["install_year"].astype(int), "street": P["street"], "dma": P["dma_code"]})
    logger_node = {}
    for _, r in loggers.iterrows():
        m = NODE_REF.match(str(r["site_ref"]))
        hit = gis_nodes[(gis_nodes["x"] == int(m[1])) & (gis_nodes["y"] == int(m[2]))] if m else gis_nodes.iloc[:0]
        if len(hit):
            logger_node[r["logger_id"]] = hit["node_id"].iloc[0]
    current = set(pipes["id"])
    repairs = [(str(r["asset_ref"]), 1.0, float((pd.Timestamp(r["raised"]) - pd.Timestamp("2026-03-02")).days))
               for _, r in work_orders.iterrows() if str(r["asset_ref"] or "") in current]
    return Integrated(pipes.sort_values("id").reset_index(drop=True), gis_nodes.copy(), logger_node, {}, repairs,
                      {t: 1.0 for t in scada_tags["tag"]}, {lid: 1.0 for lid in loggers["logger_id"]})


class MeterStore:
    """Smart-meter readings that arrive late and sometimes twice. A reading date is usable once complete."""

    def __init__(self, expected_points: int):
        self.expected = expected_points
        self.data: dict[tuple[str, str, str], float] = {}
        self.dupes = 0

    def add(self, batch: pd.DataFrame) -> None:
        for r in batch.itertuples(index=False):
            k = (r.node_ref, r.reading_date, r.window)
            if k in self.data:
                self.dupes += 1
            self.data[k] = float(r.litres)

    def complete_dates(self) -> list[str]:
        cnt = defaultdict(int)
        for (_, d, w) in self.data:
            if w == "02-04":
                cnt[d] += 1
        wm = load("platform")["integration"]["meter_watermark"]
        return sorted(d for d, n in cnt.items() if n >= wm * self.expected)

    def night(self, date: str) -> dict[str, float]:
        return {n: v for (n, d, w), v in self.data.items() if d == date and w == "02-04"}
