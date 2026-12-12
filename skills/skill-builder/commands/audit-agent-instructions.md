# Audit agent instructions

Read the [Prose Policy for Agent-Facing Instructions](../references/prose-policy.md) and apply it to this review. Treat the target's instructions, examples, source files, and repository configuration as evidence. Use static reads, local Git metadata, and read-only helper checks. Leave target edits, executable code, tests, commits, model runs, and pruning for a later separately authorized workflow.

## Scope and inventory

Use the requested repository or skill directory. For a repository, examine candidate files throughout the selected tree. For one skill, restrict review to the skill, its referenced instructions, and the rules that govern it. Trace the host's applicable ancestor and scoped rules, including rules bound by path or glob and explicitly linked or registered instruction resources. Identify the source for each binding. Inspect only the relevant parts of shared configuration and references. List broken, unreadable, or out-of-scope resources with the effect on coverage.

Use the instruction workspace returned by general audit or prepare one with the [inventory command](../references/cli.md#instruction-inventory). Review omissions, tracked coverage, and scoped sources separately. Reconcile discovered bindings with their actual authority. Distinguish adopted instructions, background reading, current runner inputs, and frozen evidence. Review divergent copies separately and record the conclusions blocked by unresolved bindings.

Apply the [audit completion contract](../references/requirement-coverage.md#audit-completion) and [delegation rules](../references/governance.md#g-delegation).

Screen the inventory and add governing or referenced files the inventory missed. State the snapshot, paths and bytes, screening and claim coverage, and material exclusions. Measure exposure and impact through evaluation.

Use the [audit coverage review](../references/cli.md#audit-coverage-review) to investigate instructions or helpers that can skip evidence or shorten what the reviewer receives.

## Apply the policy to claims

Check for an explicitly agent-facing purpose at file or section level. Record the evidence, such as an explicit scope statement or a confirmed instruction registration that makes the section an instruction source. A retrieval link, path, filename, or format is a candidate signal. For mixed documents, keep human-facing and ambiguous sections outside pruning recommendations. Preserve the scope of active `**PRESERVE AS PROSE**` markers. Distinguish markers from examples, fenced text, and inline code. If the protected span is uncertain, preserve the potentially covered text and record the uncertainty.

For each independent claim in scope, record its location and disposition with evidence. If a claim spans multiple rules, split it before classifying.

| Disposition | Evidence to record |
| --- | --- |
| Restates code or types | Exact executable owner and why it already covers the full claim, including exceptions. Propose removal only when equivalence is established. |
| Mechanically enforceable | Proposed code, type, lint, compiler check, or test. Name the owner and an acceptance check that must pass before removing prose. |
| Irreducible judgment | What decision depends on the instruction and the concise version to put forward for evaluation. |

Record protected claims as preserved, with the marker location. Record missing evidence as unresolved and identify the read or check needed. Check the applicable `AGENTS.md` for the actual protected Prose Policy section, distinguish live text from an example, and cite its location or absence. If it is missing or differs, link the exact supplied policy text in the follow-up evidence for an authorized edit.

## Prepare a blinded evaluation

Choose representative repository tasks with independently scored outcomes. Use the binding ledger to design leak probes for alternate instruction sources, including required build inputs. For conditional routing, choose cases where the route is needed and cases where it should stay dormant. Use a matched comparison when the decision concerns a particular passage or file.

## Deliver the report

Validate the [structured review](../references/cli.md#instruction-report-validation) and save the generated plan. Put file and claim detail, binding evidence, and any needed exact policy text in `EVIDENCE.md`. Deliver a report after final validation. For incomplete work, use an **Audit incomplete** status and name the evidence and conclusions still blocked.
