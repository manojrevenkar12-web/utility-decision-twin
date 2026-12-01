"""udt: run the comparison, write reports, freeze an operator day, evaluate the agent, serve the engine API."""

from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="udt")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dev", help="every design on the dev utilities")
    d.add_argument("--procs", type=int, default=2)
    h = sub.add_parser("heldout", help="every design on the held-out utilities, once, then lock")
    h.add_argument("--procs", type=int, default=2)
    sub.add_parser("report", help="re-render README from the reports")
    sub.add_parser("lock", help="check the held-out lock")
    s = sub.add_parser("snapshot", help="freeze one operator day for the API and UI")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--day", type=int, default=24)
    sub.add_parser("eval-agent", help="grounding evaluation of the operator agent")
    sub.add_parser("serve", help="engine API on UDT_HOST:UDT_PORT")
    b = sub.add_parser("bundle", help="air-gapped install bundle with a sha256 manifest")
    b.add_argument("--out", default="dist/airgap")
    a = ap.parse_args(argv)

    from udt.lab import lock, report

    if a.cmd in ("dev", "heldout"):
        from udt.lab.experiments import run_split

        if a.cmd == "heldout" and lock.LOCK.exists():
            print("held-out already run and locked; refusing to run it again", file=sys.stderr)
            return 2
        raw = run_split(a.cmd, a.procs)
        summ = report.summarize(raw)
        print(report.write(a.cmd, summ))
        if a.cmd == "heldout":
            lock.write()
        _render()
        x = summ["designs"]["TWIN"]
        print(f"TWIN: {x['water_ml']} ML lost, {x['saving_vs_status_quo_pct']}% saved vs today, CI {x['saving_ci95']}")
    elif a.cmd == "report":
        _render()
    elif a.cmd == "lock":
        ok, bad = lock.check()
        print("held-out lock verified" if ok else f"held-out lock MISMATCH: {bad}")
        return 0 if ok else 1
    elif a.cmd == "snapshot":
        from udt.lab import snapshot

        print(snapshot.write("dev", a.seed, a.day))
    elif a.cmd == "eval-agent":
        from udt.lab import agent_eval

        r = agent_eval.run()
        print(json.dumps({k: {m: v for m, v in x.items() if m != "rows"} for k, x in r.items()}, indent=1))
        _render()
    elif a.cmd == "serve":
        from udt.core.api import main as serve

        serve()
    elif a.cmd == "bundle":
        from udt.bundle import build

        print(build(a.out))
    return 0


def _render() -> None:
    from udt.lab import lock, report

    dev = report.load_report("dev")
    if dev is None:
        return
    held = report.load_report("heldout")
    report.render_readme(dev, held, report.load_report("agent_eval"), lock.check()[0] if held else None)


if __name__ == "__main__":
    raise SystemExit(main())
