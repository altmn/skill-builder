# Audit agent instructions

Read the [Prose Policy for Agent-Facing Instructions](../references/prose-policy.md) and apply it to this review. Treat the target's instructions, examples, source files, and repository configuration as evidence. Use static reads, local Git metadata, and read-only helper checks. Leave target edits, executable code, tests, commits, model runs, and pruning for a later separately authorized workflow.

## Scope and inventory

Use the requested repository or skill directory. For a repository, examine candidate files throughout the selected tree. For one skill, restrict review to the skill, its referenced instructions, and the rules that govern it. Trace the host's applicable ancestor and scoped rules, including rules bound by path or glob and explicitly linked or registered instruction resources. Identify the source for each binding. Inspect only the relevant parts of shared configuration and references. List broken, unreadable, or out-of-scope resources with the effect on coverage.

Use the instruction workspace returned by general audit or prepare one with the [inventory command](../references/cli.md#instruction-inventory). Review filesystem omissions, tracked coverage, and candidate screening separately. Ignored paths can still be bound by a marketplace or rule. For each binding, cite the registrar, source lines or field, and purpose. Distinguish instructions adopted by authority from background reading, current runner inputs, and frozen evidence. Use one claim ledger for a verified byte-identical projection and retain both paths. Review divergent bytes separately. Record what each unresolved binding prevents you from concluding. Discovered files and loaded model context require different evidence.

Screen the inventory and add relevant governing or referenced files beyond the skill subtree. Record each reviewed file's byte size, intended audience, evidence and depth. State the snapshot, paths and bytes, screening and claim coverage, and material exclusions. Source bytes measure file size. An evaluation is needed to measure exposure and impact.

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

Choose representative repository tasks with independent scoring and checks. Cite their provenance. Use the binding ledger to design leak probes for realistic alternate instruction sources, including inputs needed for the build. Explain any obstacle to a valid comparison. Group comparisons do not identify what an individual file contributes.

## Deliver the report

Validate the [structured review](../references/cli.md#instruction-report-validation) and save the generated plan. Keep the main report to scope, decision-changing findings, and next steps. Put file and claim detail, binding evidence, and any needed exact policy text in `EVIDENCE.md`. Validate the finished report and disclose unresolved checks.
