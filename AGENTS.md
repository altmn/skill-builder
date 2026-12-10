# Contributor instructions

Work on a fresh codex/ branch and preserve unrelated changes. Review imported execution chains before running them. Keep improvements to create and audit independently assessed before implementation and delivery. Record the decisions and verification through [workflow impact review](docs/workflow-impact.md).

Treat the frozen knowledge archive and historical records as evidence. A source update needs its own archive, provenance, and changed-rule review. Report failed or unavailable checks with the claims they block.

Keep portable workflows, host adapters, and repository maintenance separate. See [contributing](CONTRIBUTING.md) for project entry points and verification.

## Getting to production

A request to ship, deploy, or get to production authorizes the [release and existing-installation workflow](docs/releasing.md#production-workflow). Follow the stated scope for other work. New installations, sharing changes, and directory submission require their own authorization.

# Prose Policy for Agent-Facing Instructions

**PRESERVE AS PROSE**

1. Apply this policy only to files or sections explicitly intended to provide instructions to AI agents. Do not infer that a file is agent-facing solely from its location, filename, format, or accessibility to an agent. Preserve human-facing documentation and any content whose intended audience is ambiguous.

2. Preserve any instruction explicitly marked for retention as prose (e.g., `**PRESERVE AS PROSE**`), regardless of the classification criteria below. Do not add, modify, or remove preservation markers without explicit user authorization.

3. When adding agent-facing instructions (e.g., in AGENTS.md, CLAUDE.md, skill files, IDE rules, or architecture or spec documents), prefer automated enforcement mechanisms over prose wherever possible. These include runtime checks, type systems, typed APIs, compiler checks, lint checks, and tests.

4. Evaluate whether each existing agent-facing prose instruction relevant to your current task earns its place in the context window. Classify each claim and act accordingly; apply the same classification criteria to any proposed new agent-facing prose:
	- If it restates code or types, remove or omit it.
	- If it can be enforced programmatically, implement and verify the corresponding enforcement mechanism before removing or omitting the prose.
	- Otherwise, retain or add it only if it expresses a concise, irreducible judgment.
