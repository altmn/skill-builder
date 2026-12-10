# Agent instruction audit

The registered study selected minimal instructions. Skill Builder retains its shipped discovery entry point, create and audit routes, and links to the preserved knowledge base. Host-specific reading stays available on demand.

## Scorecard

Scores are out of 10. Each task cell contains three isolated runs and its median. The decision averages the two task medians and requires a gain of at least 2 points to retain a larger set.

| Condition | Maintenance runs | Median | Create and audit runs | Median | Average | Hard checks |
| --- | --- | ---: | --- | ---: | ---: | --- |
| Minimal root | 9, 10, 10 | 10 | 10, 10, 9 | 10 | 10.0 | Passed |
| Domain only | 9, 9, 10 | 9 | 10, 10, 10 | 10 | 9.5 | Passed |
| Full text | 10, 10, 10 | 10 | 10, 9, 9 | 9 | 9.5 | Passed |

The tasks came from the Python compatibility and blocked-audit regression in PR #5 and the [incident-derived workflow fixtures](../evals/field/README.md). Full text matched minimal on maintenance and scored one point lower at the median on the combined workflow. Domain-only matched minimal on the workflow and scored one point lower on maintenance. Those differences describe these tasks and runs. They do not establish individual document effects or a general performance difference.

The same file-tool harness ran all 18 trials in fresh Codex sessions. It recorded startup treatment text and brokered access separately. The separate judge received anonymized artifact diffs. Independent probes checked the packaged helper and the delivered skills' behavior. The trace checks found no treatment access mismatch. Native default instructions outside the treatment were opaque.

In the full condition, 25 of 34 available original agent-facing paths were never opened through the broker. Opened paths included the root instructions, contribution and impact guidance, the skill entry point, create and audit, and the CLI, evaluation, and governance references. None of the four host adapters was opened. The evidence includes the per-path record for all conditions, including startup injection and text returned by tools.

The first maintenance grading pass ran from the trial file view. Three Markdown templates serve both as instructions and as runtime data, so that pass omitted required files from two conditions. A recorded amendment regraded all nine maintenance submissions from the same complete packaging scaffold. It preserved the initial results, blinded judgments, authored submissions, and pruning rule.

## Source changes and verification

Across the same 34 original agent-facing paths, text went from 294,574 to 109,469 bytes. Runtime paths went from 212,558 to 40,377 bytes. Root instructions went from 5,632 to 1,016 bytes, and the main skill from 14,585 to 1,657 bytes. These are source bytes, not measured context tokens.

Package checks now reject broken runtime links, missing heading targets or mode routes, and missing evaluation templates. CLI help draws documented limits from the implementation. The packaged audit test also checks that persisted and terminal results agree on the blocked outcome. The frozen archive and historical evidence retain their identities.

Project checks, Python 3.10 package tests, subject-workflow tests, and a local Codex discovery scan passed. Create and audit were exercised against disposable subjects through the packaged helper. Before commit, a separate Python 3.12 environment with all seven exact validation pins passed the required-validator gate and all 149 tests. The final condensed text was not a fourth ranked condition. Native host evidence remains scoped to the observed Codex discovery.

## Evidence

The detached local study archive is `skill-builder-instruction-audit-20261210.tar.zst`. It contains the 807-path inventory with bytes, the 454 protected ZIP entries, the claim-level working classifications and dispositions, the registration and amendment, matched source commits, raw traces, built artifacts, and both scorecards. The 3,409-clause ledger combines a conservative text pass with review of changed sections. Historical and protected materials are inventoried by file. Verify the detached checksum, then extract and verify the member manifest to recover the evidence.
