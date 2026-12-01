import numpy as np

from udt.lab.report import _paired_ci, summarize
from udt.lab.run import DESIGNS, run_design
from udt.world.utility import build


def test_world_is_deterministic():
    a, b = build("dev", 3), build("dev", 3)
    assert np.array_equal(a.xy, b.xy) and [lk.start for lk in a.leaks] == [lk.start for lk in b.leaks]


class Stop(Exception):
    pass


def test_design_runs_are_deterministic(prep):
    def first_days(design):
        seen = []

        def hook(s):
            seen.append((s["day"], sorted(s["alarms"]), [j.ref for j in s["plan"]]))
            if s["day"] == 6:
                raise Stop

        try:
            run_design(prep, design, 1, hook=hook)
        except Stop:
            pass
        return seen

    assert first_days("TWIN") == first_days("TWIN")


def test_paired_ci_brackets_the_estimate():
    a = np.array([10.0, 12, 9, 11, 14])
    mid, lo, hi = _paired_ci(a, a * 0.6)
    assert abs(mid - 40) < 1e-9 and lo <= mid <= hi


def test_summarize_shape():
    runs = []
    for d in DESIGNS:
        runs.append({"design": d, "seed": 1, "water_ml": 5.0 if d == "TWIN" else 10.0, "found_by": {"survey": 1}, "mean_running_days": 3.0,
                     "bursts": 1, "interruption_customer_h": 2.0, "crew_h": 10.0, "dry_survey_h": 1.0, "survey_h": 4.0, "step_tests": 0,
                     "cost_gbp": 1000.0, "repaired": 2, "leaks": 3, "preexisting_repaired": 1, "preexisting": 1})
    u = {"seed": 1, "runs": runs, "integration": {"duplicates_true": 2, "flow_units_fixed": True}, "network": {"km": 1, "pipes": 2, "dmas": 1, "properties": 3, "crews": 1}}
    s = summarize({"split": "dev", "seeds": [1], "utilities": [u]})
    assert s["designs"]["TWIN"]["saving_vs_status_quo_pct"] == 50.0 and s["integration"]["flow_units_fixed"] is True
