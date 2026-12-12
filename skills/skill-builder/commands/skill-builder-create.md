# skill-builder-create

Read the canonical `handbook/11-create-a-skill.md`, `templates/CREATE-PROJECT-INSTRUCTIONS.md`, and `checklists/new-project.md` using the [offline CLI](../references/cli.md#knowledge-base-commands).

## create-01-context

Resolve the target, actual inputs, examples, desired outcome, host, and approved effects. Use the [shared authority](../references/governance.md#g-authority) and [delegation](../references/governance.md#g-delegation) rules.

## create-02-contract

Specify usable output, positive and negative cases, missing input, and stop conditions. Select the actual architecture and effects in the [coverage contract](../references/requirement-coverage.md).

For new or modified skills that audit, make the [audit completion contract](../references/requirement-coverage.md#audit-completion) part of the subject's input, verification and output behavior.

## create-03-architecture

Keep one owner for each instruction or mechanism. Use [the architecture guidance](../references/governance.md#g-architecture) to decide where procedures and deterministic work belong.

## create-04-implementation

Use the [scaffold helper](../references/cli.md#creation-helper) for bounded preparation. Complete the domain logic, examples and negative paths. Check effects and data trust with [the shared resource rules](../references/governance.md#g-command).

## create-05-hosts

Verify discovery, resource resolution and permitted capabilities for the actual host and artifact. Use [the host guidance](../references/governance.md#g-host) for unsupported or unavailable cases.

## create-06-evaluation

Freeze target-specific cases, controls and graders before collecting results. Cover normal, ambiguous, denied and malformed inputs. Use [the evaluator](../references/cli.md#target-specific-evaluation) and preserve failures and unknowns.

Run the [audit coverage review](../references/cli.md#audit-coverage-review) on the finished candidate. For a subject that audits, exercise the [completion cases](../references/requirement-coverage.md#audit-completion) through its actual entrypoint and report path before claiming readiness.

## create-07-package

Package only what the target host needs, with required notices and source identity. Verify the actual package and distinguish an authorized local build from publication or installation. See [release governance](../references/governance.md#g-oss).

## create-08-delivery

Deliver usable source and independent outcomes. Identify unresolved gates by artifact, host and claim. Mark scaffolding, blocked or unrun validation, and authorization for external effects accurately.

## create-09-recovery

Preserve partial artifacts and unrelated work. Record unresolved operations and recheck actual state before repeating effects. Use [the handoff](../assets/handoff.md).

## create-10-output

Provide the candidate, task brief, applicability ledger, target-specific evaluation evidence and any requested package.
