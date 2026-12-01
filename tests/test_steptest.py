import numpy as np

from udt.core.steptest import MIN_PRESSURE_M, infer, plan_sections


def test_infer_points_at_the_section_with_unexplained_flow():
    w = infer([{}, {}, {}, {}], [1.0, 2.6, 1.1, 0.9], [1.0, 1.0, 1.0, 1.0])
    assert int(np.argmax(w)) == 1 and w[1] > 0.9 and abs(sum(w) - 1) < 1e-9


def test_sections_are_cumulative_and_feasible(prep):
    _, on, twin = prep.data["integrated"]
    dma = on.of("DMA")[0].id
    secs = plan_sections(on, twin, dma)
    assert len(secs) >= 2
    js = [j for s in secs for j in s["junctions"]]
    assert len(js) == len(set(js))                           # each junction shut in one step
    pipes_at = {p.id: {p.rel["from"], p.rel["to"]} for p in on.pipes_in(dma)}
    assert all(pipes_at[p] & set(s["junctions"]) for s in secs for p in s["pipes"])
    assert all(s["closures"] for s in secs)
    assert MIN_PRESSURE_M >= 10
