"""Integration against the hidden truth of the exports."""


def test_integration_recovers_truth(prep):
    q = prep.integration_quality
    assert q["duplicates_found"] == q["duplicates_true"] == q["duplicates_correct"] > 0
    assert q["flow_units_fixed"] and q["pressure_units_fixed"]
    assert q["loggers_matched"] == q["loggers"] > q["loggers_matched_raw"]
    assert q["work_orders_attached"] > q["work_orders_attached_raw"]


def test_imperial_diameters_carry_lineage(prep):
    I, on, _ = prep.data["integrated"]
    et = prep.exports.truth
    for pid in list(et.imperial_pipes)[:10]:
        if pid not in on.objs:
            continue
        lin = on.get(pid).lineage["diameter"]
        assert lin.source == "gis_pipes" and "inches" in lin.rule
        assert abs(on.get(pid).attrs["diameter_m"] - float(lin.original) * 0.0254) < 1e-9


def test_raw_model_keeps_old_ids(prep):
    I_raw = prep.data["raw"][0]
    assert I_raw.pipes["id"].str.startswith("OLD-").any()
    assert not prep.data["integrated"][0].pipes["id"].str.startswith("OLD-").any()
