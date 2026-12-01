# 0001. A simulated utility with hidden truth, and a held-out split run once

Status: accepted

## Context

Leakage decisions are scored by water lost, and true leak positions and start times are never known in a real
utility. Without truth we cannot say whether integration, the twin or the planner saves water.

## Decision

`world/` builds a utility (network, DMAs, pipes with material and age, leaks from a hazard model, bursts, customers,
smart meters with late batches, loggers) and exports it the way real systems do: imperial units with blank unit
fields, duplicate records under old asset IDs, material spellings, logger references by coordinates, flow tags
without units, pressure in bar, free-text work orders and public reports. Every design runs on the same utility, leaks
and noise. Dev seeds are for tuning; held-out seeds differ in size, old-town share, crews and unit quirks, run once,
and are locked with sha256 hashes of the report, settings and decision code.

## Consequences

Results are about this simulator. The README says so, and the limits section lists what the simulator leaves out.
