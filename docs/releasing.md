# Release and publication

The public repository is `altmn/skill-builder`, maintained by Alex Allen, with default branch `master`. Changes use new feature branches and pull requests. Never merge or mirror the private preparation repository's Git history into this repository.

## Production workflow

A production request includes the following steps. Follow any narrower scope in the request.

1. Prepare a new version, changelog and release notes on a fresh feature branch, including for documentation-only changes. Keep canonical and generated release metadata synchronized.
2. Commit, push, open a pull request, complete required checks, and merge through branch protection.
3. Build from the reviewed merged revision, publish the release and installable assets, and verify the published artifact identities.
4. Update each existing installation through its supported host mechanism. Update the same existing ChatGPT cloud plugin once and verify availability and selection in Chrome and Safari when those browsers are in use. Preserve installation scope, local changes, ownership and sharing.
5. Report the GitHub release and each installed target separately, with observed versions or artifact identities and actual skill discovery or selection. Record behavioral acceptance only when exercised.

Complete independent steps when a required step is blocked. Identify the exact missing input or action. Keep new installations, sharing changes and directory submission under their existing authorization.

## First publication history

Export reviewed source without `.git`, initialize an independent Git database, and create one signed commit with no parents. Upload no original branches, tags, reflogs, bundles, object alternates or preparation commits. Rename the bootstrap feature branch to `master` without creating another commit. Existing reviews, failures, changelog entries and attribution stay as files. This hides earlier Git history, not the historical evidence intentionally retained in the snapshot.

Future fixes use public pull requests. Do not amend or force-push the public initial commit. Verify a fresh clone's refs and ancestry; old commit identifiers appearing in retained evidence do not mean their Git objects were uploaded.

## Verify and build

Use the reviewed pinned validation environment, or provision `requirements-validation.txt` only when authorized. Run:

```sh
python3 -I -B tools/check_project.py --require-validators
python3 -I -B -m unittest discover -s tests -v
python3 -I -B tools/check_git_inventory.py
python3 -I -B tools/check_workflow_impact.py
git diff --check
python3 -I -B tools/build_release.py --output "../skill-builder-build-$(cat VERSION)"
```

Choose a new output directory with an existing parent outside selected source trees. The builder refuses existing output and never installs or publishes. It emits standalone, source and plugin archives, per-package manifests, SHA256SUMS and a detached build receipt. Inspect each archive's inventory and bytes. Only `-plugin.zip` is the OpenAI upload; keep archive hashes outside the archives they identify.

Review retained third-party terms and disclosure risks, and verify the frozen KB hash. Preserve failed evidence. If a frozen source cannot safely or legally be distributed, stop publication and resolve the issue without rewriting it.

## GitHub launch

Require successful `standard-library` and `optional-validators` CI, including a complete initial-snapshot impact record. Enable private vulnerability reporting and check its form. Verify the public website, support, privacy and terms pages. Protect `master` with PRs, signed commits, linear history, resolved conversations and required CI; protect `v*` tags against modification/deletion. No separate reviewer approval is required for solo maintenance.

Create a signed `v<version>` tag using `VERSION` on the reviewed public commit. Attach the three archives, SHA256SUMS and build receipt to the stable release. Record actual commit, tag, URLs and checks in a detached publication receipt. Do not rebuild archives to insert their own final hashes or relabel historical evidence as current passes.

Native acceptance of the exact archives remains unestablished without fresh evidence. Building and publishing these archives do not establish live installation, paid evaluation, portal upload or directory publication. Existing-installation updates authorized by a production request need their own verification. Follow [OpenAI preparation](chatgpt-submission.md).
