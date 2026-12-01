# utility-decision-twin

A decision-intelligence platform for a water utility's leakage operations: messy GIS, SCADA, logger, work-order and
smart-meter exports become one typed ontology with lineage; a calibrated hydraulic twin plans night step tests; a MILP
picks each day's crew work; an operator assistant answers from the model with citations. It deploys to a cluster with
no internet. A simulated utility with hidden truth scores it against today's practice and an analytics add-on.

![Operator view](docs/screens/operator.png)

<!-- headline:start -->
| Water lost vs today | vs analytics add-on | Leak running time | Duplicate pipes merged | Loggers matched | Agent wrong answers |
|---|---|---|---|---|---|
| **−58%** | **no clear difference** | **7.6 d** | **277/277** | **360/360** | **0** |
| held-out: 162 vs 388 ML, 10 utilities | 95% CI -12 to 9% saved | today 15.9 d, analytics 7.7 d | old asset IDs resolved to current ones | raw exports: 0 | of 50 questions; unknown wordings are refused |
<!-- headline:end -->

## The problem

A UK-style water utility typically loses around a fifth of the water it puts into supply to leaks. Leaks are found by sending crews with listening sticks
to DMAs (district metered areas) whose night flow looks too high. Three things make that slow:

1. **The data does not join up.** GIS exports diameters in inches with the unit left blank, keeps old asset IDs next
   to new ones, spells materials five ways; loggers are referenced by coordinates, flow tags have no unit, work orders
   are free text.
2. **The alarm is blind to old leaks.** The usual night-flow trend alarm compares a DMA with its own recent minimum,
   so a leak that was running when the minimum was set never alarms.
3. **Crews search whole DMAs.** Surveys go oldest pipe first, first come first served.

## What the platform does

```mermaid
flowchart LR
  subgraph Exports and feeds
    GIS[GIS pipes and nodes]
    SC[SCADA tags]
    LG[Pressure loggers]
    WO[Work orders]
    SM[Smart-meter batches, late]
    PR[Public reports]
  end
  GIS & SC & LG & WO --> INT[Integration with lineage]
  INT --> ON[(Ontology: DMA, Junction, Pipe, Logger, FlowMeter, WorkOrder)]
  ON --> TW[Hydraulic twin, calibrated]
  ON --> RK[Pipe risk, Poisson]
  SC & SM --> DET[Night-flow components per DMA]
  DET --> ST[Night step tests planned on the twin]
  TW --> ST
  RK & ST & PR --> MILP[Crew plan, MILP on HiGHS]
  ON & DET & MILP --> AG[Operator assistant, cited answers]
  MILP & AG --> OPS[Operator API: roles, approvals, audit log] --> UI[Operator view]
```

- **Integration** (`core/integrate.py`) fixes units, merges duplicates through the ID history, normalises materials,
  snaps coordinate references to junctions, infers flow and pressure units from the first day of data, and attaches
  work orders to pipes. Every changed value keeps its source, row, rule and original value.
- **Ontology** (`core/ontology.py`, `config/ontology.yaml`): typed classes, relations and ranges, validation, graph
  queries, JSON and RDF (Turtle) export.
- **Twin** (`hydraulics.py`, `core/twin.py`): gradient-method hydraulics with pressure-dependent leak emitters, calibrated
  per DMA on commissioning days; sensitivities through a sparse LU.
- **Detection** (`core/detect.py`): night inflow minus metered night use (scaled to all properties) minus background,
  so a leak counts whenever it started.
- **Step tests** (`core/steptest.py`): the twin picks valve closures that cut a DMA into sections, farthest first, each
  keeping every customer above 15 m; the drop at each step shows which section holds the leak.
- **Crew plan** (`core/dispatch.py`): bursts first, then a mixed-integer programme maximises expected water saved within
  crew hours, with survey chunks taken in risk order.
- **Assistant** (`core/agent.py`): four tools over the model; answers cite object IDs; unknown questions are refused.
  Deterministic by default, or routed by any OpenAI-compatible model hosted on site.
- **Engine API** (`core/api.py`, FastAPI) and **operator API** (`services/operator-api`, TypeScript, Fastify, zod):
  viewer, planner and admin roles, plan approval checked against today's plan, and a hash-chained audit log.

## Results

Every design runs the same simulated utilities for 60 days: same network, same leaks, same sensor noise. Water lost is
the true leak flow integrated over the window, so a design only saves water by getting crews to real leaks sooner.
Designs: **STATUS_QUO** (trend alarm, oldest first, first-in first-out), **ANALYTICS** (meter-based alarm, risk-ranked
survey, greedy plan), **TWIN** (this repo), ablations A1–A5 and an **ORACLE** that knows where every leak is.

<!-- results:start -->
### Dev split (16 utilities, seeds 1–16; tuned here)

| Design | What it is | Water lost (ML) | vs today | 95% CI | Wins | Leak running (days) | Bursts | Crew h | Dry survey | Cost (£k) |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| STATUS_QUO | Today: night-flow trend alarm, oldest-pipe-first survey, first-in first-out | 533.6 | – | – | – | 17.7 | 8 | 1,606 | 53% | 1,582 |
| ANALYTICS | Analytics add-on: meter-based alarm, risk-ranked survey, greedy plan | 235.9 | −55.8% | 41 to 66% saved | 15/16 | 9.7 | 5 | 4,484 | 79% | 870 |
| **TWIN** | This repo: integrated ontology, meter-based alarm, twin-planned night step tests, risk-ranked survey, MILP plan | 206.2 | −61.3% | 49 to 69% saved | 14/16 | 8.8 | 4 | 5,434 | 77% | 750 |
| A1 | TWIN built from the raw exports (no integration) | 354.1 | −33.6% | 15 to 49% saved | 12/16 | 13.9 | 6 | 5,241 | 83% | 1,220 |
| A2 | TWIN without step tests | 229.2 | −57.1% | 42 to 66% saved | 14/16 | 9.6 | 5 | 4,483 | 79% | 862 |
| A3 | TWIN with a greedy plan instead of the MILP | 215.8 | −59.6% | 45 to 68% saved | 13/16 | 9.1 | 4 | 5,404 | 78% | 758 |
| A4 | TWIN without smart meters (fixed night allowance) | 243.8 | −54.3% | 34 to 68% saved | 12/16 | 11.9 | 6 | 5,436 | 83% | 1,186 |
| A5 | TWIN plus pressure-logger localisation on the calibrated twin | 237.4 | −55.5% | 45 to 63% saved | 15/16 | 9.8 | 5 | 5,396 | 78% | 975 |
| ORACLE | Oracle: knows every running leak and where it is | 22.2 | −95.8% | 95 to 96% saved | 16/16 | 0.3 | 0 | 0 | 0% | 27 |

### Held-out split (10 utilities, seeds 21–30; larger networks, more old town, two detection crews, bar-unit loggers; run once, lock verified)

| Design | What it is | Water lost (ML) | vs today | 95% CI | Wins | Leak running (days) | Bursts | Crew h | Dry survey | Cost (£k) |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| STATUS_QUO | Today: night-flow trend alarm, oldest-pipe-first survey, first-in first-out | 387.6 | – | – | – | 15.9 | 2 | 2,394 | 70% | 795 |
| ANALYTICS | Analytics add-on: meter-based alarm, risk-ranked survey, greedy plan | 162.3 | −58.1% | 48 to 68% saved | 10/10 | 7.7 | 1 | 7,887 | 88% | 865 |
| **TWIN** | This repo: integrated ontology, meter-based alarm, twin-planned night step tests, risk-ranked survey, MILP plan | 162.3 | −58.1% | 47 to 67% saved | 10/10 | 7.6 | 2 | 8,778 | 88% | 973 |
| A1 | TWIN built from the raw exports (no integration) | 171.7 | −55.7% | 40 to 66% saved | 10/10 | 7.9 | 1 | 8,756 | 88% | 979 |
| A2 | TWIN without step tests | 159.6 | −58.8% | 48 to 69% saved | 10/10 | 7.6 | 2 | 7,951 | 88% | 867 |
| A3 | TWIN with a greedy plan instead of the MILP | 164.2 | −57.6% | 46 to 67% saved | 10/10 | 7.7 | 1 | 8,712 | 88% | 969 |
| A4 | TWIN without smart meters (fixed night allowance) | 162.8 | −58.0% | 43 to 69% saved | 10/10 | 8.7 | 1 | 9,004 | 90% | 991 |
| A5 | TWIN plus pressure-logger localisation on the calibrated twin | 177.7 | −54.1% | 39 to 67% saved | 10/10 | 8.2 | 2 | 8,847 | 88% | 999 |
| ORACLE | Oracle: knows every running leak and where it is | 18.5 | −95.2% | 94 to 96% saved | 10/10 | 0.1 | 0 | 0 | 0% | 22 |

What the held-out run says:

- Against today's practice the platform lost 58% less water (162 vs 388 ML), and leaks ran 7.6 instead of 15.9 days.
- Against the analytics add-on the difference was +0.0% (95% CI -11.7 to 9.4%, better on 7 of 10): not distinguishable from zero. The platform cost £973k against £865k, with 8,778 crew hours against 7,887.
- Night step tests: without them (A2) 160 ML against 162 ML with them, so they did not pay here. The MILP against a greedy plan (A3): 164 ML.
- Integration: the same platform built from the raw exports (A1) lost 6% more water than with integration.

Integration on held-out: 277/277 duplicate pipes merged, 774 pipes in inches converted, flow units fixed: True, pressure units fixed: True, 360/360 loggers matched (raw: 0), 7026/7122 work orders attached to a pipe (raw: 5215).

### Operator agent (deterministic router, no LLM)

| Question set | Questions | Tool and arguments right | Answer equals the model | Citations exist | Refused | Wrong answers |
|---|---:|---:|---:|---:|---:|---:|
| Templated wordings (values drawn from the model) | 40 | 40 | 40 | 40 | 5 | 0 |
| Free-form wordings (hand-written) | 10 | 5 | 5 | 10 | 6 | 0 |
<!-- results:end -->

## Screens

| Hover a job: its pipes on the map, with the simulated truth switched on | Unexplained night flow per DMA |
|---|---|
| ![Plan focus](docs/screens/plan-focus.png) | ![Night flow](docs/screens/nightflow.png) |

![Results](docs/screens/results.png)

## Limits

- The utility is simulated. Leak hazards, burst rates, meter delays and export quirks are plausible, not fitted to a
  real company. Numbers here compare designs on the same simulator; they are not a forecast for a real utility.
- The platform's background-leakage figure (`config/platform.yaml`) is lower than the simulator's, so every DMA shows
  some unexplained night flow; the alarm level absorbs it. A real deployment would set it per DMA from pressure.
- Crews find a leak on a surveyed pipe with a fixed probability; there is no acoustic model.
- The assistant's templated evaluation uses wordings its router was written for. The free-form set is the honest one.
- One operator day is frozen in `reports/snapshot.json` for the API and UI; the platform does not stream live feeds.
- Identity in the operator API is bearer tokens from a Kubernetes secret, not SSO.

## Run it

```bash
pip install -e . pytest ruff
pytest -q
udt dev                     # about 4 min on 2 cores
udt snapshot && udt eval-agent
udt serve                   # engine API on 127.0.0.1:8700
cd services/operator-api && npm ci && npm test
cd ui && npm ci && npm run dev
```

Held-out was run once with `udt heldout`; `udt lock` checks that the report, settings and decision code still match.

## Deploy without internet

```bash
udt bundle                                   # dist/airgap: wheel, config, snapshot, Helm chart, images.txt, MANIFEST.sha256
sh dist/airgap/verify.sh                     # on site, before installing
terraform -chdir=deploy/terraform apply -var registry=registry.utility.internal/udt -var 'operator_tokens={...}'
```

The Helm chart runs non-root, read-only containers with a default-deny NetworkPolicy (DNS, the udt pods and,
optionally, the site's own model endpoint). CI renders the chart, validates Terraform, builds the images and starts the
engine with `--network none`.

## Repository

| Path | What it is |
|---|---|
| `src/udt/core/` | The platform: integration, ontology, twin, risk, detection, step tests, dispatch, assistant, engine API |
| `src/udt/world/` | The simulated utility and its hidden truth |
| `src/udt/lab/` | Designs, experiments, reports, snapshot, agent evaluation, held-out lock |
| `services/operator-api/` | TypeScript operator API with roles and audit log |
| `ui/` | React operator view |
| `deploy/` | Dockerfiles, Helm, Terraform, air-gap verifier |
| `docs/adr/` | Decisions |
