# Architecture and source ownership

## Portable runtime

The [skill entry point](../skills/skill-builder/SKILL.md) routes create, audit, and explanation. The [CLI](../skills/skill-builder/references/cli.md) handles file, archive, profile, and evidence mechanics. The agent applies the procedures to the user's actual target and evaluates what the evidence supports.

The supplied knowledge archive owns the canonical source. Keeping it closed prevents its examples from being discovered as live skills. Use the indexed reader to retrieve full relevant sources. Keep operational changes in the runtime wrapper and record any upstream source update independently.

## Repository and distributed skill

[The release builder](../tools/build_release.py) defines source, standalone, and plugin payloads. The [runtime entry point](../skills/skill-builder/SKILL.md), command routes and support resources travel together. Maintenance tests, evaluation cases, and historical evidence belong to the source distribution. The [effects and threat model](effects-and-threat-model.md) explains the boundaries a package check cannot verify.

The Codex plugin also ships an [Audit Agent Instructions entry](../skills/audit-agent-instructions/SKILL.md). It delegates to the same [read-only instruction audit](../skills/skill-builder/commands/audit-agent-instructions.md) that the general audit uses in both packages.

## Evidence identity

The original archive identifies source knowledge. The runtime manifest identifies the candidate under review. A host receipt identifies the artifact actually selected, when observable. Use the identity that corresponds to each claim and keep archive checksums outside the artifacts they identify.

## Why these resources exist

The runtime [evaluator](../skills/skill-builder/references/evaluation-method.md) works with the target skill's cases. The [workflow impact review](workflow-impact.md) checks whether a change propagates to a subject skill through shared helpers, templates, or instructions. A passing builder check alone cannot answer that.
