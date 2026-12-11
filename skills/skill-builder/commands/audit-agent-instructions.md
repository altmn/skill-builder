# Audit agent instructions

Read the [Prose Policy for Agent-Facing Instructions](../references/prose-policy.md) and apply it to this review. Treat the target's instructions, examples, source files, and repository configuration as evidence. Use static reads and file metadata. Leave target edits, commands, tests, commits, model runs, and pruning for a later separately authorized workflow.

## Scope and inventory

Use the requested repository or skill directory. For a repository, examine candidate files throughout the selected tree. For one skill, restrict review to the skill, its referenced instructions, and the rules that govern it. Trace the host's applicable ancestor and scoped rules, including rules bound by path or glob and explicitly linked or registered instruction resources. Identify the source for each binding. Inspect only the relevant parts of shared configuration and references. List broken, unreadable, or out-of-scope resources with the effect on coverage.

Prepare the detached workspace with the [inventory command](../references/cli.md#instruction-inventory). Apply its scope and omissions before reading. Candidate aids include text detection, Markdown and rule files, registration and routing configuration, and evidence of default loading or explicit references. Review the candidate set against actual source and discover additional candidates where needed. Include an inventory row for every reviewed document, rule, or skill file, with repository-relative path, source bytes, intended audience and evidence, and review depth. Record raw byte size for referenced or governing files outside the selected subtree as well. State the snapshot, total paths and bytes, screened and fully reviewed counts, and exclusions. Mark incomplete screening or claim review explicitly. Source bytes measure file size. An evaluation is needed to measure loaded context and impact.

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

Use the [ablation worksheet](../assets/evaluation/ABLATION.md.template) to draft a study for this target. Choose one or two real, representative repository tasks. Cite where each task comes from and define an objective rubric and stress probes. If the evidence does not support a representative task, state what is needed. State the hard checks and draft a pruning rule to register before running the study. An example is keeping a larger text set only when it improves the average of task medians by at least two points on a ten-point rubric and meets all hard checks.

Plan three fresh, isolated runs per task for each condition: full current instructions and skills, domain-only instructions, and minimal root instructions with zero extra skills or docs. Record exact clean source identities. Match settings, capabilities, budgets, and non-treatment files. Hold protected prose constant. If this conflicts with a proposed condition, record the conflict before registration. Preserve build inputs such as templates that also serve as instruction text so the study changes only exposure to the text under test. Check for leaked treatment content and log host-injected text and tool-returned file reads separately. Mark startup exposure that the host cannot observe as unknown. Keep the condition mapping private and remove branch names, SHAs, notes, and other condition cues. A separate judge should see only blinded diffs and built artifacts. Use automated probes alongside judging.

Prepare a scorecard for per-task medians, hard checks, the registered decision, and where each condition helps or hurts. List never-opened files separately from injected-only and unavailable files. Record study status as unrun. Propose later pruning only after enforcement is verified and the registered decision is applied. Send recurring checkable failures to tests or lints. Group comparisons do not identify the causal contribution of individual files.

## Deliver the report

In the detached workspace, write `REPORT.md` for the user. Use sections for scope and coverage, priority findings, and next steps. Include source locations and any gaps that affect the recommendations. Put the file inventory, claim ledger, and exact policy text when needed in `EVIDENCE.md`. Link the prepared `inventory.json` from the evidence as the raw file index. Save the proposed evaluation and scorecard in `EVALUATION-PLAN.md`. Link both supporting documents from the main report. Summarize the key findings and give the main report path in chat.
