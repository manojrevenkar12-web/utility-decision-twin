"""The platform (core) never sees the simulated world or the lab; the lock check runs on the standard library alone."""

import ast
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "udt"


def _imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
    return out


def test_core_does_not_import_world_or_lab():
    for f in (SRC / "core").glob("*.py"):
        bad = {m for m in _imports(f) if m.startswith(("udt.world", "udt.lab"))}
        assert not bad, f"{f.name} imports {bad}"


def test_lock_is_stdlib_only():
    std = set(sys.stdlib_module_names) | {"__future__"}
    mods = {m.split(".")[0] for m in _imports(SRC / "lab" / "lock.py")}
    assert mods <= std, mods - std
