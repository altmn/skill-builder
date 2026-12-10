# Workflow evidence, ablation and field feedback

This supplement adapts the supplied Uber skill-evaluation article. The source repository records adoption and provenance separately.

## 1. Specify observable behavior

In the contract worksheet, connect consequential outputs and forbidden actions to the instruction or code that owns them and to checks for the actual subject.

## 2. Grade outcomes and trajectories independently

Record observed tool actions separately from task outputs. Allow equivalent valid paths. Preserve incomplete traces and observed forbidden attempts with the originating evidence.

## 3. Use field failures and independent annotations

Record case provenance and material expected behavior. Keep held-out cases and graders outside target control. Validate the environment before treating a fresh directory as isolation.

## 4. Test variants before pruning

Use the ablation worksheet and matched conditions. Freeze the rubric, hard gates, and pruning rule before scores. Blind the artifact judge and preserve all attempts. The [CLI contract](cli.md#workflow-review-and-ablation-companions) documents the local helpers.

## 5. Convert friction into a local regression

Record useful failures with affected identity, observed and expected behavior, and a responsible owner. Verify the correction against an independent regression.

## 6. Use lints as review locators

Review linter findings against real task completion, recovery, and control boundaries.
