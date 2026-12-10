# Review the effect of every improvement on create and audit

At planning and delivery, decide independently what changes for skills created and skills audited. Identify the failure addressed, the affected instructions, helpers, templates, host adapters or package paths, and the evidence for each decision. Use target-skill checks when subject behavior changes. A builder test covers only the behavior it exercises.

## Required append-only record

Complete a new [impact record](templates/workflow-impact.json.template) in `docs/change-impact/` for the change. Record actual verification for both workflows. Give a concrete reason and consequence for any unavailable check. Preserve historical records.

Stage the change and run:

```sh
python3 -I -B tools/check_workflow_impact.py
```

CI checks the committed range. For a local comparison after committing, use `--base master`. The check verifies record structure and path coverage. Reviewers establish whether each decision and its evidence support the actual change.

## CI and review responsibilities

Use the record to resolve which workflows, owners and checks need attention. Documentation-only changes can use proportionate local evidence. Changes to subject behavior or packaging need relevant subject checks. Keep authorization and actual outcomes visible when proposing native checks or external effects.

## Dependency update pull requests

Review the actual version and execution-chain changes with the same impact record and checks. If a companion PR applies related bumps together, retain the original proposal evidence and link to the merged replacement.
