from udt.core.detect import NightFlow
from udt.paths import load


def test_components_recover_an_injected_leak():
    c = load("platform")["demand"]
    dmas = {"DMA-A": {"properties": 1000, "metered": 500, "km": 12.0}}
    nf = NightFlow(dmas)
    metered_l = 500 * 2.0                       # 2 l/h per metered property at night
    legit = metered_l / 3600 * 2
    bg = c["background_l_per_km_h"] * 12 / 3600
    for k, d in enumerate(["2026-03-01", "2026-03-02", "2026-03-03"]):
        leak = 0.0 if k == 0 else 1.2
        nf.add_flow("DMA-A", d, legit + bg + leak)
        ex = nf.components("DMA-A", d, metered_l)
        assert abs(ex - leak) < 1e-9
    alarm, ex = nf.component_alarm("DMA-A")
    assert alarm and abs(ex - 1.2) < 1e-9


def test_trend_alarm_is_blind_to_a_leak_that_was_already_running():
    nf = NightFlow({"DMA-A": {"properties": 1000, "metered": 500, "km": 12.0}})
    for k in range(10):
        nf.add_flow("DMA-A", f"2026-03-{k + 1:02d}", 3.0 + 1.5)    # leak of 1.5 l/s present from the start
    assert nf.trend_alarm("DMA-A", "2026-03-10")[0] is False
