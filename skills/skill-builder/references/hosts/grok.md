# Grok adapter

Documentation reviewed November 22, 2026. The referenced pages describe product behavior. Package-specific native trials remain unrun in this guide.

## Product routing

Identify Grok Build, the Grok Bot skills surface, or a client using the xAI API before choosing an installation or execution route.

## Grok Build documented interface

The documentation describes `.grok/skills`, `~/.grok/skills`, plugin roots and `~/.agents/skills`. Use the parent slash command with the create or audit mode. The documented `allowed-tools` field grants no access. `user-invocable: false` hides the skill from both direct and model use. [Grok Build skill guide](https://docs.x.ai/build/features/skills-plugins-marketplaces)

## Artifact and tool binding

Use the activated artifact's actual identity and the tools exposed in Build. Evaluate real scope enforcement independently of the metadata.

## Installation and native evaluation

Use the scoped installation and test the selected artifact with create, audit and explanation. Include collisions, changes, disabled copies, and continued work using HOST-03 through HOST-06 in the original evaluation kit.

## Other Grok surfaces

Verify Bot import or routine behavior through its own integration. API function execution belongs to the application and uses [the custom host contract](custom-host.md). [Grok Bot skills](https://docs.x.ai/grok-bot/skills-routines-and-automations) · [xAI function calling](https://docs.x.ai/developers/tools/function-calling)
