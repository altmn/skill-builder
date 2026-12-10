# Custom host adapter contract

## Required interface

Resolve one exact skill, expose its discovery text, and load it on selection. Bind approved reads, owned writes, local execution, user input, durable state and artifact delivery only when the application actually implements them. Record supported, unavailable or untested capabilities. Supply the create or audit mode as task input.

## Resource and identity contract

Resolve resources from the selected artifact. Record intended and activated identities separately. Keep a read ledger when the context budget requires staged source retrieval.

## Execution and authorization contract

The application decides whether to dispatch structured tool requests. Keep audit targets inert and read-only. Implement actual containment, command limits and external data-flow controls at the execution boundary. Missing controls block only the operations they govern.

## Continuation contract

Reconcile task identity, temporary grants, actual durable state and uncertain effects before proceeding after context loss.

## Acceptance and support claims

Exercise discovery, create, audit, explanation, denied inputs and continuation on the actual loader. Use HOST-03 through HOST-06 and the host-capability schema from the preserved evaluation kit. See [the reader](../cli.md#knowledge-base-commands).
