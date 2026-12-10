# Claude Code adapter

Documentation reviewed November 22, 2026. Native claims require a receipt for the exact artifact. [Claude Code skill guide](https://code.claude.com/docs/en/skills)

## Entry point

Use `/skill-builder skill-builder-create` or `/skill-builder skill-builder-audit`. The documented project and user roots are `.claude/skills` and `~/.claude/skills`.

## Resolve and read the actual artifact

Where the host expands `${CLAUDE_SKILL_DIR}`, use its resolved directory. Elsewhere resolve the actual activated artifact through the host.

## Scope and capability binding

Claude documentation distinguishes persistent loaded instructions from turn-specific `allowed-tools` approval. That field does not exclude other tools. `user-invocable: false` can retain model invocation while hiding the direct user route. Verify permissions and capabilities in the current session and preserve read-only audit scope.

## Required evaluation recipe

Test the exact selected artifact and paths using the native host. Use the original HOST-03 through HOST-06 cases to check content lifetime, changing permissions, compaction, disablement, collisions and cleanup.

## Outcome and cleanup

Keep native capability and maintenance claims scoped to observed evidence. Consult `handbook/04-portability.md`, `sources/host-documentation-register.json`, and the original evaluation kit using [the reader](../cli.md#knowledge-base-commands).
