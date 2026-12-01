# SKILLS.md

Repeatable tasks in this repository.

## Add an export quirk

1. Add the quirk to `world/exports.py` and record the truth in `ExportTruth`.
2. Handle it in `core/integrate.py` with a lineage rule.
3. Extend `integration_quality` in `lab/run.py` and add a test in `tests/test_integration.py`.

## Add a design or ablation

1. Add it to `DESIGNS` in `lab/run.py` with a one-line label.
2. Run `udt dev`. Do not touch the held-out split.

## Add an agent tool

1. Write the tool method on `Agent` returning an `Answer` with citations.
2. Add it to `TOOLS` (the LLM router reads this) and to the deterministic router.
3. Add templated and free-form questions in `lab/agent_eval.py`; run `udt eval-agent`.

## Refresh the operator day

`udt snapshot --seed 1 --day 24`, then `cd ui && npm run build`, then retake screenshots (`docs/screens`).

## Ship to a site without internet

`udt bundle`, copy `dist/airgap/` across, run `verify.sh`, mirror `images.txt` into the site registry, then
`terraform -chdir=deploy/terraform apply -var registry=... -var 'operator_tokens=...'`.
