import numpy as np

from udt.hydraulics import Network, hw_resistance, sensitivity, solve


def _net():
    # source -> 0 -> 1 -> 2 -> 0 (a loop), plus 1 -> 3
    start = np.array([-1, 0, 1, 2, 1])
    end = np.array([0, 1, 2, 0, 3])
    L = np.array([500.0, 300, 400, 350, 250])
    D = np.array([0.3, 0.2, 0.15, 0.15, 0.1])
    return Network(4, np.array([10.0, 12, 8, 15]), start, end, hw_resistance(L, D, np.full(5, 110.0)), np.array([80.0]))


def test_mass_and_energy_balance():
    net = _net()
    demand = np.array([0.004, 0.006, 0.003, 0.002])
    ek = np.array([0.0, 0.0, 2e-4, 0.0])
    s = solve(net, demand, ek)
    assert s.converged
    A12, A10 = net.matrices()
    assert np.allclose(A12.T @ s.flow, demand + s.leak_flow, atol=1e-8)
    hf = net.r * np.abs(s.flow) ** 0.852 * s.flow
    assert np.allclose(hf + A12 @ s.head + A10 @ net.source_head, 0, atol=1e-5)
    assert s.leak_flow[2] > 0 and np.isclose(s.leak_flow[2], 2e-4 * np.sqrt(s.pressure[2]))


def test_sensitivity_matches_finite_difference():
    net = _net()
    demand = np.array([0.004, 0.006, 0.003, 0.002])
    S = sensitivity(net, demand, None, [0, 3])
    base = solve(net, demand)
    for j in range(4):
        d = demand.copy()
        d[j] += 1e-5
        fd = (solve(net, d).head[[0, 3]] - base.head[[0, 3]]) / 1e-5
        assert np.allclose(S[:, j], fd, rtol=2e-2, atol=1e-3)
    assert (S <= 0).all()
