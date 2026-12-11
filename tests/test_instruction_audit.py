"""Read-only instruction inventory and shared packaged route contracts."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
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

    def test_repository_without_a_skill_gets_byte_inventory_and_never_runs_target(self):
        (self.repo / "conventions").write_bytes("rules for AI agents\n".encode("utf-16"))
        (self.repo / "artifact.bin").write_bytes(b"\x00\xff\x01")
        before = snapshot(self.repo)
        result, output = self.inventory(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads((output / "inventory.json").read_bytes())
        self.assertEqual(data["scope"], "repository")
        self.assertEqual(data["audience_review"], "not_run")
        rows = {row["path"]: row for row in data["files"]}
        self.assertEqual(rows["AGENTS.md"]["size_bytes"], (self.repo / "AGENTS.md").stat().st_size)
        self.assertTrue(rows["conventions"]["text_candidate"])
        self.assertFalse(rows["artifact.bin"]["text_candidate"])
        self.assertEqual(before, snapshot(self.repo))
        self.assertFalse(self.marker.exists())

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
                if name.endswith((".md", "skill_builder.py")):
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
