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
        self.marker = self.root / "executed"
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
        inventory = json.loads(raw)
        rows = inventory["files"] + inventory.get("scoped_sources", [])
        for extra in overrides.get("additional_sources", []):
            rows.append({**extra, "repo_path": extra["path"], "text_candidate": True, "status": "hashed"})
        reference = {"path": "AGENTS.md", "lines": [2, 2]}
        sections = []
        for row in rows:
            path = row["repo_path"]
            if row.get("text_candidate") and row.get("canonical_path", path) == path:
                sections.append({"source": {"path": path},
                                 "audience": "agent" if path == "AGENTS.md" else "non_instruction",
                                 "reason": "The fixture defines the audience for these bytes."})
        bindings = [{"registrar": row["registrar"], "source": row["source"], "reason": "The fixture defines this binding.",
                     "role": "governing" if row["role"] == "governing_candidate" else "registered", "exposure": "discovered"}
                    for row in inventory["bindings"] if row["availability"] == "available" and row["role"] in {
                        "governing_candidate", "registered_skill", "registered_projection"}]
        review = {"inventory_sha256": hashlib.sha256(raw).hexdigest(),
                  "coverage": {"status": "complete", "screened": [row["repo_path"] for row in rows if row.get("text_candidate")],
                               "gaps": [], "non_text": [{"path": row["repo_path"], "reason": "The fixture is a binary asset."}
                                                        for row in rows if row["status"] == "hashed" and not row.get("text_candidate")]},
                  "sections": sections,
                  "bindings": bindings, "claims": [{"source": reference, "claim": "Use UTF-8.", "disposition": "judgment",
                                              "evidence": {"reason": "The fixture names the encoding.",
                                                           "sources": [], "decision": "Encoding of the name.",
                                                           "candidate": "Encode names as UTF-8."}}],
                  "evaluation": {"status": "unrun", "scores": [], "plan": {
                      "tasks": [], "blocked_reason": "The fixture supplies no representative task.",
                  }}}
        if "bindings" in overrides:
            review["bindings"] = bindings + [row for row in overrides.pop("bindings") if row not in bindings]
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

    def test_large_audit_preserves_late_source_and_detached_evidence(self):
        with (self.repo / "00-earlier.bin").open("wb") as payload:
            payload.truncate(129 * 1024 * 1024)
        source = self.repo / "AGENTS.md"
        source.write_bytes(b"# Agent instructions\n" + b"x" * (17 * 1024 * 1024) + b"\nUse UTF-8.\n")
        result, workspace = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        inventory = json.loads((workspace / "inventory.json").read_bytes())
        self.assertEqual(inventory["coverage"], "complete_within_declared_exclusions")
        self.assertIsNone(inventory["limits"]["max_file_bytes"])
        self.assertIsNone(inventory["limits"]["max_total_bytes"])
        rows = {row["path"]: row for row in inventory["files"]}
        self.assertEqual(rows["00-earlier.bin"]["size_bytes"], 129 * 1024 * 1024)
        self.assertFalse(rows["00-earlier.bin"]["text_candidate"])
        self.assertEqual(rows["AGENTS.md"]["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertTrue(rows["AGENTS.md"]["text_candidate"])

        review = self.add_review(workspace)
        review["claims"][0]["source"]["lines"] = [3, 3]
        (workspace / "review.json").write_text(json.dumps(review))
        self.add_report(workspace)
        with (workspace / "EVIDENCE.md").open("ab") as evidence:
            evidence.write(b"x" * (17 * 1024 * 1024))
            evidence.write(f"\n\n[Late instruction]({source}:3)\n".encode())
        verified = self.validate(workspace)
        self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
        self.assertEqual(json.loads(verified.stdout)["outcome"], "report_validated")

    def test_explicit_total_limit_surfaces_only_scoped_file_omission(self):
        skill = self.repo / "example"
        skill.mkdir()
        (skill / "SKILL.md").write_text("Read the supplied text.\n")
        result, workspace = self.inventory(skill, "--scope", "skill", "--repository-root", self.repo, "--max-total-bytes", "32")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        inventory = json.loads((workspace / "inventory.json").read_bytes())
        self.assertEqual(inventory["coverage"], "incomplete")
        self.assertEqual(inventory["omissions"], [])
        gap = next(row for row in inventory["bindings"] if row.get("coverage_gap"))
        self.assertEqual(gap["source"]["path"], "AGENTS.md")
        self.assertEqual(gap["available_bytes"], 32 - (skill / "SKILL.md").stat().st_size)

    def test_evaluation_plan_renders_evidence_and_rejects_incomplete_inputs_or_markdown_edits(self):
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)
        task = {
            "name": "Inspect an encoded name",
            "source": {"path": "AGENTS.md", "lines": [2, 2]},
            "request": "Verify the expected encoded result.",
            "rubric": [{"check": "Matches expected UTF-8 bytes", "points": 10}],
            "hard_gates": ["The target remains unchanged"],
            "native_routing": {"not_applicable": "This fixture has no native skill route."},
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

    def test_legacy_review_stays_readable_and_needs_new_inventory_for_finalization(self):
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)
        inventory = output / "inventory.json"
        data = json.loads(inventory.read_bytes())
        del data["evaluation_plan_version"]
        del data["claim_review_version"]
        inventory.write_text(json.dumps(data))
        self.add_review(output, evaluation={"status": "unrun", "scores": []})
        self.add_report(output)
        result = self.validate(output)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(b"new inventory with section-level coverage", result.stdout)

    def test_complete_review_accounts_for_agent_claims_and_mixed_sections(self):
        (self.repo / "AGENTS.md").write_text(
            "# Agent instructions\nUse UTF-8.\n\n# Human examples\nCopy an example.\n\n# Reserved agent notes\n")
        _, output = self.inventory(self.repo)
        valid = self.add_review(output)
        valid["sections"][0]["source"]["lines"] = [1, 2]
        valid["sections"].append({"source": {"path": "AGENTS.md", "lines": [4, 5]},
                                  "audience": "human", "reason": "These lines are examples for contributors."})
        valid["sections"].append({"source": {"path": "AGENTS.md", "lines": [7, 7]},
                                  "audience": "agent", "reason": "The heading reserves space for agent instructions.",
                                  "no_claims": "The section contains only its heading."})
        self.add_review(output, **valid)
        self.add_report(output)
        self.assertEqual(self.validate(output).returncode, 0)
        missing_span = deepcopy(valid)
        missing_span["sections"].pop()
        blanket = deepcopy(valid)
        blanket["sections"] = []
        generic = deepcopy(valid)
        del generic["claims"][0]["evidence"]["candidate"]
        human_claim = deepcopy(valid)
        human_claim["claims"][0]["source"]["lines"] = [5, 5]
        for review, error in [
            ({**valid, "claims": []}, b"needs claims or a reason it has none"),
            (blanket, b"needs a section assessment for AGENTS.md"),
            (missing_span, b"leaves unclassified lines in AGENTS.md"),
            (generic, b"decision it affects and concise candidate wording"),
            (human_claim, b"must belong to a section with agent-facing claims"),
        ]:
            with self.subTest(error=error):
                self.add_review(output, **review)
                result = self.validate(output)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn(error, result.stdout)
    def test_preserved_claim_needs_an_active_marker_citation(self):
        (self.repo / "AGENTS.md").write_text(
            "# Agent rules\nKeep the source policy.\n```markdown\n**PRESERVE AS PROSE**\n```\n\n**PRESERVE AS PROSE**\n")
        _, output = self.inventory(self.repo)
        valid = self.add_review(output)
        claim = valid["claims"][0]
        claim["disposition"] = "preserved"
        claim["evidence"] = {"reason": "The source marks the policy for retention.", "sources": []}
        self.add_review(output, **valid)
        self.assertIn(b"needs a line citation", self.validate(output, "--coverage-only").stdout)
        claim["evidence"]["marker"] = {"path": "AGENTS.md", "lines": [4, 4]}
        self.add_review(output, **valid)
        self.assertIn(b"must cite an active preservation marker", self.validate(output, "--coverage-only").stdout)
        claim["evidence"]["marker"]["lines"] = [7, 7]
        self.add_review(output, **valid)
        self.add_report(output)
        self.assertEqual(self.validate(output).returncode, 0)

    def test_json_pointer_addresses_dotted_and_escaped_keys_and_reports_the_locator(self):
        (self.repo / "plugin.json").write_text(json.dumps({
            "extensions": {"com.openai": {"a/b~c": ["A prompt"]}},
            "legacy": ["A prompt"],
        }))
        _, output = self.inventory(self.repo)
        valid = self.add_review(output)
        citations = valid["claims"][0]["evidence"]["sources"]
        citations.extend([
            {"path": "plugin.json", "pointer": "/extensions/com.openai/a~1b~0c/0"},
            {"path": "plugin.json", "field": "legacy.00"},
        ])
        self.add_review(output, **valid)
        self.add_report(output)
        self.assertEqual(self.validate(output).returncode, 0)
        for pointer, error in [
            ("/extensions/com.openai/a~1b~0c/1", b"Cited JSON field does not exist"),
            ("/extensions/com.openai/a~1b~0c/00", b"Cited JSON field does not exist"),
            ("/extensions/com.openai/~2", b"Invalid JSON Pointer"),
        ]:
            with self.subTest(pointer=pointer):
                citations[0]["pointer"] = pointer
                self.add_review(output, **valid)
                result = self.validate(output)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn(error, result.stdout)
                self.assertIn(f"plugin.json JSON Pointer '{pointer}'".encode(), result.stdout)

    def test_native_routing_plan_uses_neutral_requests_and_evidence_bound_read_order(self):
        _, output = self.inventory(self.repo)
        passage = {"path": "AGENTS.md", "lines": [2, 2]}
        trigger = {"path": "setup.py", "lines": [1, 1]}
        task = {"name": "Verify encoded output", "source": trigger, "request": "Verify encoded output.",
                "rubric": [{"check": "Matches the expected result", "points": 10}],
                "hard_gates": ["The target remains unchanged"],
                "native_routing": {"checks": [{"passage": passage, "trigger": trigger, "expect": "read_after"}]}}
        evaluation = {"status": "unrun", "scores": [], "plan": {
            "tasks": [task], "leak_probes": ["Check alternate copies"], "minimum_gain": 2,
        }}
        self.add_review(output, evaluation=evaluation)
        self.add_report(output)
        plan = (output / "EVALUATION-PLAN.md").read_text()
        self.assertIn("9 total", plan)
        self.assertIn("6 native sessions total", plan)
        self.assertIn("Read AGENTS.md, lines 2–2 after evidence from setup.py, lines 1–1 has been returned.", plan)
        self.assertIn("Score routing checks independently of blinded answer quality.", plan)
        for field, value, error in [
            ("request", "Use $ci-health to verify encoded output.", b"needs a skill-neutral request"),
            ("native_routing", {"checks": [{"passage": passage, "expect": "read_after"}]}, b"with trigger"),
            ("native_routing", {"checks": [{"passage": passage, "trigger": passage, "expect": "read_after"}]},
             b"needs a distinct trigger citation"),
        ]:
            with self.subTest(field=field, error=error):
                invalid = deepcopy(evaluation)
                invalid["plan"]["tasks"][0][field] = value
                self.add_review(output, evaluation=invalid)
                result = self.validate(output)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn(error, result.stdout)

    def test_repository_without_a_skill_gets_byte_inventory_and_never_runs_target(self):
        (self.repo / ".git/hooks").mkdir(parents=True)
        (self.repo / ".git/hooks/post-checkout").write_text(f'#!/bin/sh\ntouch "{self.marker}"\n')
        (self.repo / ".git/hooks/post-checkout").chmod(0o755)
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
        for name in ("skill_builder.py", "instruction_audit.py", "audit_coverage.py"):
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
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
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

    def test_ignored_omission_blocks_completion_even_with_complete_tracked_coverage(self):
        self.git("init", "-q")
        (self.repo / ".gitignore").write_text(".local\n")
        (self.repo / ".local").symlink_to(self.root / "outside")
        self.git("add", "--force", "AGENTS.md", ".gitignore")
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        review = self.add_review(output)
        review["coverage"].update(status="partial", gaps=["The ignored local path could not be reviewed."])
        (output / "review.json").write_text(json.dumps(review))
        self.add_report(output)
        before = snapshot(self.repo)
        report = self.validate(output)
        self.assertEqual(report.returncode, 1, report.stdout + report.stderr)
        self.assertEqual(json.loads(report.stdout)["outcome"], "audit_incomplete")
        self.assertIn(b"Unreviewed path: .local", report.stdout)
        self.assertIn(b"Tracked coverage is complete (2/2). Filesystem coverage is incomplete.",
                      self.validate(output, "--coverage-only").stdout)
        self.assertEqual(before, snapshot(self.repo))

    def test_complete_report_rejects_missing_evidence(self):
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.add_review(output)
        self.add_report(output)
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

    def test_final_rejects_new_files_and_unknown_instruction_encoding(self):
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.add_review(output)
        self.add_report(output)
        self.assertEqual(self.validate(output).returncode, 0)
        late = self.repo / "CLAUDE.md"
        late.write_bytes("Review the résumé.".encode("latin-1"))
        stale = self.validate(output)
        self.assertEqual(stale.returncode, 2, stale.stdout)
        self.assertIn(b"changed since preparation", stale.stdout)
        self.assertIn(b"CLAUDE.md", stale.stdout)
        _, fresh = self.inventory(self.repo, label="fresh")
        self.add_review(fresh)
        unknown = self.validate(fresh, "--coverage-only")
        self.assertEqual(unknown.returncode, 2, unknown.stdout)
        self.assertIn(b"Instruction text is not decodable: CLAUDE.md", unknown.stdout)

    def test_final_rejects_unavailable_git_and_unresolved_claim(self):
        _, output = self.inventory(self.repo)
        review = self.add_review(output)
        review["claims"][0]["disposition"] = "unresolved"
        (output / "review.json").write_text(json.dumps(review))
        result = self.validate(output)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(b"Unresolved claim in AGENTS.md", result.stdout)
        (self.repo / ".git").mkdir()
        _, unknown = self.inventory(self.repo, label="no-index")
        self.add_review(unknown)
        result = self.validate(unknown)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(b"Git index coverage could not be verified", result.stdout)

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
        self.assertEqual([row["repo_path"] for row in data["scoped_sources"]], ["AGENTS.md"])
        self.add_review(output)
        self.add_report(output)
        self.assertEqual(self.validate(output).returncode, 0)
        (self.repo / "AGENTS.md").write_text("An unrelated edit after the audit.\n")
        invalid = self.validate(output)
        self.assertEqual(invalid.returncode, 2)
        self.assertIn(b"Referenced source changed", invalid.stdout)

    def test_single_skill_discovers_registered_projection_and_rejects_false_aliases(self):
        original = "skills/one/SKILL.md"
        guide = "skills/one/guide.md"
        manifest = "dist/local/.codex-plugin/plugin.json"
        projected = "dist/local/published-skills/one/SKILL.md"
        divergent = "dist/local/published-skills/one/guide.md"
        files = {
            original: "Agent instructions.\n", guide: "Original guide.\n",
            "skills/two/SKILL.md": "Sibling.\n",
            "skills/AGENTS.override.md": "Scoped rules.\n",
            ".agents/plugins/marketplace.json": json.dumps({"plugins": [
                {"source": {"source": "local", "path": "./dist/local"}}, {"source": "./"},
            ]}),
            ".gitignore": "dist/\n",
            manifest: json.dumps({"skills": "./published-skills/"}),
            projected: "Agent instructions.\n", divergent: "Staged variant.\n",
            "dist/local/published-skills/two/SKILL.md": "Staged sibling.\n",
        }
        for path, text in files.items():
            member = self.repo / path
            member.parent.mkdir(parents=True, exist_ok=True)
            member.write_text(text)
        before = snapshot(self.repo)
        result, output = self.inventory(self.repo / "skills/one", "--repository-root", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)
        inventory = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual({row["repo_path"] for row in inventory["files"]}, {original, guide})
        scoped = {row["repo_path"] for row in inventory["scoped_sources"]}
        self.assertEqual(scoped, {"AGENTS.md", "skills/AGENTS.override.md", ".agents/plugins/marketplace.json",
                                 manifest, projected, divergent})
        bindings = {row["source"]["path"]: row for row in inventory["bindings"]}
        self.assertEqual(bindings[projected]["canonical"], {"path": original})
        self.assertTrue(bindings[projected]["same_bytes"])
        self.assertEqual(bindings[divergent]["canonical"], {"path": divergent})
        self.assertFalse(bindings[divergent]["same_bytes"])
        supplement = "manual-copy.md"
        contents = (self.repo / divergent).read_bytes()
        (self.repo / supplement).write_bytes(contents)
        valid = self.add_review(output, additional_sources=[{
            "path": supplement, "size_bytes": len(contents), "sha256": hashlib.sha256(contents).hexdigest(),
            "reason": "An additional path adopted by repository rules.", "canonical_path": divergent,
        }])
        self.add_report(output)
        self.assertEqual(self.validate(output).returncode, 0)
        valid["additional_sources"][0]["canonical_path"] = guide
        self.add_review(output, **valid)
        result = self.validate(output)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(b"Projection manual-copy.md must be byte-identical", result.stdout)
        (self.repo / supplement).unlink()
        self.assertEqual(before, snapshot(self.repo))

        projected_file = self.repo / projected
        outside = self.root / "outside.md"
        outside.write_text("Agent instructions.\n")
        projected_file.unlink()
        projected_file.symlink_to(outside)
        before = snapshot(self.repo)
        result, output = self.inventory(self.repo / "skills/one", "--repository-root", self.repo, label="symlink-projection")
        self.assertEqual(result.returncode, 1, result.stdout)
        inventory = json.loads((output / "inventory.json").read_bytes())
        self.assertNotIn(projected, {row["repo_path"] for row in inventory["scoped_sources"]})
        blocked = next(row for row in inventory["bindings"] if row["source"]["path"] == projected)
        self.assertEqual(blocked["availability"], "unavailable")
        self.assertIsNone(blocked["sha256"])
        self.assertEqual(before, snapshot(self.repo))

    def test_skill_inventory_covers_only_selected_subtree_and_identifies_ancestors(self):
        skills = self.repo / "skills"
        target = skills / "one"
        other = skills / "two"
        for skill in (target, other):
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("Fixture instructions")
        (skills / "AGENTS.md").write_text("Instructions for AI agents working in skills")
        before = snapshot(self.repo)
        result, output = self.inventory(target, "--repository-root", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["scope"], "skill")
        self.assertEqual(data["governing_directories"], [str(self.repo), str(skills)])
        self.assertEqual([row["path"] for row in data["files"]], ["SKILL.md"])
        rejected, _ = self.inventory(target, "--repository-root", self.repo, label="project/inside-repo")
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
                if name.endswith((".md", "skill_builder.py", "instruction_audit.py", "audit_coverage.py")):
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
