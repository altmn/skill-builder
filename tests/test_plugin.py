"""Observable upload inventory and malformed-metadata checks; no portal claims."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("plugin_release", ROOT / "tools/build_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class PluginPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = release.plugin_files(release.runtime_files())

    def changed(self, mutate):
        files = self.payload.copy()
        manifest = json.loads(files["plugin.json"])
        mutate(manifest)
        files["plugin.json"] = json.dumps(manifest).encode()
        return files

    def test_upload_inventory_is_exact_and_kb_is_preserved(self):
        self.assertEqual(set(self.payload), {"plugin.json", "LICENSE.md", "NOTICE.md",
                                            "skills/audit-agent-instructions/SKILL.md"}
                         | release.PLUGIN_ASSETS
                         | {"skills/skill-builder/" + n for n in release.runtime_files()})
        self.assertEqual(release.validate_plugin(self.payload)["outcome"], "passed")
        self.assertEqual(release.digest(self.payload["skills/skill-builder/references/knowledge-base.zip"]),
                         release.EXPECTED_KB_HASH)

    def test_wrong_version_and_nonobject_metadata_are_refused(self):
        with self.assertRaisesRegex(ValueError, "identity/version"):
            release.validate_plugin(self.changed(lambda m: m.update(version="99.0.0")))
        for value in ([], None, {"extensions": None}):
            files = self.payload.copy()
            files["plugin.json"] = json.dumps(value).encode()
            with self.assertRaises(ValueError):
                release.validate_plugin(files)

    def test_listing_limits_and_duplicate_prompts_are_refused(self):
        for change in ({"shortDescription": "x" * 31},
                       {"defaultPrompt": ["Same prompt", "Same   prompt"]},
                       {"defaultPrompt": ["First line\nSecond line"]},
                       {"termsOfServiceURL": "https://github.com/altmn/skill-builder-elsewhere"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                release.validate_plugin(self.changed(lambda m: m["extensions"]["com.openai"]["interface"].update(change)))

    def test_integrations_and_missing_executor_declaration_are_refused(self):
        for change in ({"apps": "./.app.json"}, {"requires_local_executor": False}, {"hooks": "./hooks/hooks.json"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                release.validate_plugin(self.changed(lambda m: m["extensions"]["com.openai"].update(change)))

    def test_unrelated_traversal_and_colliding_members_are_refused(self):
        for name in (".app.json", "validation/private.log", "skills/skill-builder/../escape", "skills/skill-builder/skill.md"):
            files = self.payload.copy()
            files[name] = b"inert fixture"
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.validate_plugin(files)

    def test_runtime_navigation_requires_packaged_targets_and_anchors(self):
        entrypoint = "skills/skill-builder/SKILL.md"
        for target in ("references/missing.md", "references/cli.md#missing-section", "../../LICENSE.md"):
            files = self.payload.copy()
            files[entrypoint] += f"\n[Local resource]({target})\n".encode()
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "runtime link"):
                release.validate_plugin(files)

    def test_runtime_modes_must_remain_linked_from_entrypoint(self):
        entrypoint = "skills/skill-builder/SKILL.md"
        files = self.payload.copy()
        files[entrypoint] = files[entrypoint].replace(b"](commands/skill-builder-audit.md)", b"](references/cli.md)")
        with self.assertRaisesRegex(ValueError, "runtime mode"):
            release.validate_plugin(files)

    def test_instruction_audit_routes_cannot_be_dropped_from_the_plugin(self):
        entry = "skills/audit-agent-instructions/SKILL.md"
        general = "skills/skill-builder/commands/skill-builder-audit.md"
        without_entry = self.payload.copy()
        del without_entry[entry]
        with self.assertRaisesRegex(ValueError, "Missing required plugin payload"):
            release.validate_plugin(without_entry)
        for name, route in ((entry, b"../skill-builder/commands/audit-agent-instructions.md"),
                            (general, b"[audit-agent-instructions](audit-agent-instructions.md)")):
            self.assertIn(route, self.payload[name])
            files = {**self.payload, name: self.payload[name].replace(route, b"audit instructions")}
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "instruction audit route"):
                release.validate_plugin(files)

    def test_markdown_examples_cannot_supply_a_required_route(self):
        entrypoint = "skills/skill-builder/SKILL.md"
        route = b"[skill-builder-audit](commands/skill-builder-audit.md)"
        self.assertIn(route, self.payload[entrypoint])
        without_audit = self.payload[entrypoint].replace(route, b"Audit")
        for example in (b"~~~markdown\n" + route + b"\n~~~", b"`" + route + b"`",
                        b"<!-- " + route + b" -->", b"    " + route):
            with self.subTest(example=example), self.assertRaisesRegex(ValueError, "runtime mode"):
                release.validate_plugin({**self.payload, entrypoint: without_audit + b"\n" + example + b"\n"})

    def test_runtime_links_resolve_reference_definitions_and_ignore_examples(self):
        entrypoint = "skills/skill-builder/SKILL.md"
        route = b"[skill-builder-audit](commands/skill-builder-audit.md)"
        document = self.payload[entrypoint].replace(route, b"[skill-builder-audit][AUDIT route]")
        document += (b"\n[audit route]: <commands/skill-builder-audit.md> \"Audit\"\n"
                     b"[unused]: missing-unused.md\n\n"
                     b"[CLI](<references/cli.md#knowledge-base-commands>)\n\n"
                     b"```markdown\n[example](missing-example.md)\n```\n"
                     b"\n`[example](missing-inline.md)`\n")
        self.assertEqual(release.validate_plugin({**self.payload, entrypoint: document})["outcome"], "passed")

        for addition in (b"\n[Actual link][unused]\n", b"\n[Missing heading](#example-heading)\n"
                         b"\n```markdown\n## Example heading\n```\n"):
            with self.subTest(addition=addition), self.assertRaisesRegex(ValueError, "runtime link"):
                release.validate_plugin({**self.payload, entrypoint: document + addition})

    def test_runtime_package_requires_workflow_templates(self):
        for name in ("ABLATION", "PLAN", "REVIEW"):
            files = self.payload.copy()
            del files[f"skills/skill-builder/assets/evaluation/{name}.md.template"]
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "evaluation template"):
                release.validate_plugin(files)

    def test_missing_bad_and_nonsquare_icons_are_refused(self):
        for mode in ("missing", "bad", "nonsquare"):
            files = self.payload.copy()
            if mode == "missing":
                files.pop("assets/icon.png")
            elif mode == "bad":
                files["assets/icon.png"] = b"not a PNG"
            else:
                data = bytearray(files["assets/icon.png"])
                data[20:24] = (300).to_bytes(4, "big")
                files["assets/icon.png"] = bytes(data)
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                release.validate_plugin(files)

    def test_packaged_runtime_creates_and_audits_another_skill_without_executing_it(self):
        with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as folder:
            root = Path(folder)
            release.make_zip(root / "plugin.zip", "skill-builder", self.payload, "openai-plugin")
            with zipfile.ZipFile(root / "plugin.zip") as archive:
                archive.extractall(root / "unpacked")
            runtime = root / "unpacked/skill-builder/skills/skill-builder"
            self.assertFalse((runtime / "tools").exists())
            script = runtime / "scripts/skill_builder.py"
            created = root / "created"
            result = subprocess.run([sys.executable, "-I", "-B", str(script), "skill-builder-create",
                                     "--name", "publication-note-extractor", "--description",
                                     "Extract decisions from explicitly supplied local notes.",
                                     "--profile", "instruction", "--output", str(created)],
                                    cwd=root, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            subject = created / "skills/publication-note-extractor"
            marker = root / "should-not-run"
            (subject / "setup.py").write_text("from pathlib import Path\nPath(" + repr(str(marker)) + ").touch()\n")
            before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in subject.iterdir()}
            outputs = [(created, "create")]
            # Always force the missing-parser path, even inside a provisioned venv.
            modes = [True, False] if importlib.util.find_spec("yaml") else [True]
            for no_site in modes:
                audited = root / ("audited-blocked" if no_site else "audited-format-checked")
                flags = ["-I", "-B"] + (["-S"] if no_site else [])
                result = subprocess.run([sys.executable, *flags, str(script), "skill-builder-audit",
                                         "--target", str(subject), "--profile", "instruction", "--output", str(audited)],
                                        cwd=root, capture_output=True, timeout=45)
                self.assertEqual(result.returncode, 2 if no_site else 0, result.stdout + result.stderr)
                summary = json.loads(result.stdout)
                saved = json.loads((audited / "summary.json").read_text())
                self.assertEqual(saved, {name: value for name, value in summary.items() if name != "schema_version"})
                self.assertEqual(summary["static_checks"], "blocked" if no_site else "passed")
                checks = json.loads((audited / "static-checks.json").read_text())
                self.assertEqual(checks["outcome"], summary["static_checks"])
                if no_site:
                    self.assertIn("PyYAML is unavailable", checks["reason"])
                self.assertFalse(summary["target_code_executed"])
                self.assertFalse(summary["release_ready"])
                self.assertEqual(summary["audit_verdict"], "inconclusive")
                self.assertFalse(marker.exists())
                self.assertEqual(before, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in subject.iterdir()})
                outputs.append((audited, "audit"))
            for output, mode in outputs:
                review = json.loads((output / "evaluation-review.json").read_text())
                self.assertEqual(review["mode"], mode)
                self.assertFalse(review["semantic_review_performed"])
                self.assertTrue(all(i["outcome"] == "not_run" for i in review["items"]))


if __name__ == "__main__":
    unittest.main()
