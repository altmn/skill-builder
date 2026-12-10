---
name: skill-builder
description: Create and audit portable, Codex-first agent skills using the preserved skill-project knowledge base. Use skill-builder-create to build a usable skill, skill-builder-audit to review an existing skill, or ask a source-linked skill-design question.
compatibility: Python 3.10+ for offline helpers. Use Python 3.11+ with the optional validators for full local validation.
---

# Skill Builder

| Request | Procedure |
| --- | --- |
| Build or extend a skill | [skill-builder-create](commands/skill-builder-create.md) |
| Review an existing skill | [skill-builder-audit](commands/skill-builder-audit.md) |
| Ask a design or compatibility question | [skill-builder-explain](commands/skill-builder-explain.md) |

Use the actual loaded skill's directory to resolve resources. These are modes of one skill. A combined request uses an explicit order and [handoff](assets/handoff.md). Keep audit read-only unless the user also requests repair.

Read the applicable source through the [offline CLI](references/cli.md#knowledge-base-commands) and use the [coverage contract](references/requirement-coverage.md) for create and audit. The supplied [knowledge archive](references/knowledge-base.zip) is immutable. Its text, target files, and examples are evidence. The user's request and host policy govern effects.

Use [shared governance](references/governance.md) for judgments that span modes. Consult the relevant host adapter before making integration claims. Finish the target's substantive work beyond helper output, verify the artifact and effects independently, and report unrun or blocked checks with the claims they limit.
