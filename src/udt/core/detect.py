"""Leak detection per DMA from night flow.

- Trend (status quo): night flow against its own recent minimum. Blind to leaks that were already running when the
  minimum was set, and slow for small ones.
- Components: night flow minus metered night use (scaled up to all properties) minus background leakage. What is left
  is leakage that should not be there, whenever it started. Needs complete meter data, so it lags by the feed delay.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from udt.paths import load


class NightFlow:
    def __init__(self, dmas: dict[str, dict]):
        """dmas: code -> {properties, metered, km}"""
        self.dmas = dmas
        self.mnf: dict[str, dict[str, float]] = defaultdict(dict)       # dma -> date -> l/s at 03:00
        self.excess: dict[str, dict[str, float]] = defaultdict(dict)    # dma -> date -> l/s
        self.c = load("platform")

    def add_flow(self, dma: str, date: str, night_ls: float) -> None:
        self.mnf[dma][date] = night_ls

    def trend_alarm(self, dma: str, date: str) -> tuple[bool, float]:
        c = self.c["detection"]
        hist = [v for d, v in sorted(self.mnf[dma].items()) if d < date][-28:]
        now = self.mnf[dma].get(date)
        if now is None or len(hist) < 3:
            return False, 0.0
        base = min(hist)
        over = now - base
        return bool(now > base * c["trend_ratio"] and over > c["trend_floor_ls"]), float(max(over, 0.0))

    def components(self, dma: str, date: str, metered_night_l: float) -> float | None:
        """Excess night flow for a date whose meter data is complete."""
        d = self.dmas[dma]
        if date not in self.mnf[dma] or d["metered"] <= 0:
            return None
        legit = metered_night_l / 3600 * d["properties"] / d["metered"]          # l/s
        background = self.c["demand"]["background_l_per_km_h"] * d["km"] / 3600
        ex = self.mnf[dma][date] - legit - background
        self.excess[dma][date] = ex
        return ex

    def allowance_excess(self, dma: str, date: str) -> float | None:
        """Without meters: a fixed per-property night allowance instead of measured use."""
        d = self.dmas[dma]
        if date not in self.mnf[dma]:
            return None
        legit = self.c["demand"]["night_allowance_l_per_property_h"] * d["properties"] / 3600
        background = self.c["demand"]["background_l_per_km_h"] * d["km"] / 3600
        ex = self.mnf[dma][date] - legit - background
        self.excess[dma][date] = ex
        return ex

    def component_alarm(self, dma: str) -> tuple[bool, float]:
        c = self.c["detection"]
        last = [v for _, v in sorted(self.excess[dma].items())][-3:]
        n = sum(v > c["excess_ls"] for v in last)
        return n >= min(c["confirm_nights"], len(last)) and len(last) > 0, float(np.median(last)) if last else 0.0
