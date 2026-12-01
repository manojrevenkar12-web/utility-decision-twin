from __future__ import annotations

import os
from functools import cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(os.environ.get("UDT_CONFIG", ROOT / "config"))      # set in containers, where the package lives in site-packages
REPORTS = Path(os.environ.get("UDT_REPORTS", ROOT / "reports"))


@cache
def load(name: str) -> dict:
    return yaml.safe_load((CONFIG / f"{name}.yaml").read_text())
