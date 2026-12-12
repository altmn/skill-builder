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

For one skill, `scoped_sources` records separately hashed repository-local ancestor rules, marketplace and plugin manifests, and matching paths in the registered copy. These probes use the remaining audit budget. Primary file and Git totals describe the selected subtree. Recorded governors are candidates until the review establishes authority. Host instructions, nonstandard paths and projection-only files may require further review.

Both audit commands walk the selected tree and read regular files through EOF by default. They exclude `.git` metadata and consult the Git index separately in a checkout. Git ignore patterns do not exclude working files. Callers can set `--max-files`, `--max-entries`, `--max-file-bytes`, or `--max-total-bytes` for explicit collection bounds. Omitted files, unenumerated paths and unavailable scoped reads block final coverage. Refresh without the limiting override before final delivery.

## Audit coverage review

Both audit inventories include `audit_coverage_review` with hashes of screened sources and candidate locations. During create, run `python3 -I -B <skill-root>/scripts/skill_builder.py review-audit-coverage --target <finished-skill>` to generate the same advisory review. Save the result with the candidate's validation evidence. The helper locates likely bounded reads, prefix slices, selection and output limits, and stated limits in decodable text. It returns the inventory status separately from these leads.

Trace each relevant lead from its trigger through the caller and final report. Confirm whether the default or configured threshold omits a file, reads only part of it, skips a check, or makes a finding unrecoverable. Follow continuation and fallback paths. A complete chunked read and a preview backed by complete review evidence satisfy coverage. Check other executable, configured, and referenced review paths even when the locator finds nothing.

For a confirmed finding, cite the threshold, source location, lost evidence and affected claim. If runtime evidence is authorized, put a unique expected finding just past the threshold and verify it in the delivered report. For an aggregate limit, add an earlier file that uses the budget. Mark unresolved leads and their effect on the audit conclusion.

## General audit report validation

Use the detached workspace created by `skill-builder-audit`. Complete the `instruction-audit/` report first. In the parent workspace, write `audit-coverage.json` with the `inventory_sha256`, agreed `scope`, `gaps`, and a `files` array. Give every primary, scoped and additional source a unique `{ "path": "…", "sha256": "…", "evidence": "…" }` record. Explain what was assessed and cite the observation or supporting record. An asset irrelevant to the skill's functioning still needs an evidence-based disposition. Record required checks or suspected evidence gaps still open in `gaps`.

Finish every entry in `rule-traceability.json`. For adopted rules, record an observed `passed` or `failed` outcome, the method, and evidence. Use a repository-relative source path or a detached `workspace:<path>` in each `evidence.ref`, with an optional `:line` suffix. When a rule fails, add an item to `audit-coverage.json` `findings` with its `observation`, a positioned `source` locator, and the `rules` it demonstrates. For an inapplicable rule, record `not_applicable` with the scope reason and how you verified it. If the prepared selection wrongly included a required rule, correct the scope at preparation and review it against that inventory.

In `AUDIT-REPORT.md`, include `Audit coverage complete for the declared scope (N files assessed).` with the actual file count. Link `audit-coverage.json`, `rule-traceability.json`, `static-checks.json` and `instruction-audit/REPORT.md`. Run `skill_builder.py validate-audit-report --workspace <path>` and require `audit_report_validated` with exit 0 before delivery. The validator checks the evidence structure and re-inventories the target. The auditor establishes the truth of the observations. Use an **Audit incomplete** status with gaps if the gate cannot be satisfied.

## Instruction report validation

In the detached workspace, write `review.json` with the inventory SHA-256 and the reviewed records. For example:

```json
{
  "inventory_sha256": "<sha256 of inventory.json>",
  "coverage": {"status": "partial", "screened": ["AGENTS.md", "checks.py"], "gaps": ["Section-level screening for other documents is pending."]},
  "sections": [
    {"source": {"path": "AGENTS.md", "lines": [1, 8]}, "audience": "agent", "reason": "This section directs AI agents performing an import."},
    {"source": {"path": "checks.py"}, "audience": "non_instruction", "reason": "Executable validation owner."}
  ],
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
        "hard_gates": ["The import leaves the fixture unchanged"],
        "native_routing": {"not_applicable": "This task exercises the import validator directly."}
      }],
      "minimum_gain": 2,
      "leak_probes": ["Check installed copies for alternate instructions before each session"]
    }
  }
}
```

Paths are repository-relative. Use one locator per citation. `lines` is an inclusive one-based range. `pointer` uses JSON Pointer syntax, for example `/extensions/com.openai/interface/defaultPrompt/0`. Escape `~` as `~0` and `/` inside a key as `~1`. Existing dot-separated `field` locators remain valid.

Give each canonical section an audience and the evidence for it. Use `agent`, `human`, `ambiguous`, or `non_instruction`. Use the whole file when it has one audience, or nonoverlapping line ranges for mixed text. Every agent section needs claims or a specific `no_claims` reason. A complete review accounts for all nonblank lines in every inventoried text source. For binary and other non-text items, add `{ "path": "…", "reason": "…" }` under `coverage.non_text` to record how the item was inspected or shown to be outside the instruction review. Resolve unknown encodings when instruction text is expected. Use a partial review and record gaps when analysis is unfinished.

Claim dispositions are `restates`, `enforceable`, `judgment`, `preserved`, and `unresolved`. Mechanical claims cite their owner, and `enforceable` includes `evidence.acceptance`. A judgment records `evidence.decision` and `evidence.candidate`. A preserved claim cites its active marker in `evidence.marker` using a single source line.

In skill scope, add further repo-local files with `path`, `size_bytes`, `sha256`, and `reason` in `additional_sources`. Reuse files already listed in `scoped_sources`. Set `canonical_path` only when both files are verified byte-identical, and keep the alternate locator in the binding ledger.

Add reviewed `bindings` with `registrar` and `source` locators, `role`, `reason`, and `exposure`. Roles include `governing`, `registered`, `adopted`, `referenced`, `background`, `runner`, `frozen_evidence`, and `unresolved`. Exposure is `discovered`, `opened`, `injected`, or `unknown`. An observed opening or injection requires `exposure_evidence` pointing to a detached evidence file. Include gaps for any binding whose authority or source is unresolved. Use `complete` with an empty `gaps` list only after screening all in-scope text and resolving material gaps.

Use the same skill-neutral task request for all three evaluation conditions. For a native route, set `native_routing.checks` to passage locators and `expect` values of `read`, `unread`, or `read_after`. The last also cites a `trigger` locator. Use `native_routing.not_applicable` with a reason when the task has no route to exercise.

If no representative task can be identified, use `"plan": {"tasks": [], "blocked_reason": "…"}`. Use `skill_builder.py validate-instruction-report --workspace <path> --coverage-only` to inspect a working review, including partial coverage and its gaps. Once coverage is complete, save the generated `evaluation_plan` as `EVALUATION-PLAN.md`. Add `--bindings` for the combined binding ledger. Link `EVIDENCE.md` and `EVALUATION-PLAN.md` from `REPORT.md`, and `inventory.json` and `review.json` from `EVIDENCE.md`. Use absolute repository paths with optional `:line` suffixes for source links. Run the validator without `--coverage-only` and require `report_validated` with exit 0 before delivery. Final validation rechecks the target inventory. Task relevance, oracle quality, actual isolation, and exposure require independent evidence.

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
