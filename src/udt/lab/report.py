"""Aggregate runs into a report and render the README dashboard from it. Reports are generated, never edited."""

from __future__ import annotations

import json
import re
from collections import defaultdict

import numpy as np

from udt.lab.run import DESIGNS
from udt.paths import REPORTS, ROOT

KEEP = ("water_ml", "mean_running_days", "median_days_to_repair", "bursts", "interruption_customer_h", "survey_h", "dry_survey_h", "locate_h",
        "step_h", "step_tests", "crew_h", "cost_gbp", "leaks", "repaired", "preexisting", "preexisting_repaired", "found_by")


def _paired_ci(a: np.ndarray, b: np.ndarray, n: int = 4000, seed: int = 0) -> tuple[float, float, float]:
    """Saving of b against a in percent of a's total, with a 95% bootstrap interval over utilities."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), (n, len(a)))
    boot = 100 * (1 - b[idx].sum(1) / a[idx].sum(1))
    return float(100 * (1 - b.sum() / a.sum())), float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))


def summarize(raw: dict) -> dict:
    by = defaultdict(list)
    for u in raw["utilities"]:
        for r in u["runs"]:
            by[r["design"]].append(r)
    for rs in by.values():
        rs.sort(key=lambda r: r["seed"])
    sq = np.array([r["water_ml"] for r in by["STATUS_QUO"]])
    an = np.array([r["water_ml"] for r in by["ANALYTICS"]])
    designs = {}
    for d in DESIGNS:
        rs = by[d]
        w = np.array([r["water_ml"] for r in rs])
        mid, lo, hi = _paired_ci(sq, w)
        found = defaultdict(int)
        for r in rs:
            for k, v in r["found_by"].items():
                found[k] += v
        designs[d] = {
            "label": DESIGNS[d]["label"], "water_ml": round(float(w.sum()), 1), "saving_vs_status_quo_pct": round(mid, 1),
            "saving_ci95": [round(lo, 1), round(hi, 1)], "wins_vs_status_quo": int((w < sq).sum()),
            "mean_running_days": round(float(np.mean([r["mean_running_days"] for r in rs])), 1),
            "bursts": int(sum(r["bursts"] for r in rs)), "interruption_customer_h": round(float(sum(r["interruption_customer_h"] for r in rs))),
            "crew_h": round(float(sum(r["crew_h"] for r in rs))),
            "dry_survey_share": round(float(sum(r["dry_survey_h"] for r in rs) / max(sum(r["survey_h"] for r in rs), 1e-9)), 3),
            "step_tests": int(sum(r["step_tests"] for r in rs)), "cost_gbp_k": round(float(sum(r["cost_gbp"] for r in rs)) / 1000),
            "repaired": int(sum(r["repaired"] for r in rs)), "leaks": int(sum(r["leaks"] for r in rs)),
            "preexisting_repaired": int(sum(r["preexisting_repaired"] for r in rs)), "preexisting": int(sum(r["preexisting"] for r in rs)),
            "found_by": dict(found)}
    tw = np.array([r["water_ml"] for r in by["TWIN"]])
    mid, lo, hi = _paired_ci(an, tw)
    iq = [u["integration"] for u in raw["utilities"]]
    integ = {k: (round(float(sum(x[k] for x in iq)), 1) if not isinstance(iq[0][k], bool) else all(x[k] for x in iq)) for k in iq[0]}
    net = [u["network"] for u in raw["utilities"]]
    return {"split": raw["split"], "seeds": raw["seeds"], "utilities": len(raw["utilities"]), "designs": designs,
            "twin_vs_analytics": {"saving_pct": round(mid, 1), "ci95": [round(lo, 1), round(hi, 1)],
                                  "wins": int((tw < an).sum())},
            "integration": integ,
            "network": {"km": round(sum(n["km"] for n in net), 1), "pipes": sum(n["pipes"] for n in net), "dmas": sum(n["dmas"] for n in net),
                        "properties": sum(n["properties"] for n in net), "detection_crews": sorted({n["crews"] for n in net})},
            "per_utility": [{"seed": u["seed"], **{d: round(next(r["water_ml"] for r in u["runs"] if r["design"] == d), 2) for d in DESIGNS}}
                            for u in raw["utilities"]]}


def write(split: str, summary: dict, name: str | None = None) -> str:
    path = REPORTS / f"{name or split}.json"
    path.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return str(path)


def load_report(name: str) -> dict | None:
    p = REPORTS / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


# ---------------------------------------------------------------- README
def _table(rep: dict) -> str:
    rows = ["| Design | What it is | Water lost (ML) | vs today | 95% CI | Wins | Leak running (days) | Bursts | Crew h | Dry survey | Cost (£k) |",
            "|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|"]
    for d in DESIGNS:
        x = rep["designs"][d]
        name = f"**{d}**" if d == "TWIN" else d
        sv = x["saving_vs_status_quo_pct"]
        vs = "–" if d == "STATUS_QUO" else (f"−{sv:.1f}%" if sv >= 0 else f"+{-sv:.1f}%")
        ci = "–" if d == "STATUS_QUO" else f"{x['saving_ci95'][0]:.0f} to {x['saving_ci95'][1]:.0f}% saved"
        wins = "–" if d == "STATUS_QUO" else f"{x['wins_vs_status_quo']}/{rep['utilities']}"
        rows.append(f"| {name} | {x['label']} | {x['water_ml']:.1f} | {vs} | {ci} | {wins} | {x['mean_running_days']:.1f} | {x['bursts']} | "
                    f"{x['crew_h']:,} | {100 * x['dry_survey_share']:.0f}% | {x['cost_gbp_k']:,} |")
    return "\n".join(rows)


def _ta_value(ta: dict) -> str:
    if ta["ci95"][0] <= 0 <= ta["ci95"][1]:
        return "no clear difference"
    return f"−{ta['saving_pct']:.0f}%" if ta["saving_pct"] > 0 else f"+{-ta['saving_pct']:.0f}%"


def _headline(dev: dict, held: dict | None, ag: dict | None) -> str:
    r = held or dev
    which = "held-out" if held else "dev"
    t, sq, an = r["designs"]["TWIN"], r["designs"]["STATUS_QUO"], r["designs"]["ANALYTICS"]
    iq = r["integration"]
    tiles = [
        ("Water lost vs today", f"−{t['saving_vs_status_quo_pct']:.0f}%", f"{which}: {t['water_ml']:.0f} vs {sq['water_ml']:.0f} ML, {r['utilities']} utilities"),
        ("vs analytics add-on", _ta_value(r["twin_vs_analytics"]), f"95% CI {r['twin_vs_analytics']['ci95'][0]:.0f} to {r['twin_vs_analytics']['ci95'][1]:.0f}% saved"),
        ("Leak running time", f"{t['mean_running_days']:.1f} d", f"today {sq['mean_running_days']:.1f} d, analytics {an['mean_running_days']:.1f} d"),
        ("Duplicate pipes merged", f"{iq['duplicates_correct']:.0f}/{iq['duplicates_true']:.0f}", "old asset IDs resolved to current ones"),
        ("Loggers matched", f"{iq['loggers_matched']:.0f}/{iq['loggers']:.0f}", f"raw exports: {iq['loggers_matched_raw']:.0f}"),
    ]
    if ag:
        ff = ag["free_form"]
        tiles.append(("Agent wrong answers", f"{ag['templated']['wrong_answers'] + ff['wrong_answers']}",
                      f"of {ag['templated']['questions'] + ff['questions']} questions; unknown wordings are refused"))
    head = "| " + " | ".join(x[0] for x in tiles) + " |\n|" + "---|" * len(tiles) + "\n| " + " | ".join(f"**{x[1]}**" for x in tiles) + " |\n| " + \
        " | ".join(x[2] for x in tiles) + " |"
    return head


def _vs(a: float, b: float) -> str:
    """'x% less' or 'x% more' water for a against b."""
    d = 100 * (a / b - 1)
    return f"{abs(d):.0f}% {'more' if d > 0 else 'less'}"


def _reading(r: dict) -> str:
    d = r["designs"]
    t, an, sq = d["TWIN"], d["ANALYTICS"], d["STATUS_QUO"]
    ta = r["twin_vs_analytics"]
    same = ta["ci95"][0] <= 0 <= ta["ci95"][1]
    lines = [
        f"- Against today's practice the platform lost {_vs(t['water_ml'], sq['water_ml'])} water ({t['water_ml']:.0f} vs {sq['water_ml']:.0f} ML), "
        f"and leaks ran {t['mean_running_days']:.1f} instead of {sq['mean_running_days']:.1f} days.",
        f"- Against the analytics add-on the difference was {ta['saving_pct']:+.1f}% (95% CI {ta['ci95'][0]} to {ta['ci95'][1]}%, better on {ta['wins']} of "
        f"{r['utilities']}): {'not distinguishable from zero' if same else 'a real difference'}. The platform cost £{t['cost_gbp_k']:,}k against "
        f"£{an['cost_gbp_k']:,}k, with {t['crew_h']:,} crew hours against {an['crew_h']:,}.",
        f"- Night step tests: without them (A2) {d['A2']['water_ml']:.0f} ML against {t['water_ml']:.0f} ML with them, so they "
        f"{'did not pay' if d['A2']['water_ml'] <= t['water_ml'] else 'paid'} here. The MILP against a greedy plan (A3): {d['A3']['water_ml']:.0f} ML.",
        f"- Integration: the same platform built from the raw exports (A1) lost {_vs(d['A1']['water_ml'], t['water_ml'])} water than with integration.",
    ]
    return "What the held-out run says:\n\n" + "\n".join(lines)


def render_readme(dev: dict, held: dict | None, ag: dict | None, lock_ok: bool | None) -> None:
    p = ROOT / "README.md"
    s = p.read_text()
    head = _headline(dev, held, ag)
    parts = [f"### Dev split ({dev['utilities']} utilities, seeds {dev['seeds'][0]}–{dev['seeds'][-1]}; tuned here)\n\n{_table(dev)}"]
    if held:
        state = "lock verified" if lock_ok else "LOCK MISMATCH"
        parts.append(f"### Held-out split ({held['utilities']} utilities, seeds {held['seeds'][0]}–{held['seeds'][-1]}; larger networks, more old town, "
                     f"two detection crews, bar-unit loggers; run once, {state})\n\n{_table(held)}")
        parts.append(_reading(held))
        iq = held["integration"]
        parts.append(f"Integration on held-out: {iq['duplicates_correct']:.0f}/{iq['duplicates_true']:.0f} duplicate pipes merged, "
                     f"{iq['imperial_pipes']:.0f} pipes in inches converted, flow units fixed: {iq['flow_units_fixed']}, pressure units fixed: "
                     f"{iq['pressure_units_fixed']}, {iq['loggers_matched']:.0f}/{iq['loggers']:.0f} loggers matched (raw: {iq['loggers_matched_raw']:.0f}), "
                     f"{iq['work_orders_attached']:.0f}/{iq['work_orders']:.0f} work orders attached to a pipe (raw: {iq['work_orders_attached_raw']:.0f}).")
    if ag:
        rows = ["| Question set | Questions | Tool and arguments right | Answer equals the model | Citations exist | Refused | Wrong answers |",
                "|---|---:|---:|---:|---:|---:|---:|"]
        for name, x in (("Templated wordings (values drawn from the model)", ag["templated"]), ("Free-form wordings (hand-written)", ag["free_form"])):
            rows.append(f"| {name} | {x['questions']} | {x['args_correct']} | {x['answer_correct']} | {x['cites_valid']} | {x['refused']} | {x['wrong_answers']} |")
        parts.append("### Operator agent (deterministic router, no LLM)\n\n" + "\n".join(rows))
    s = re.sub(r"(<!-- headline:start -->).*?(<!-- headline:end -->)", lambda m: f"{m[1]}\n{head}\n{m[2]}", s, flags=re.S)
    s = re.sub(r"(<!-- results:start -->).*?(<!-- results:end -->)", lambda m: f"{m[1]}\n" + "\n\n".join(parts) + f"\n{m[2]}", s, flags=re.S)
    p.write_text(s)
