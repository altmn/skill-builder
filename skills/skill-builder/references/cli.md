# Offline command contract

## Purpose and invocation

Use Python `-I -B` and the absolute script path resolved from the active skill. Use the command's `--help` for flags, choices and defaults. The [result schema](cli-result.schema.json) describes stdout for structured operations. Keep the process status as well as the result. Original evidence records use their own versioned schemas.

## Creation helper

`skill_builder.py skill-builder-create` prepares a new project. Complete the task and verify the candidate using the [create procedure](../commands/skill-builder-create.md).

## Audit helper

`skill_builder.py skill-builder-audit` inventories an explicit target and prepares a separate review workspace. Read omissions and check scope before making coverage claims. The byte budget covers inventory with a separate verification reread. The [audit procedure](../commands/skill-builder-audit.md) covers semantic review and claim verification.

## Instruction inventory

Run `python3 -I -B <skill-root>/scripts/skill_builder.py audit-agent-instructions --target <directory>`. Add `--scope skill` or `--scope repository` when selecting between a skill and repository at the same location. For an unversioned skill inside a known checkout, use `--repository-root` to declare the boundary. The default report directory is private and lives in the user home. To choose a different location, pass `--output` with a new path outside the repository and an existing parent.

The helper records current filesystem bytes and identifies decodable text candidates. Resolve audience and read governing rules and references during the [instruction audit](../commands/audit-agent-instructions.md). Exit 1 still provides a bounded inventory with omissions. Exit 2 identifies a blocked preparation.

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
