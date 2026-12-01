"""Steady-state hydraulics of a water distribution network (gradient method, Todini & Pilati 1988).

Shared physics: the simulated utility uses it to produce the truth, and the platform's twin uses it to model what it
believes the network is. They differ in what they feed it (true pipes, demands and leaks versus integrated records,
estimated demands and hypotheses), never in the equations.

Units: flow m3/s, head and pressure m, length and diameter m. Head loss is Hazen-Williams; leaks are pressure-dependent
emitters, q = K * sqrt(pressure).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import spsolve

HW_EXP = 1.852


def hw_resistance(length: np.ndarray, diameter: np.ndarray, c: np.ndarray) -> np.ndarray:
    return 10.67 * length / (c ** HW_EXP * diameter ** 4.871)


@dataclass
class Network:
    """Junctions 0..n-1 are unknown-head nodes; sources have fixed head."""
    n: int
    elevation: np.ndarray          # [n]
    start: np.ndarray              # [m] node index; sources are encoded as -1 - source index
    end: np.ndarray                # [m]
    r: np.ndarray                  # [m] Hazen-Williams resistance
    source_head: np.ndarray        # [s]

    def matrices(self):
        m = len(self.start)
        rows, cols, vals, rs, cs, vs = [], [], [], [], [], []
        for k in range(m):
            for node, sign in ((self.start[k], -1.0), (self.end[k], 1.0)):
                if node >= 0:
                    rows.append(k); cols.append(node); vals.append(sign)       # noqa: E702
                else:
                    rs.append(k); cs.append(-1 - node); vs.append(sign)        # noqa: E702
        A12 = csr_matrix((vals, (rows, cols)), shape=(m, self.n))
        A10 = csr_matrix((vs, (rs, cs)), shape=(m, len(self.source_head)))
        return A12, A10


@dataclass
class Solution:
    head: np.ndarray
    flow: np.ndarray
    pressure: np.ndarray
    leak_flow: np.ndarray
    iterations: int
    converged: bool


def solve(net: Network, demand: np.ndarray, emitter_k: np.ndarray | None = None, tol: float = 1e-6, max_iter: int = 60,
          q0: np.ndarray | None = None, _cache: dict | None = None) -> Solution:
    """demand [n] m3/s consumed at each junction; emitter_k [n] leak coefficients (m3/s per sqrt(m))."""
    if _cache is not None and "A" in _cache:
        A12, A10 = _cache["A"]
    else:
        A12, A10 = net.matrices()
        if _cache is not None:
            _cache["A"] = (A12, A10)
    A21 = A12.T.tocsr()
    m = len(net.start)
    ek = np.zeros(net.n) if emitter_k is None else emitter_k
    Q = np.full(m, 1e-3) if q0 is None else q0.copy()
    H0 = A10 @ net.source_head
    H = np.full(net.n, float(net.source_head.mean()))
    leak = np.zeros(net.n)
    converged = False
    it = 0
    for _ in range(max_iter):
        it += 1
        p = np.maximum(H - net.elevation, 0.0)
        leak = ek * np.sqrt(p)
        # leak emitter linearised as a pressure-dependent demand: dq/dH = K / (2 sqrt(p))
        dleak = np.where(p > 1e-3, ek / (2 * np.sqrt(np.maximum(p, 1e-3))), 0.0)
        aq = np.maximum(np.abs(Q), 1e-7)
        g = net.r * aq ** (HW_EXP - 1)                       # A11 diagonal: h_f = g * Q
        Dinv = 1.0 / (HW_EXP * g)
        F = g * Q + A12 @ H + H0                             # energy residual per pipe
        Gres = A21 @ Q - (demand + leak)                     # continuity residual per node
        # Newton step on [Q, H]: N dQ + A12 dH = -F ; A21 dQ - diag(dleak) dH = -Gres
        S = (A21 @ diags(Dinv) @ A12 + diags(dleak)).tocsc()
        rhs = Gres - A21 @ (Dinv * F)
        dH = spsolve(S, rhs)
        dQ = -Dinv * (F + A12 @ dH)
        H = H + dH
        Q = Q + dQ
        if np.max(np.abs(dQ)) < tol and np.max(np.abs(dH)) < 1e-4:
            converged = True
            break
    p = H - net.elevation
    leak = ek * np.sqrt(np.maximum(p, 0.0))
    return Solution(H, Q, p, leak, it, converged)


def sensitivity(net: Network, demand: np.ndarray, emitter_k: np.ndarray | None, rows: list[int], sol: Solution | None = None) -> np.ndarray:
    """dH[rows] / d demand[j] at the operating point: how much each observed node's head drops per m3/s taken at j.

    From the Newton system at convergence, dH = -S^-1 e_j dq with S = A21 D^-1 A12 (+ emitter terms); S is symmetric,
    so one solve per observed node gives a full row.
    """
    sol = sol or solve(net, demand, emitter_k)
    A12, _ = net.matrices()
    A21 = A12.T.tocsr()
    aq = np.maximum(np.abs(sol.flow), 1e-7)
    g = net.r * aq ** (HW_EXP - 1)
    p = np.maximum(sol.pressure, 1e-3)
    ek = np.zeros(net.n) if emitter_k is None else emitter_k
    S = (A21 @ diags(1.0 / (HW_EXP * g)) @ A12 + diags(ek / (2 * np.sqrt(p)))).tocsc()
    from scipy.sparse.linalg import splu

    lu = splu(S)
    out = np.zeros((len(rows), net.n))
    for i, r in enumerate(rows):
        e = np.zeros(net.n)
        e[r] = 1.0
        out[i] = -lu.solve(e)
    return out
