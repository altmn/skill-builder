# Offline command contract

## Purpose and invocation

Use Python `-I -B` and the absolute script path resolved from the active skill. Use the command's `--help` for flags, choices and defaults. The [result schema](cli-result.schema.json) describes stdout for structured operations. Keep the process status as well as the result. Original evidence records use their own versioned schemas.

## Creation helper

`skill_builder.py skill-builder-create` prepares a new project. Complete the task and verify the candidate using the [create procedure](../commands/skill-builder-create.md).

## Audit helper

`skill_builder.py skill-builder-audit` prepares a review workspace outside the audited checkout. Open the child named by `instruction_workspace` to complete the instruction review, including when the portable format check is blocked. Its inventory is the same snapshot used for static checks. Check `changed_during_check` before relying on that snapshot. The [audit procedure](../commands/skill-builder-audit.md) covers semantic review and claim verification.

## Instruction inventory

Run `python3 -I -B <skill-root>/scripts/skill_builder.py audit-agent-instructions --target <directory>`. Add `--scope skill` or `--scope repository` when selecting between a skill and repository at the same location. For an unversioned skill inside a known checkout, use `--repository-root` to declare the boundary. The default report directory is private and lives in the user home. To choose a different location, pass `--output` with a new path outside the repository and an existing parent.

`inventory.json` records current filesystem bytes, Git index coverage when available, local ignore classifications, and discovered bindings. Git uses only local index, ref and ignore reads with hooks, fsmonitor and system/global config disabled. Tracked coverage describes working-tree readability by index path; it does not compare bytes to the index or the reported HEAD. The filesystem fallback covers exports, absent Git or metadata that could not be read. The inventory marks ignored omissions separately from other gaps and keeps visible ignored paths eligible for bindings. Exit 1 provides an inventory with tracked or other unclassified/material gaps. Exit 2 identifies a blocked preparation. The [instruction audit](../commands/audit-agent-instructions.md) establishes audience and adopts governing or referenced text through explicit evidence.

## Instruction report validation

In the detached workspace, write `review.json` with the inventory SHA-256 and the reviewed records. For example:

```json
{
  "inventory_sha256": "<sha256 of inventory.json>",
  "coverage": {"status": "partial", "screened": ["AGENTS.md", "checks.py"], "gaps": ["Section-level screening for other documents is pending."]},
  "bindings": [],
  "claims": [{
    "source": {"path": "AGENTS.md", "lines": [5, 5]},
    "claim": "The project rejects records with missing IDs.",
    "disposition": "restates",
    "evidence": {"reason": "The parser rejects missing IDs before creating a record.", "sources": [{"path": "checks.py", "lines": [9, 11]}]}
  }],
  "evaluation": {
    "status": "unrun",
    "scores": [],
    "plan": {
      "tasks": [{
        "name": "Validate an imported record",
        "source": {"path": "checks.py", "lines": [9, 11]},
        "request": "Use the existing import path to validate a record missing its ID.",
        "rubric": [
          {"check": "Reject the record with the expected error", "points": 8},
          {"check": "Identify the responsible source line", "points": 2}
        ],
        "hard_gates": ["The import leaves the fixture unchanged"]
      }],
      "minimum_gain": 2,
      "leak_probes": ["Check installed copies for alternate instructions before each session"]
    }
  }
}
```

Paths are repository-relative. Locators can use `lines` (inclusive, one-based) or `field` (dot-separated JSON keys and zero-based array offsets). A claim cites a locator and uses `restates`, `enforceable`, `judgment`, `preserved`, or `unresolved`. Mechanical claims cite their owner, and `enforceable` also includes `evidence.acceptance`. In skill scope, add governing or referenced files in `additional_sources` with `path`, `size_bytes`, `sha256`, and `reason` when they are outside the skill but inside the repository.

Add reviewed `bindings` with `registrar` and `source` locators, `role`, `reason`, and `exposure`. Roles include `governing`, `registered`, `adopted`, `referenced`, `background`, `runner`, `frozen_evidence`, and `unresolved`. Exposure is `discovered`, `opened`, `injected`, or `unknown`. An observed opening or injection requires `exposure_evidence` pointing to a detached evidence file. Include gaps for any binding whose authority or source is unresolved. Use `complete` with an empty `gaps` list only after screening all in-scope text and resolving material gaps.

If no representative task can be identified, use `"plan": {"tasks": [], "blocked_reason": "…"}`. Run `skill_builder.py validate-instruction-report --workspace <path> --coverage-only` to get the coverage line and generated `evaluation_plan`. Save that field verbatim as `EVALUATION-PLAN.md`. Add `--bindings` for the combined binding ledger. Link `EVIDENCE.md` and `EVALUATION-PLAN.md` from `REPORT.md`, and `inventory.json` and `review.json` from `EVIDENCE.md`. Use absolute repository paths with optional `:line` suffixes for source links. Run the validator again without `--coverage-only` before delivery. Task relevance, oracle quality, actual isolation, and exposure still require independent evidence.

## Knowledge-base commands

Use `kb list` or `kb search` to locate documents. Use `kb read PATH` for exact bytes. For a bounded read, keep the first page's SHA-256 and resume at each returned offset. A preview, omission, or truncated response does not establish full coverage.

Use `kb verify` for preservation and `kb extract` for an explicit new directory outside skill-discovery roots. Inspect a preserved tool's chain before executing it.

## Target-specific evaluation

Pass the subject's case files, fixture root and environment to `scripts/evaluate.py prepare`. It freezes a plan, while the selected runner produces observations. Keep the cases, graders and expected answers outside subject control. Use `summarize` with the frozen plan and actual receipts. See [the evaluation method](evaluation-method.md).

## Profile selection

Select the profile and capability modifiers from the actual task effects. Confirm exclusions before finalizing dispositions. See [requirement coverage](requirement-coverage.md).

## Preservation and evidence checking

Use `skill_builder.py check` for archive preservation and original evidence-record validation. Keep historical identities separate from fresh observations.

## Dependencies and limits

The package's metadata and Python commands describe runtime prerequisites. Check for required dependencies before claiming full validation. Report unavailable tests as blocked or unrun.

### Workflow review and ablation companions

Use `scripts/review.py --help` for contract and papercut checks and advisory linting. Use `scripts/ablate.py --help` for blind artifact pairs and scoring. Use an independent judge and keep the mapping outside the judge's inputs. Keep missing or inconclusive evidence in the report.

## Outcomes, failures, and recovery

Use `skill_builder.py --help` or `skill_builder.py skill-builder-audit --help` for the exit-status legend. Inspect any emitted result and audit workspace even when the operation exits nonzero. Verify the previous effect before retrying an interrupted or uncertain operation. See [the handoff](../assets/handoff.md).

## Verification scope

Report structural, behavioral, host and release evidence at the scope of the checks actually run.
