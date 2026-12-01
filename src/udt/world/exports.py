"""What the utility's systems hand over: GIS, SCADA and logger metadata, work orders, and daily feeds.

The exports carry the problems real ones carry: imperial units in a legacy district with the unit column blank, duplicate
pipes left over from a migration, material spelled five ways, work orders that reference retired asset IDs or only a
street, logger sites keyed by a different node scheme, outstations sending m3/h (or bar) with no unit, smart-meter batches
that arrive days late and are sometimes resent. `ExportTruth` records the right answers, for scoring the integration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd

from udt.paths import load
from udt.world.utility import HOURS, DayTruth, Truth

EPOCH = date(2026, 3, 2)
SPELL = {"CI": ["CI", "Cast Iron", "cast_iron", "C.I."], "AC": ["AC", "Asbestos Cement", "asbestos"], "DI": ["DI", "Ductile Iron", "ductile"],
         "PE": ["PE", "HPPE", "Polyethylene", "MDPE"]}


def dma_code(d: int) -> str:
    return f"DMA-{chr(65 + d)}"


def day_str(day: float) -> str:
    return (EPOCH + timedelta(days=int(np.floor(day)))).isoformat()


@dataclass
class ExportTruth:
    duplicates: dict[str, str] = field(default_factory=dict)     # duplicate pipe id -> real pipe id
    old_ids: dict[str, str] = field(default_factory=dict)        # retired id -> pipe id
    imperial_pipes: set[str] = field(default_factory=set)
    missing_diameter: set[str] = field(default_factory=set)
    logger_node: dict[str, str] = field(default_factory=dict)    # logger id -> junction id
    wo_pipe: dict[str, str] = field(default_factory=dict)        # work order id -> pipe id
    m3h_tags: set[str] = field(default_factory=set)
    bar_loggers: set[str] = field(default_factory=set)


@dataclass
class Exports:
    gis_pipes: pd.DataFrame
    gis_nodes: pd.DataFrame
    loggers: pd.DataFrame
    scada_tags: pd.DataFrame
    work_orders: pd.DataFrame
    id_history: pd.DataFrame
    truth: ExportTruth


def export(t: Truth, seed: int) -> Exports:
    rng = np.random.default_rng([seed, 23])
    dq = load("world")["data_quality"]
    et = ExportTruth()
    node_id = [f"J{i + 1:04d}" for i in range(t.n)]
    rows = []
    for p in t.pipes:
        legacy = p.dma in t.legacy_dmas
        dia, unit = (round(p.diameter / 0.0254), "") if legacy else (round(p.diameter * 1000), "mm")
        if legacy:
            et.imperial_pipes.add(p.id)
        if p.dma >= 0 and rng.random() < dq["missing_diameter_share"]:
            dia, unit = None, ""
            et.missing_diameter.add(p.id)
        mat = str(rng.choice(SPELL[p.material])) if dq["material_spellings"] else p.material
        rows.append({"pipe_id": p.id, "from_node": "SOURCE" if p.a < 0 else node_id[p.a], "to_node": node_id[p.b], "length_m": round(p.length, 1),
                     "diameter": dia, "diameter_unit": unit, "material": mat, "install_year": p.year, "street": p.street,
                     "dma_code": "TRUNK" if p.dma < 0 else dma_code(p.dma)})
        if p.dma >= 0 and rng.random() < dq["duplicate_pipe_share"]:
            dup = f"OLD-{rng.integers(10000, 99999)}"
            et.duplicates[dup] = p.id
            et.old_ids[dup] = p.id
            r2 = dict(rows[-1])
            r2.update(pipe_id=dup, length_m=round(p.length * rng.uniform(0.99, 1.01), 1), material=str(rng.choice(SPELL[p.material])))
            if rng.random() < 0.5:
                r2["from_node"], r2["to_node"] = r2["to_node"], r2["from_node"]
            rows.append(r2)
    gis_pipes = pd.DataFrame(rows).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    # retired IDs that only appear in old work orders
    for p in t.pipes:
        if p.dma in t.legacy_dmas and rng.random() < 0.6:
            et.old_ids.setdefault(f"OLD-{rng.integers(10000, 99999)}", p.id)
    hist_ids = [k for k in et.old_ids if k not in et.duplicates]
    id_history = pd.DataFrame([{"old_id": k, "new_id": v} for k, v in et.old_ids.items() if k in hist_ids and rng.random() < 0.7])

    gis_nodes = pd.DataFrame({"node_id": node_id, "x": t.xy[:, 0].round(1), "y": t.xy[:, 1].round(1), "elevation_m": t.elevation.round(2),
                              "dma_code": [dma_code(d) for d in t.dma], "properties": t.properties.astype(int), "metered_properties": t.metered.astype(int)})
    lrows = []
    for li, j in enumerate(t.loggers):
        lid = f"PL{li + 1:02d}"
        et.logger_node[lid] = node_id[j]
        unit = "" if (li in t.bar_loggers or rng.random() < 0.4) else "m"
        if li in t.bar_loggers:
            et.bar_loggers.add(lid)
        lrows.append({"logger_id": lid, "site_ref": f"NODE_{int(round(t.xy[j, 0], -1))}_{int(round(t.xy[j, 1], -1))}", "unit": unit})
    loggers = pd.DataFrame(lrows)
    trows = []
    for d in sorted(set(t.dma.tolist())):
        tag = f"{dma_code(d).replace('-', '')}_INLET_FLOW"
        if d in t.m3h_dmas:
            et.m3h_tags.add(tag)
        trows.append({"tag": tag, "description": f"{dma_code(d)} inlet meter", "unit": "" if d in t.m3h_dmas else "l/s"})
    scada_tags = pd.DataFrame(trows)
    wrows = []
    for i, (day, pi) in enumerate(sorted(t.history)):
        p = t.pipes[pi]
        wid = f"WO{i + 1:06d}"
        et.wo_pipe[wid] = p.id
        olds = [k for k, v in et.old_ids.items() if v == p.id]
        u = rng.random()
        if olds and u < 0.7:
            ref, note = str(rng.choice(olds)), "repair clamp fitted"
        elif u < 0.25:
            ref, note = "", f"leak on {p.street} near {p.a + 1 if p.a >= 0 else p.b + 1} approx {int(p.length)}m main"
        else:
            ref, note = p.id, "repair"
        wrows.append({"wo_id": wid, "raised": day_str(day), "asset_ref": ref, "type": "REPAIR", "notes": note,
                      "street": p.street if not ref else ""})
    work_orders = pd.DataFrame(wrows)
    return Exports(gis_pipes, gis_nodes, loggers, scada_tags, work_orders, id_history, et)


@dataclass
class Feeds:
    scada: pd.DataFrame          # ts, tag, value, unit
    meters: pd.DataFrame         # node_ref, reading_date, window, litres  (arrives late, sometimes twice)
    contacts: pd.DataFrame       # day, channel, text


def feeds(t: Truth, seed: int, day: int, dt: DayTruth, visible: list[tuple[str, int]], bursts: list[tuple[str, int]], pending: list) -> Feeds:
    """One day's feeds. Noise is keyed by (seed, day) only, so every design sees the same sensor noise."""
    w = load("world")
    rng = np.random.default_rng([seed, day + 1000, 5])
    sn = w["sensors"]
    rows = []
    for d in range(dt.inflow.shape[0]):
        tag = f"{dma_code(d).replace('-', '')}_INLET_FLOW"
        for h in range(24):
            v = dt.inflow[d, h] * 1000 * rng.normal(1, sn["flow_noise"])
            if d in t.m3h_dmas:
                rows.append({"ts": f"{day_str(day)}T{h:02d}:00", "tag": tag, "value": round(v * 3.6, 3), "unit": ""})
            else:
                rows.append({"ts": f"{day_str(day)}T{h:02d}:00", "tag": tag, "value": round(v, 3), "unit": "l/s"})
    for li, j in enumerate(t.loggers):
        for h in HOURS:
            p = dt.pressure[h][j] + rng.normal(0, sn["pressure_noise_m"])
            fault = t.logger_fault.get(li)
            if fault == "drift":
                p += 0.03 * day
            elif fault == "stuck" and day > 10:
                p = 55.0
            unit = "m"
            if li in t.bar_loggers:
                p, unit = p / 10.197, ""
            rows.append({"ts": f"{day_str(day)}T{h:02d}:00", "tag": f"PL{li + 1:02d}_PRESSURE", "value": round(p, 3), "unit": unit})
    scada = pd.DataFrame(rows)
    # smart meters: metered share of each junction's true consumption, delivered 1-3 days late
    share = np.where(t.properties > 0, t.metered / np.maximum(t.properties, 1), 0)
    lo, hi = sn["smart_meter_delay_days"]
    arrive = day + int(rng.integers(lo, hi + 1))
    batch = []
    for j in np.where(t.metered > 0)[0]:
        night = dt.demand_night[j] * share[j] * 3600 * 1000 * rng.normal(1, 0.05)
        total = dt.demand_day_total[j] * share[j] * 1000 * rng.normal(1, 0.03)
        batch.append({"node_ref": f"J{j + 1:04d}", "reading_date": day_str(day), "window": "02-04", "litres": round(night, 1)})
        batch.append({"node_ref": f"J{j + 1:04d}", "reading_date": day_str(day), "window": "day", "litres": round(total, 1)})
    resend = [r for r in batch if rng.random() < load("world")["data_quality"]["meter_resend_share"]]
    pending.append((arrive, batch + resend))
    due = [r for a, b in pending if a == day for r in b]
    pending[:] = [(a, b) for a, b in pending if a != day]
    crow = []
    for _lid, node in visible:
        crow.append({"day": day, "channel": "phone", "text": f"Water coming up through the pavement on {_street_near(t, node, rng)}"})
    for _lid, node in bursts:
        crow.append({"day": day, "channel": "phone", "text": f"No water, burst main on {_street_near(t, node, rng)}"})
    return Feeds(scada, pd.DataFrame(due, columns=["node_ref", "reading_date", "window", "litres"]), pd.DataFrame(crow, columns=["day", "channel", "text"]))


def _street_near(t: Truth, node: int, rng) -> str:
    st = sorted({p.street for p in t.pipes if (p.a == node or p.b == node) and p.dma >= 0})
    if len(st) >= 2:
        a, b = rng.choice(len(st), 2, replace=False)
        return f"the corner of {st[a]} and {st[b]}"
    return st[0] if st else "an unknown street"
