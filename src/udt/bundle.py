"""Air-gapped install bundle: everything a site without internet access needs to run the engine, with a sha256 manifest
that the site verifies before installing (and again at start-up, from the container entrypoint).

Contents: the Python wheel (built here when `build` is installed, otherwise the source tree), pinned requirements, the
settings, the snapshot, the Helm chart and the list of container images to mirror into the site registry.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from udt.paths import ROOT

IMAGES = ["udt-engine:0.1.0", "udt-operator-api:0.1.0", "udt-ui:0.1.0"]


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(out: str = "dist/airgap") -> str:
    o = (ROOT / out).resolve()
    if o.exists():
        shutil.rmtree(o)
    (o / "python").mkdir(parents=True)
    try:
        subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", str(o / "python"), str(ROOT)], check=True, capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        shutil.copytree(ROOT / "src", o / "python" / "src")
        shutil.copy(ROOT / "pyproject.toml", o / "python" / "pyproject.toml")
    shutil.copytree(ROOT / "config", o / "config")
    shutil.copytree(ROOT / "deploy" / "helm", o / "helm")
    (o / "data").mkdir()
    shutil.copy(ROOT / "reports" / "snapshot.json", o / "data" / "snapshot.json")
    (o / "images.txt").write_text("\n".join(IMAGES) + "\n")
    shutil.copy(ROOT / "deploy" / "airgap" / "verify.sh", o / "verify.sh")
    (o / "bundle.json").write_text(json.dumps({"images": IMAGES, "outbound_network": "none required"}, indent=1) + "\n")
    files = sorted(p for p in o.rglob("*") if p.is_file() and p.name != "MANIFEST.sha256")
    lines = [f"{_sha(p)}  {p.relative_to(o).as_posix()}" for p in files]
    (o / "MANIFEST.sha256").write_text("\n".join(lines) + "\n")
    return str(o)
