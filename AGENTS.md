# AGENTS.md

utility-decision-twin is a decision-intelligence platform for a water utility's leakage operations. It integrates messy
GIS, SCADA, logger, work-order and smart-meter exports into a typed ontology with lineage, calibrates a hydraulic twin,
detects leakage per DMA, plans night step tests on the twin, and chooses each day's crew work with a MILP. An operator
assistant answers questions from the model with citations. A simulated utility with hidden truth scores every design.

## Layout

| Path | What it is | May import |
|---|---|---|
| `src/udt/hydraulics.py` | Gradient-method hydraulics and sensitivities. Shared physics for the world and the twin. | numpy, scipy |
| `src/udt/core/` | The product: integration, ontology, twin, risk, detection, step tests, dispatch, feeds, agent, engine API. | `udt.core`, `udt.hydraulics`, `udt.paths` |
| `src/udt/world/` | The simulated utility, its exports and daily feeds, and the hidden truth. | `udt.hydraulics`, `udt.paths` |
| `src/udt/lab/` | Designs, experiment runner, reports, snapshot, agent evaluation, held-out lock. | everything |
| `services/operator-api/` | TypeScript (Fastify, zod): roles, plan approval, hash-chained audit log, proxy to the engine. | |
| `ui/` | React + Vite + Framer Motion operator view over `reports/`. | |
| `deploy/` | Dockerfiles, Helm chart (egress denied), Terraform, air-gap bundle verifier. | |
| `config/world.yaml` | The utility's truth. Read only by `world/` and `lab/`. | |
| `config/platform.yaml` | Everything the platform is allowed to know or assume. | |
| `config/ontology.yaml` | Classes, attributes, ranges, relations. | |
| `reports/` | Generated. Never edit by hand. | |

## Invariants

1. `udt.core` never imports `udt.world` or `udt.lab` (`tests/test_boundaries.py`). The platform sees exports and feeds, never truth.
2. Every design runs the same utility, the same leaks and the same sensor noise. A design differs only in what it does with the data.
3. Settings live in `config/`. A design never gets its own threshold.
4. Every value integration changes carries lineage (source, row, rule, original). Never overwrite a value without it.
5. The agent answers only through its tools; every answer cites object IDs that exist. Unknown questions are refused, not guessed.
6. The engine API never serves `lab_truth`.
7. Held-out runs once (`udt heldout`), then `reports/heldout.lock` freezes the report and the decision code; `udt lock` runs in CI.
8. README numbers come from `udt report`. Never type a result into the README.
9. Nothing needs outbound network at runtime. A site LLM is optional and goes through `UDT_LLM_BASE_URL`.

## Commands

```bash
pip install -e . pytest ruff
pytest -q                     # about 15 s
ruff check src tests
udt dev                       # about 4 min on 2 cores; writes reports/dev.json and the README
udt snapshot                  # freezes one operator day for the API and the UI
udt eval-agent                # grounding evaluation; writes reports/agent_eval.json and the README
udt report                    # re-render the README from reports/
udt lock                      # check the held-out lock
udt serve                     # engine API on 127.0.0.1:8700
udt bundle && sh dist/airgap/verify.sh
cd services/operator-api && npm ci && npm test
cd ui && npm ci && npm test && npm run build
```

## Conventions

- Python 3.11+, ruff line length 180. Type hints on public functions.
- Pure functions in `core/`; state lives in the lab runner.
- New ontology classes go in `config/ontology.yaml` first, then `from_integrated`.
- UI: tokens in `ui/src/theme/`, one folder per feature, every data view has loading, error and empty states, motion respects reduced motion.
- Commits: present tense, say what changed and why.
