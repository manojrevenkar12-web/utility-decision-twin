# 0002. One typed ontology with lineage, not per-tool data copies

Status: accepted

## Context

Detection, the twin, the step-test planner, the crew planner and the assistant each need pipes, junctions, DMAs,
loggers and work orders. Each source system names them differently.

## Decision

`core/integrate.py` builds canonical records and keeps lineage for every changed value. `core/ontology.py` holds them
as typed objects with relations, validates them against `config/ontology.yaml`, answers graph queries and exports RDF
(Turtle) for other tools. Everything downstream reads the ontology.

## Consequences

Ablation A1 builds the same platform from the raw exports. It loses on both splits, which is the measured value of
integration. The ontology serialises to JSON, so the engine API starts without the source exports.
