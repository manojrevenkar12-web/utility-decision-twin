"""Every design runs the same utility, the same leaks and the same sensor noise for the same 60 days.

A design sees exports and daily feeds, decides the day's crew work, and the field adjudicates what the crews find
(truth). Water lost is the true leak flow integrated over the window, so a design only saves water by getting crews to
real leaks sooner.
"""

from __future__ import annotations

import re
import zlib
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from udt.core import risk
from udt.core.detect import NightFlow
from udt.core.dispatch import Job, plan, survey_jobs
from udt.core.feeds import geocode, parse_scada
from udt.core.integrate import Integrated, MeterStore, integrate, raw
from udt.core.localise import rank
from udt.core.ontology import Ontology, from_integrated
from udt.core.steptest import infer, plan_sections
from udt.core.twin import Twin
from udt.paths import load
from udt.world.exports import day_str, export, feeds
from udt.world.utility import Field, Truth, build

DESIGNS: dict[str, dict] = {
    "STATUS_QUO": {"label": "Today: night-flow trend alarm, oldest-pipe-first survey, first-in first-out", "data": "integrated", "detect": "trend",
                   "rank": "age", "dispatch": "fifo", "geocode": "streets"},
    "ANALYTICS": {"label": "Analytics add-on: meter-based alarm, risk-ranked survey, greedy plan", "data": "integrated", "detect": "components",
                  "rank": "risk", "dispatch": "greedy", "geocode": "corner"},
    "TWIN": {"label": "This repo: integrated ontology, meter-based alarm, twin-planned night step tests, risk-ranked survey, MILP plan",
             "data": "integrated", "detect": "components", "rank": "risk", "dispatch": "milp", "geocode": "corner", "steptest": True},
    "A1": {"label": "TWIN built from the raw exports (no integration)", "data": "raw", "detect": "components", "rank": "risk", "dispatch": "milp",
           "geocode": "corner", "steptest": True},
    "A2": {"label": "TWIN without step tests", "data": "integrated", "detect": "components", "rank": "risk", "dispatch": "milp", "geocode": "corner"},
    "A3": {"label": "TWIN with a greedy plan instead of the MILP", "data": "integrated", "detect": "components", "rank": "risk", "dispatch": "greedy",
           "geocode": "corner", "steptest": True},
    "A4": {"label": "TWIN without smart meters (fixed night allowance)", "data": "integrated", "detect": "allowance", "rank": "risk", "dispatch": "milp",
           "geocode": "corner", "steptest": True},
    "A5": {"label": "TWIN plus pressure-logger localisation on the calibrated twin", "data": "integrated", "detect": "components", "rank": "twin",
           "dispatch": "milp", "geocode": "corner", "steptest": True},
    "ORACLE": {"label": "Oracle: knows every running leak and where it is", "data": "integrated", "oracle": True},
}


@dataclass
class Prepared:
    truth: Truth
    exports: object
    data: dict[str, tuple[Integrated, Ontology, Twin]]
    commissioning: list
    integration_quality: dict


def prepare(split: str, seed: int) -> Prepared:
    t = build(split, seed)
    ex = export(t, seed)
    f0 = Field(t)
    pending: list = []
    comm = []
    for d in range(-load("platform")["localisation"]["calibration_days"], 0):
        dt = f0.simulate(d, np.random.default_rng([seed, d + 1000]))
        comm.append(feeds(t, seed, d, dt, [], [], pending))
    first = comm[0].scada
    I_int = integrate(ex.gis_pipes, ex.gis_nodes, ex.loggers, ex.scada_tags, ex.work_orders, ex.id_history, first)
    I_raw = raw(ex.gis_pipes, ex.gis_nodes, ex.loggers, ex.scada_tags, ex.work_orders)
    data = {}
    head = float(load("world")["network"]["source_head_m"])
    for name, I in (("integrated", I_int), ("raw", I_raw)):
        on = from_integrated(I)
        risk.fit(on)
        tw = Twin(on, head)
        tw.calibrate([parse_scada(c.scada, I) for c in comm])
        data[name] = (I, on, tw)
    return Prepared(t, ex, data, comm, integration_quality(I_int, I_raw, ex.truth))


def integration_quality(I: Integrated, R: Integrated, et) -> dict:  # noqa: E741
    dups = {k for k, v in I.old_to_new.items() if k in et.duplicates}
    found_dups = {i["pipe"] for i in I.issues if i["kind"] == "duplicate_pipe"}
    attached = sum(w for _, w, _ in I.repairs)
    raw_attached = sum(w for _, w, _ in R.repairs)
    m3h_ok = all(abs(I.flow_unit_factor[t] - 1 / 3.6) < 1e-9 for t in et.m3h_tags)
    bar_ok = all(abs(I.logger_factor.get(lid, 1) - 10.197) < 1e-9 for lid in et.bar_loggers)
    logger_ok = sum(I.logger_node.get(k) == v for k, v in et.logger_node.items())
    return {"duplicates_true": len(et.duplicates), "duplicates_found": len(found_dups), "duplicates_correct": len(dups & found_dups),
            "imperial_pipes": len(et.imperial_pipes), "flow_units_fixed": bool(m3h_ok), "pressure_units_fixed": bool(bar_ok),
            "loggers": len(et.logger_node), "loggers_matched": int(logger_ok), "loggers_matched_raw": len(R.logger_node),
            "work_orders": len(et.wo_pipe), "work_orders_attached": round(attached, 1), "work_orders_attached_raw": round(raw_attached, 1)}


@dataclass
class Ops:
    """Crew and outcome bookkeeping for one design on one utility."""
    water_m3: float = 0.0
    survey_h: float = 0.0
    dry_survey_h: float = 0.0
    locate_h: float = 0.0
    step_h: float = 0.0
    step_tests: int = 0
    repairs: int = 0
    found_day: dict = field(default_factory=dict)
    bursts: int = 0
    interruption_ch: float = 0.0
    found_by: dict = field(default_factory=lambda: defaultdict(int))
    repaired: dict = field(default_factory=dict)


def run_design(prep: Prepared, name: str, seed: int, hook=None) -> dict:
    """Run one design for the whole window. ``hook(state)`` is called at the end of each day with what an operator would see."""
    spec = DESIGNS[name]
    t = prep.truth
    w, c = load("world"), load("platform")
    cc = c["crews"]
    I, on, twin = prep.data[spec["data"]]
    _, on_true_streets, _ = prep.data["integrated"]
    fld = Field(t)
    ops = Ops()
    pending: list = []
    days = w["days"]
    dmas = {}
    for d in on.of("DMA"):
        km = sum(p.attrs["length_m"] for p in on.pipes_in(d.id)) / 1000
        metered = sum(j.attrs["metered_properties"] for j in on.of("Junction") if j.rel["inDMA"] == d.id)
        dmas[d.id] = {"properties": d.attrs["properties"], "metered": metered, "km": km}
    nf = NightFlow(dmas)
    meters = MeterStore(int(sum(1 for j in on.of("Junction") if j.attrs["metered_properties"] > 0)))
    for k, cm in enumerate(prep.commissioning):
        inflow, _ = parse_scada(cm.scada, I)
        for dma, v in inflow.get(3, {}).items():
            nf.add_flow(dma, day_str(k - len(prep.commissioning)), v)
    evaluated: set[str] = set()
    known: dict[str, str] = {}            # leak id -> pipe, located and awaiting repair
    contacts: list[dict] = []
    surveyed: dict[str, float] = {}       # pipe -> day last surveyed
    recent_res: dict[str, list] = defaultdict(list)
    lengths = {p.id: p.attrs["length_m"] for p in on.of("Pipe")}
    true_pipe_id = {i: p.id for i, p in enumerate(t.pipes)}
    leak_by_pipe_id = lambda pid: [lk for lk in fld.active(day) if true_pipe_id[lk.pipe] == pid and lk.id not in known]  # noqa: E731
    steps: dict[str, tuple[int, dict[str, float]]] = {}     # dma -> (day, pipe weight from the step test)
    sections_cache: dict[str, list] = {}
    burst_seen: set[str] = set()
    visible_seen: set[str] = set()
    log = []

    for day in range(days):
        dt = fld.simulate(day, np.random.default_rng([seed, day + 1000]))
        ops.water_m3 += sum(dt.leak_flow.values()) * 86400
        act = fld.active(day)
        vis = [(lk.id, lk.node) for lk in act if day <= lk.surface < day + 1 and lk.id not in visible_seen]
        bur = [(lk.id, lk.node) for lk in act if day <= lk.burst < day + 1 and lk.id not in burst_seen]
        visible_seen |= {x[0] for x in vis}
        burst_seen |= {x[0] for x in bur}
        fd = feeds(t, seed, day, dt, vis, bur, pending)
        date = day_str(day)
        inflow, press = parse_scada(fd.scada, I)
        for dma, v in inflow.get(3, {}).items():
            nf.add_flow(dma, date, v)
        meters.add(fd.meters)
        for r in fd.contacts.itertuples(index=False):
            contacts.append({"text": r.text, "day": day, "burst": r.text.startswith("No water")})

        if spec.get("oracle"):
            queue = sorted((lk for lk in act if lk.id not in fld.repaired), key=lambda lk: (day < lk.burst, -dt.leak_flow.get(lk.id, 0.0)))
            for lk in queue[: t.repair_gangs * cc["repairs_per_gang_day"]]:
                _repair(fld, ops, lk, day, t)
                ops.found_by["oracle"] += 1
            continue

        # ---- detection
        alarms: dict[str, float] = {}
        if spec["detect"] == "trend":
            for dma in dmas:
                a, over = nf.trend_alarm(dma, date)
                if a:
                    alarms[dma] = over
        else:
            if spec["detect"] == "components":
                for d8 in meters.complete_dates():
                    if d8 in evaluated:
                        continue
                    evaluated.add(d8)
                    night = meters.night(d8)
                    per = defaultdict(float)
                    for node, litres in night.items():
                        o = on.get(node)
                        if o:
                            per[o.rel["inDMA"]] += litres
                    for dma in dmas:
                        nf.components(dma, d8, per.get(dma, 0.0))
            else:
                for dma in dmas:
                    nf.allowance_excess(dma, date)
            for dma in dmas:
                a, ex = nf.component_alarm(dma)
                if a:
                    alarms[dma] = ex

        # ---- residuals for localisation
        if spec.get("rank") == "twin" and press and alarms:
            pred = {h: twin.predict(inflow[h]) for h in (3, 13)}
            res = {h: {lid: press[h][lid] - pred[h].get(lid, np.nan) - twin.offset.get(lid, 0.0) for lid in press.get(h, {}) if lid in twin.loggers}
                   for h in (3, 13)}
            for dma in alarms:
                recent_res[dma] = (recent_res[dma] + [res])[-3:]

        # ---- jobs
        jobs: list[Job] = []
        night_tests: list[str] = []
        for k, ct in enumerate(contacts):
            if spec["geocode"] == "streets":
                m = re.search(r"corner of (.+?) and (.+)$", ct["text"])
                streets = [m[1], m[2]] if m else [ct["text"].split(" on ")[-1]]
                cand = sorted({p.id for s in streets for p in on_true_streets.pipes_on_street(s)})
            else:
                cand = geocode(ct["text"], on)
            km = sum(lengths.get(p, 100) for p in cand) / 1000
            hrs = (1.0 if ct["burst"] else km / cc["survey_km_per_h"]) + cc["travel_h"]
            jobs.append(Job("burst" if ct["burst"] else "locate", f"C{k}", min(hrs, cc["hours"]), 5e5, pipes=cand, created=ct["day"]))
        for dma, flow in alarms.items():
            if spec["rank"] == "age":
                ranked = [(p, 1.0) for p in risk.age_order(on, dma)]
            elif spec["rank"] == "risk":
                ranked = rank(on, None, dma, flow, None, None)
            else:
                ranked = rank(on, twin, dma, flow, recent_res.get(dma), inflow if inflow else None)
            if spec.get("steptest"):
                st = steps.get(dma)
                if st is not None and st[1]:
                    ranked = sorted(((p, w * st[1].get(p, 0.02)) for p, w in ranked), key=lambda kv: -kv[1])
                elif (st is None or day - st[0] > 14) and len(night_tests) < t.crews:
                    if dma not in sections_cache:
                        sections_cache[dma] = plan_sections(on, twin, dma)
                    if sections_cache[dma]:
                        night_tests.append(dma)        # tonight, by the same technicians on overtime
            skip = {p for p, d0 in surveyed.items() if day - d0 < 14}
            jobs += survey_jobs(dma, ranked, lengths, max(flow, 0.1), day, skip)

        # ---- execute the plan
        todays = plan(jobs, t.crews, spec["dispatch"])
        if hook is not None:
            hook({"day": day, "date": date, "alarms": dict(alarms), "nightflow": nf, "plan": todays, "night_tests": list(night_tests), "on": on,
                  "known": dict(known), "running": [lk for lk in fld.active(day) if lk.id not in fld.repaired], "truth": t})
        for j in todays:
            rng = np.random.default_rng([seed, day, zlib.crc32(j.ref.encode())])
            if j.kind in ("locate", "burst"):
                k = int(j.ref[1:])
                ct = contacts[k]
                hit = None
                for pid in j.pipes:
                    cand = leak_by_pipe_id(pid)
                    vis = [lk for lk in cand if (lk.surface <= day + 1 or lk.burst <= day + 1)]
                    if vis and rng.random() < 0.95:
                        hit = vis[0]
                        break
                ops.locate_h += j.hours
                if hit:
                    known[hit.id] = true_pipe_id[hit.pipe]
                    ops.found_by["burst" if ct["burst"] else "report"] += 1
                    contacts[k] = {**ct, "done": True}
            else:
                found_any = False
                for pid in j.pipes:
                    surveyed[pid] = day
                    for lk in leak_by_pipe_id(pid):
                        if rng.random() < cc["find_probability"]:
                            known[lk.id] = pid
                            ops.found_day[lk.id] = day
                            ops.found_by["survey"] += 1
                            found_any = True
                ops.survey_h += j.hours
                if not found_any:
                    ops.dry_survey_h += j.hours
        # night step tests planned on the twin; the result steers tomorrow's survey
        for dma in night_tests:
            secs = sections_cache[dma]
            rng = np.random.default_rng([seed, day, zlib.crc32(dma.encode())])
            drops, expected = _step_test(t, fld, dt, secs, on, meters, rng)
            share = infer(secs, drops, expected)
            weights = {}
            for sec, wgt in zip(secs, share, strict=True):
                for pid in sec["pipes"]:
                    weights[pid] = max(weights.get(pid, 0.0), wgt)
            steps[dma] = (day, weights)
            ops.step_h += cc["travel_h"] + 0.06 * sum(len(x["closures"]) for x in secs)
            ops.step_tests += 1
        # repair gangs: bursts first, then in the order leaks were located
        burst_first = sorted(known, key=lambda lid: (day < next(x for x in t.leaks if x.id == lid).burst, list(known).index(lid)))
        for lid in burst_first[: t.repair_gangs * cc["repairs_per_gang_day"]]:
            lk = next(x for x in t.leaks if x.id == lid)
            _repair(fld, ops, lk, day, t)
            known.pop(lid)
            pipe_obj = on.get(true_pipe_id[lk.pipe])
            if pipe_obj is not None and pipe_obj.rel.get("inDMA") in steps:
                steps.pop(pipe_obj.rel["inDMA"])      # the step-test picture is out of date once a leak there is fixed
        contacts = [ct if not ct.get("done") else {**ct, "text": "", "burst": False} for ct in contacts]
        contacts = [ct for ct in contacts if ct["text"]]
        log.append({"day": day, "alarms": sorted(alarms), "known": len(known), "running": len([x for x in fld.active(day) if x.id not in fld.repaired])})

    return _metrics(name, prep, fld, ops, log)


def _step_test(t: Truth, fld: Field, dt, secs: list[dict], on: Ontology, meters: MeterStore, rng) -> tuple[list[float], list[float]]:
    """Truth: what the inlet meter shows as each section is shut (its consumption plus its leaks). Platform: the
    section's expected night use from the latest complete meter readings, scaled to all its properties."""
    node_idx = {f"J{i + 1:04d}": i for i in range(t.n)}
    leak_at = defaultdict(float)
    for lid, q in dt.leak_flow.items():
        lk = next(x for x in t.leaks if x.id == lid)
        if lk.id not in fld.repaired:
            leak_at[lk.node] += q
    dates = meters.complete_dates()
    night = meters.night(dates[-1]) if dates else {}
    drops, expected = [], []
    for sec in secs:
        idx = [node_idx[j] for j in sec["junctions"]]
        true_ls = (dt.demand_night[idx].sum() + sum(leak_at[i] for i in idx)) * 1000 + rng.normal(0, 0.1)
        drops.append(float(true_ls))
        exp_ls = 0.0
        for j in sec["junctions"]:
            o = on.get(j)
            m, pr = o.attrs["metered_properties"], o.attrs["properties"]
            if m > 0 and j in night:
                exp_ls += night[j] / 3600 * pr / m
            else:
                exp_ls += pr * load("platform")["demand"]["night_allowance_l_per_property_h"] / 3600
        expected.append(exp_ls)
    return drops, expected


def _repair(fld: Field, ops: Ops, lk, day: int, t: Truth) -> None:
    if lk.id in fld.repaired:
        return
    fld.repaired[lk.id] = day + 0.5
    ops.repairs += 1
    if day >= lk.burst:
        ops.bursts += 1
        cust = np.random.default_rng([int(lk.id[2:])]).uniform(*load("world")["leaks"]["customers_per_burst"])
        ops.interruption_ch += cust * (load("platform")["crews"]["burst_repair_h"] + max(0.0, day + 0.5 - lk.burst) * 24)


def _metrics(name: str, prep: Prepared, fld: Field, ops: Ops, log: list) -> dict:
    t = prep.truth
    days = load("world")["days"]
    e = load("platform")["economics"]
    window = [lk for lk in t.leaks if lk.start < days]
    rep = [lk for lk in window if lk.id in fld.repaired]
    run_days = [min(fld.repaired.get(lk.id, days), days) - max(lk.start, 0.0) for lk in window]
    bursts_happened = sum(1 for lk in window if lk.burst < min(fld.repaired.get(lk.id, days), days))
    crew_h = ops.survey_h + ops.locate_h + ops.step_h
    water_ml = ops.water_m3 / 1000
    return {"design": name, "leaks": len(window), "repaired": len(rep), "preexisting": sum(lk.preexisting for lk in window),
            "preexisting_repaired": sum(lk.preexisting for lk in rep), "water_ml": water_ml, "mean_running_days": float(np.mean(run_days)),
            "median_days_to_repair": float(np.median([fld.repaired[lk.id] - max(lk.start, 0.0) for lk in rep])) if rep else None,
            "bursts": bursts_happened, "interruption_customer_h": ops.interruption_ch, "survey_h": ops.survey_h, "dry_survey_h": ops.dry_survey_h,
            "locate_h": ops.locate_h, "step_h": ops.step_h, "step_tests": ops.step_tests, "crew_h": crew_h, "found_by": dict(ops.found_by),
            "cost_gbp": water_ml * e["water_gbp_per_ml"] + (crew_h + 0.5 * ops.step_h) * e["crew_gbp_per_h"] + ops.interruption_ch * e["interruption_gbp_per_customer_h"],
            "log": log, "found_day": ops.found_day, "repaired_day": dict(fld.repaired)}
