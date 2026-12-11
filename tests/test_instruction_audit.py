"""Read-only instruction inventory and shared packaged route contracts."""
import hashlib
import importlib.util
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "skill-builder"
SCRIPT = SKILL / "scripts" / "skill_builder.py"


def snapshot(root):
    state = {}
    for path in root.rglob("*"):
        mode = path.lstat().st_mode
        identity = hashlib.sha256(path.read_bytes()).hexdigest() if stat.S_ISREG(mode) else None
        state[path.relative_to(root).as_posix()] = (mode, identity)
    return state


class InstructionAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve())
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "project"
        self.repo.mkdir()
        (self.repo / ".git" / "hooks").mkdir(parents=True)
        self.marker = self.root / "executed"
        (self.repo / ".git/hooks/post-checkout").write_text(f'#!/bin/sh\ntouch "{self.marker}"\n')
        (self.repo / ".git/hooks/post-checkout").chmod(0o755)
        (self.repo / "setup.py").write_text(f"from pathlib import Path\nPath({str(self.marker)!r}).touch()\n")
        (self.repo / "AGENTS.md").write_bytes("# Agent instructions\nUse UTF-8 for Résumé.\n".encode())

    def inventory(self, target, *flags, script=SCRIPT, label="output"):
        output = self.root / label
        result = subprocess.run([sys.executable, "-I", "-B", "-S", str(script), "audit-agent-instructions",
                                 "--target", str(target), "--output", str(output), *map(str, flags)],
                                cwd=self.repo, capture_output=True, timeout=30)
        return result, output

    def git(self, *args):
        if not shutil.which("git"):
            self.skipTest("Git is unavailable")
        result = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(self.repo), *args],
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def validate(self, workspace, *flags):
        return subprocess.run([sys.executable, "-I", "-B", "-S", str(SCRIPT), "validate-instruction-report",
                               "--workspace", str(workspace), *flags], capture_output=True, timeout=30)

    def add_review(self, workspace, **overrides):
        raw = (workspace / "inventory.json").read_bytes()
        rows = json.loads(raw)["files"]
        reference = {"path": "AGENTS.md", "lines": [2, 2]}
        review = {"inventory_sha256": hashlib.sha256(raw).hexdigest(),
                  "coverage": {"status": "complete", "screened": [row["repo_path"] for row in rows], "gaps": []},
                  "bindings": [], "claims": [{"source": reference, "claim": "Use UTF-8.", "disposition": "judgment",
                                              "evidence": {"reason": "The preferred encoding is explicit.", "sources": []}}],
                  "evaluation": {"status": "unrun", "scores": [], "plan": {
                      "tasks": [], "blocked_reason": "The fixture supplies no representative task.",
                  }}}
        review.update(overrides)
        (workspace / "review.json").write_text(json.dumps(review))
        return review

    def add_report(self, workspace):
        draft = self.validate(workspace, "--coverage-only")
        self.assertEqual(draft.returncode, 0, draft.stdout + draft.stderr)
        content = json.loads(draft.stdout)
        (workspace / "REPORT.md").write_text("# Report\n\n" + content["coverage_line"] +
                                             "\n\n[Evidence](EVIDENCE.md) · [Study](EVALUATION-PLAN.md)\n")
        (workspace / "EVIDENCE.md").write_text("# Evidence\n\n[Inventory](inventory.json) · [Review](review.json)\n")
        (workspace / "EVALUATION-PLAN.md").write_text(content.get("evaluation_plan") or
                                                      "# Evaluation\n\n" + content["study_status_line"] +
                                                      "\n\n## Scorecard\n\n" + content["scorecard"] + "\n")

    def test_evaluation_plan_renders_evidence_and_rejects_incomplete_inputs_or_markdown_edits(self):
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)
        task = {
            "name": "Inspect an encoded name",
            "source": {"path": "AGENTS.md", "lines": [2, 2]},
            "request": "Verify the expected encoded result.",
            "rubric": [{"check": "Matches expected UTF-8 bytes", "points": 10}],
            "hard_gates": ["The target remains unchanged"],
        }
        evaluation = {"status": "unrun", "scores": [], "plan": {
            "tasks": [task], "minimum_gain": 2,
            "leak_probes": ["Check undisclosed installed copies"],
        }}
        self.add_review(output, evaluation=evaluation)
        self.add_report(output)
        plan = output / "EVALUATION-PLAN.md"
        rendered = plan.read_text()
        self.assertIn("AGENTS.md, lines 2–2", rendered)
        self.assertIn("9 total", rendered)
        result = self.validate(output)
        self.assertEqual(result.returncode, 0, result.stdout)

        plan.write_text(rendered.replace("2/10", "3/10"))
        result = self.validate(output)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"must match the generated plan", result.stdout)

        for field, value, error in (
            ("source", {"path": "AGENTS.md", "lines": [99, 99]}, b"outside inventoried text"),
            ("rubric", [{"check": "Incomplete score", "points": 9}], b"sum to 10"),
            ("hard_gates", [], b"nonempty hard gates"),
        ):
            with self.subTest(field=field):
                invalid = deepcopy(evaluation)
                invalid["plan"]["tasks"][0][field] = value
                self.add_review(output, evaluation=invalid)
                result = self.validate(output, "--coverage-only")
                self.assertEqual(result.returncode, 2)
                self.assertIn(error, result.stdout)
        evaluation["plan"]["leak_probes"] = []
        self.add_review(output, evaluation=evaluation)
        result = self.validate(output, "--coverage-only")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"nonempty leakage probes", result.stdout)

    def test_legacy_review_and_authored_plan_still_validate(self):
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)
        inventory = output / "inventory.json"
        data = json.loads(inventory.read_bytes())
        del data["evaluation_plan_version"]
        inventory.write_text(json.dumps(data))
        self.add_review(output, evaluation={"status": "unrun", "scores": []})
        self.add_report(output)
        result = self.validate(output)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_repository_without_a_skill_gets_byte_inventory_and_never_runs_target(self):
        (self.repo / "conventions").write_bytes("rules for AI agents\n".encode("utf-16"))
        (self.repo / "artifact.bin").write_bytes(b"\x00\xff\x01")
        before = snapshot(self.repo)
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["scope"], "repository")
        self.assertEqual(data["audience_review"], "not_run")
        self.assertEqual(data["git"]["status"], "unavailable")
        rows = {row["path"]: row for row in data["files"]}
        self.assertEqual(rows["AGENTS.md"]["size_bytes"], (self.repo / "AGENTS.md").stat().st_size)
        self.assertTrue(rows["conventions"]["text_candidate"])
        self.assertFalse(rows["artifact.bin"]["text_candidate"])
        self.assertEqual(before, snapshot(self.repo))
        self.assertFalse(self.marker.exists())

    def test_auditing_the_checkout_containing_the_helper_writes_no_bytecode(self):
        runtime = self.repo / "auditor/scripts"
        runtime.mkdir(parents=True)
        for name in ("skill_builder.py", "instruction_audit.py"):
            shutil.copyfile(SCRIPT.with_name(name), runtime / name)
        before = snapshot(self.repo)
        result = subprocess.run([sys.executable, "-I", "-S", str(runtime / SCRIPT.name), "audit-agent-instructions",
                                 "--target", str(self.repo), "--output", str(self.root / "detached")],
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(before, snapshot(self.repo))

    def test_git_coverage_distinguishes_ignored_symlink_from_missing_tracked_source(self):
        self.git("init", "-q")
        (self.repo / ".gitignore").write_text(".local\n")
        # Keep the checkout-local exclusion real, and make Git ignore policy explicit in the fixture.
        (self.repo / ".local").symlink_to(self.root / "outside.md")
        (self.root / "outside.md").write_text("Outside scope.")
        (self.repo / "fsmonitor.sh").write_text(f'#!/bin/sh\ntouch "{self.marker}"\n')
        (self.repo / "fsmonitor.sh").chmod(0o755)
        self.git("config", "core.fsmonitor", str(self.repo / "fsmonitor.sh"))
        self.git("add", "--force", "AGENTS.md", ".gitignore")
        before = snapshot(self.repo)
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["coverage"], "incomplete")
        self.assertEqual(data["git"]["status"], "complete")
        self.assertEqual(data["git"]["hashed_tracked_paths"], 2)
        local = next(row for row in data["files"] if row["path"] == ".local")
        self.assertEqual((local["git_status"], local["status"]), ("ignored", "not_followed"))
        self.assertNotIn("sha256", local)
        self.assertEqual(before, snapshot(self.repo))
        self.assertFalse(self.marker.exists())

        (self.repo / "AGENTS.md").unlink()
        result, output = self.inventory(self.repo, label="missing")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["git"]["status"], "incomplete")
        self.assertEqual(data["git"]["gaps"], [{"path": "AGENTS.md", "reason": "not_indexed_from_filesystem"}])

    def test_marketplace_root_registers_both_skills_without_accepting_invalid_sources(self):
        skills = ("skills/audit-agent-instructions/SKILL.md", "skills/skill-builder/SKILL.md")
        for name in skills:
            path = self.repo / name
            path.parent.mkdir(parents=True)
            path.write_text("# Agent instructions\n")
        catalog = self.repo / ".agents/plugins/marketplace.json"
        catalog.parent.mkdir(parents=True)
        catalog.write_text(json.dumps({"plugins": [
            {"source": {"source": "local", "path": "./"}},
            {"source": "."},
            {"source": {"source": "local", "path": ""}},
            {"source": {"source": "local", "path": "../outside"}},
        ]}))

        before = snapshot(self.repo)
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        registrations = data["bindings"]
        for index in (0, 1):
            with self.subTest(source=index):
                found = [row for row in registrations if row["registrar"].get("field") == f"plugins.{index}.source"]
                self.assertEqual({row["source"]["path"] for row in found}, set(skills))
                for row in found:
                    self.assertEqual(row["role"], "registered_skill")
                    self.assertEqual(row["availability"], "available")
                    self.assertEqual(row["canonical"], row["source"])
                    self.assertEqual(row["exposure"], "discovered")
        for index in (2, 3):
            with self.subTest(source=index):
                found = [row for row in registrations if row["registrar"].get("field") == f"plugins.{index}.source"]
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0]["availability"], "unavailable")
        self.assertEqual(before, snapshot(self.repo))

    def test_marketplace_projection_and_frozen_copy_keep_distinct_bindings(self):
        self.git("init", "-q")
        (self.repo / ".gitignore").write_text("dist/\n")
        files = {"skills/example/SKILL.md": "# Agent-only instructions\n",
                 "dist/stage/skills/example/SKILL.md": "# Agent-only instructions\n",
                 ".agents/plugins/marketplace.json": json.dumps({"plugins": [{"source": {"source": "local", "path": "./dist/stage"}}]}),
                 "trials/frozen.json": json.dumps({"kind": "evaluation-snapshot", "skill": {"text": "# Agent-only instructions\n"}}),
                 "adopted.md": "# Release instructions\n",
                 "handbook.md": "# Human reference guide\n"}
        for path, content in files.items():
            member = self.repo / path
            member.parent.mkdir(parents=True, exist_ok=True)
            member.write_text(content)
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        binding = next(row for row in data["bindings"] if row["role"] == "registered_skill")
        self.assertEqual(binding["canonical"]["path"], "skills/example/SKILL.md")
        self.assertEqual(binding["source"]["path"], "dist/stage/skills/example/SKILL.md")
        self.assertTrue(binding["same_bytes"])
        self.assertEqual(binding["exposure"], "discovered")
        rows = {row["repo_path"]: row for row in data["files"]}
        self.assertEqual(rows[binding["source"]["path"]]["git_status"], "ignored")
        self.assertNotIn("canonical_path", rows["handbook.md"])
        frozen = next(row for row in data["bindings"] if row["role"] == "frozen_evidence")
        self.assertEqual(frozen["source"]["field"], "skill.text")
        self.assertEqual(frozen["sha256"], binding["sha256"])
        self.assertEqual(frozen["exposure_risk"], "alternate_retrieval")
        self.add_review(output, bindings=[
            {"registrar": {"path": "AGENTS.md", "lines": [2, 2]}, "source": {"path": path}, "role": role,
             "reason": "Fixture documents have distinct intended uses.", "exposure": "unknown"}
            for path, role in (("adopted.md", "adopted"), ("handbook.md", "background"))
        ])
        checked = self.validate(output, "--coverage-only", "--bindings")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        reviewed = {row["source"]["path"]: row for row in json.loads(checked.stdout)["bindings"]}
        self.assertEqual(reviewed["adopted.md"]["role"], "adopted")
        self.assertEqual(reviewed["handbook.md"]["role"], "background")
        self.assertEqual(reviewed["adopted.md"]["sha256"], rows["adopted.md"]["sha256"])

        (self.repo / binding["source"]["path"]).write_text("# Changed staged instructions\n")
        result, output = self.inventory(self.repo, label="divergent")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        divergent = next(row for row in data["bindings"] if row["role"] == "registered_skill")
        self.assertEqual(divergent["projection_of"], "skills/example/SKILL.md")
        self.assertEqual(divergent["canonical"], divergent["source"])
        self.assertFalse(divergent["same_bytes"])

    def test_validated_report_allows_an_ignored_omission_and_rejects_missing_evidence(self):
        self.git("init", "-q")
        (self.repo / ".gitignore").write_text(".local\n")
        (self.repo / ".local").symlink_to(self.root / "outside")
        self.git("add", "--force", "AGENTS.md", ".gitignore")
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.add_review(output)
        self.add_report(output)
        before = snapshot(self.repo)
        report = self.validate(output)
        self.assertEqual(report.returncode, 0, report.stdout + report.stderr)
        self.assertIn(b"Tracked coverage is complete (2/2). Filesystem coverage is incomplete.", report.stdout)
        self.assertEqual(json.loads(report.stdout)["study_status"], "unrun")
        evidence = output / "EVIDENCE.md"
        original = evidence.read_text()
        evidence.write_text(original + "\n[Broken supporting detail](missing.md)\n")
        failure = self.validate(output)
        self.assertEqual(failure.returncode, 2)
        self.assertIn(b"Missing required report artifact missing.md", failure.stdout)
        evidence.unlink()
        failure = self.validate(output)
        self.assertEqual(failure.returncode, 2)
        self.assertIn(b"Missing required report artifact EVIDENCE.md", failure.stdout)
        self.assertEqual(before, snapshot(self.repo))

    def test_report_rejects_uncited_claims_coverage_drift_and_unverified_scores(self):
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        valid = self.add_review(output)
        self.add_report(output)
        for change, error in [
            ({"claims": [{"claim": "Missing source.", "disposition": "judgment"}]}, b"source reference"),
            ({"coverage": {"status": "complete", "screened": [], "gaps": []}}, b"Active coverage gaps"),
            ({"evaluation": {"status": "unrun", "scores": [10]}}, b"unrun study with no scores"),
            ({"evaluation": {"status": "unrun", "scores": []}}, b"requires a structured plan"),
            ({"bindings": [{"registrar": {"path": "AGENTS.md"}, "source": {"path": "AGENTS.md"},
                            "role": "governing", "reason": "Fixture root guidance.", "exposure": "injected"}]},
             b"Observed exposure requires a detached evidence file"),
        ]:
            with self.subTest(change=change):
                self.add_review(output, **change)
                report = self.validate(output)
                self.assertEqual(report.returncode, 2)
                self.assertIn(error, report.stdout)
        self.add_review(output, **valid)
        plan = output / "EVALUATION-PLAN.md"
        plan.write_text(plan.read_text().replace("| Full | Unrun |", "| Full | 10/10 |"))
        report = self.validate(output)
        self.assertEqual(report.returncode, 2)
        self.assertIn(b"unrun scorecard", report.stdout)
        inventory = output / "inventory.json"
        altered = json.loads(inventory.read_bytes())
        altered["bytes_hashed"] += 1
        inventory.write_text(json.dumps(altered))
        self.add_review(output)
        report = self.validate(output)
        self.assertEqual(report.returncode, 2)
        self.assertIn(b"Inventory file counts or hashed byte totals do not agree", report.stdout)

    def test_skill_scope_can_cite_governing_bytes_without_screening_a_sibling_skill(self):
        self.git("init", "-q")
        target = self.repo / "skills/one"
        sibling = self.repo / "skills/two"
        for directory in (target, sibling):
            directory.mkdir(parents=True)
            (directory / "SKILL.md").write_text("Use the ancestor rules.\n")
        self.git("add", "--force", "AGENTS.md", "skills")
        result, output = self.inventory(target)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["git"]["tracked_paths"], 1)
        self.assertEqual([row["repo_path"] for row in data["files"]], ["skills/one/SKILL.md"])
        governing = (self.repo / "AGENTS.md").read_bytes()
        self.add_review(output, additional_sources=[{"path": "AGENTS.md", "size_bytes": len(governing),
                                                    "sha256": hashlib.sha256(governing).hexdigest(),
                                                    "reason": "Governs the selected skill directory."}],
                        coverage={"status": "complete", "screened": ["AGENTS.md", "skills/one/SKILL.md"], "gaps": []})
        self.add_report(output)
        self.assertEqual(self.validate(output).returncode, 0)
        (self.repo / "AGENTS.md").write_text("An unrelated edit after the audit.\n")
        invalid = self.validate(output)
        self.assertEqual(invalid.returncode, 2)
        self.assertIn(b"Referenced source changed", invalid.stdout)

    def test_skill_inventory_covers_only_selected_subtree_and_identifies_ancestors(self):
        skills = self.repo / "skills"
        target = skills / "one"
        other = skills / "two"
        for skill in (target, other):
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("Fixture instructions")
        (skills / "AGENTS.md").write_text("Instructions for AI agents working in skills")
        before = snapshot(self.repo)
        result, output = self.inventory(target)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["scope"], "skill")
        self.assertEqual(data["governing_directories"], [str(self.repo), str(skills)])
        self.assertEqual([row["path"] for row in data["files"]], ["SKILL.md"])
        rejected, _ = self.inventory(target, label="project/inside-repo")
        self.assertEqual(rejected.returncode, 2, rejected.stdout + rejected.stderr)
        self.assertEqual(before, snapshot(self.repo))

    def test_default_writes_to_a_new_private_detached_directory(self):
        env = {**os.environ, "HOME": str(self.root), "USERPROFILE": str(self.root)}
        result = subprocess.run([sys.executable, "-I", "-B", "-S", str(SCRIPT), "audit-agent-instructions",
                                 "--target", str(self.repo)], cwd=self.repo, env=env, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = Path(json.loads(result.stdout)["output"])
        self.assertEqual(output.parent, self.root)
        self.assertTrue((output / "inventory.json").is_file())

    def test_incomplete_budget_and_symlink_are_disclosed(self):
        external = self.root / "outside.md"
        external.write_bytes(b"not in scope")
        (self.repo / "referenced.md").symlink_to(external)
        result, output = self.inventory(self.repo, "--max-file-bytes", 8)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["coverage"], "incomplete")
        rows = {row["path"]: row for row in data["files"]}
        self.assertNotIn("sha256", rows["referenced.md"])
        self.assertEqual(rows["referenced.md"]["status"], "not_followed")
        self.assertIsNone(rows["AGENTS.md"]["sha256"])
        self.assertEqual(rows["AGENTS.md"]["size_bytes"], (self.repo / "AGENTS.md").stat().st_size)

    def test_portable_and_plugin_routes_share_the_same_packaged_procedure_and_inventory(self):
        spec = importlib.util.spec_from_file_location("release", ROOT / "tools" / "build_release.py")
        release = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(release)
        runtime = release.runtime_files()
        plugin = release.plugin_files(runtime)
        scope_root = self.root / "staged"
        portable = scope_root / "standalone/skill-builder"
        plugin_root = scope_root / "plugin"
        for root, payload in ((portable, runtime), (plugin_root, plugin)):
            # Stage only text and the helper. The inventory is independent of the knowledge ZIP.
            for name, data in payload.items():
                if name.endswith((".md", "skill_builder.py", "instruction_audit.py")):
                    dest = root / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
        adapter = plugin_root / release.INSTRUCTION_AUDIT_ENTRY
        native_route = re.search(r"`(\.\./[^`]+\.md)`", adapter.read_text()).group(1)
        general = portable / "commands/skill-builder-audit.md"
        general_route = re.search(r"\[audit-agent-instructions\]\(([^)]+)\)", general.read_text()).group(1)
        reports = []
        procedures = [(adapter.parent / native_route).resolve(), (general.parent / general_route).resolve()]
        for i, procedure in enumerate(procedures):
            self.assertTrue(procedure.is_file())
            result, output = self.inventory(self.repo, script=procedure.parents[1] / "scripts/skill_builder.py",
                                            label=f"route-{i}")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            reports.append((output / "inventory.json").read_bytes())
        self.assertEqual(procedures[0].read_bytes(), procedures[1].read_bytes())
        self.assertEqual(*reports)
