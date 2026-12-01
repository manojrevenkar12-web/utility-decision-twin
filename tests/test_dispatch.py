import numpy as np

from udt.core.dispatch import Job, crew_hours, plan


def _jobs(seed=0):
    rng = np.random.default_rng(seed)
    jobs = [Job("burst", "C0", 2.0, 5e5)]
    for d in ("DMA-A", "DMA-B", "DMA-C"):
        for k in range(4):
            jobs.append(Job("survey", f"{d}#{k}", float(rng.uniform(1, 5)), float(rng.uniform(10, 400)), d, [], k))
    return jobs


def test_milp_beats_or_matches_greedy_and_respects_constraints():
    for seed in range(20):
        jobs = _jobs(seed)
        H = crew_hours(2)
        m, g = plan(jobs, 2, "milp"), plan(jobs, 2, "greedy")
        assert jobs[0] in m and jobs[0] in g                  # bursts always go
        for sel in (m, g):
            rest = [j for j in sel if j.kind != "burst"]
            assert sum(j.hours for j in rest) <= H - 2.0 + 1e-9
            taken = {(j.dma, j.order) for j in rest}
            assert all(j.order == 0 or (j.dma, j.order - 1) in taken for j in rest)
        assert sum(j.value_m3 for j in m) >= sum(j.value_m3 for j in g) - 1e-6


def test_fifo_takes_oldest_first():
    jobs = [Job("survey", "DMA-A#0", 6.0, 1.0, "DMA-A", [], 0, created=0), Job("survey", "DMA-B#0", 6.0, 999.0, "DMA-B", [], 0, created=3)]
    assert [j.ref for j in plan(jobs, 1, "fifo")] == ["DMA-A#0"]
