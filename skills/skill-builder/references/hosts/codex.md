# Codex adapter

Documentation reviewed November 22, 2026. [Codex skill guide](https://learn.chatgpt.com/docs/build-skills)

## Routing and resource identity

Use `$skill-builder skill-builder-create` or `$skill-builder skill-builder-audit` in a surface that supports dollar selection. Use the native selector on other surfaces. Compare the actual selected path or artifact identity when names collide. The current working directory does not determine the selected resource root.

The plugin's `$skill-builder:audit-agent-instructions` entry uses the [same instruction audit procedure](../../commands/audit-agent-instructions.md) as the general audit.

## Capabilities and effects

Resolve the helper relative to the active skill and bind only tools available in the session. If the host exposes logical references, use its reader. If execution is unavailable, perform feasible manual work and record the unrun checks.

## Installation and distribution recipe

Use the selected project or user scope for a local folder. Managed skill import and plugin loading have separate mechanisms. The portable OpenAI package declares a local executor. Verify availability and permissions in the actual host. [Desktop-only packages](https://developers.openai.com/plugins/deploy/desktop-only)

## Discovery and behavior recipe

Check explicit and automatic selection with positive, negative and opt-out cases using the actual artifact. Run create, audit, and cited explanation independently, including from another working directory.

## Continuation, collisions and cleanup

Use the preserved HOST-03 through HOST-06 cases for selection after updates, compaction, disablement and collisions. Track loaded instructions, turn permissions and durable state separately.

## Full source basis

Read `handbook/04-portability.md`, `sources/host-documentation-register.json`, and `evaluations/README.md` via [the reader](../cli.md#knowledge-base-commands).
