"""Read-only coverage, instruction bindings, and detached report validation."""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from urllib.parse import unquote
import uuid


GIT_TIMEOUT = 15
MARKETPLACES = {".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"}
GOVERNING_FILES = ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md", ".claude/CLAUDE.md")
CLAIM_REVIEW_VERSION = 1
EVALUATION_PLAN_VERSION = 2
PRESERVATION_MARKER = "**PRESERVE AS PROSE**"
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
SKILL_SELECTOR = re.compile(r"(?<![\w$])\$[a-z][\w:-]*")
DECLARED_EXCLUSION = "explicit_development_or_git_metadata_exclusion"
UNRUN = "The study is unrun."
CONDITIONS = {
    "Full": "Current instructions and skills.",
    "Domain-only": "Only the instructions relevant to the subject's domain.",
    "Minimal": "Minimal root instructions with no extra instruction exposure.",
}
REPLICATES = 3
SCORECARD = "\n".join(["| Condition | Outcome |", "| --- | --- |",
                       *(f"| {name} | Unrun |" for name in CONDITIONS)])
LOCAL_LINK = re.compile(r"(?<!!)(?<!\\)\[[^\]\n]+\]\((?:<([^<>\n]+)>|([^\s()]+))\)")


class AuditError(ValueError):
    """A safe, actionable audit contract failure."""


def require(ok, message):
    if not ok:
        raise AuditError(message)


def object_value(value, label):
    require(isinstance(value, dict), f"Expected a JSON object for {label}.")
    return value


def array_value(value, label):
    require(isinstance(value, list), f"Expected an array for {label}.")
    return value


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def plan_text(value, label):
    require(nonblank(value) and value == value.strip() and value.splitlines() == [value],
            f"Enter a single line for {label}.")
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", value)


def marker_lines(lines):
    fence = ""
    for number, line in enumerate(lines, 1):
        match = FENCE.fullmatch(line)
        if match:
            delimiter, suffix = match.groups()
            if not fence:
                fence = delimiter
            elif delimiter.startswith(fence) and not suffix.strip():
                fence = ""
        elif not fence:
            content = line.lstrip(" ")
            if len(line) - len(content) < 4 and content.rstrip(" \t") == PRESERVATION_MARKER:
                yield number


def git_command(root):
    # Avoid inherited Git overrides and any Git executable supplied by the target.
    trusted_path = os.pathsep.join(path for path in os.get_exec_path()
                                  if Path(path).is_absolute() and not Path(path).resolve().is_relative_to(root))
    git = shutil.which("git", path=trusted_path) if trusted_path else None
    if not git or Path(git).resolve().is_relative_to(root):
        return None, None
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS="0",
               GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    cmd = [git, "--no-pager", "--no-optional-locks", "-c", "core.fsmonitor=false",
           "-c", f"core.hooksPath={os.devnull}", "-C", str(root)]
    return cmd, env


def index_bytes(cmd, env):
    result = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=GIT_TIMEOUT)
    return result.stdout if result.returncode == 0 else None


def nul_paths(raw):
    return [os.fsdecode(path) for path in raw.rstrip(b"\0").split(b"\0") if path]


def material_omission(row):
    return row["reason"] != DECLARED_EXCLUSION or PurePosixPath(row["path"]).name != ".git"


def git_coverage(root, target, git_root, inventory, max_entries):
    result = {"status": "not_applicable" if git_root is None else "unavailable", "head": None,
              "tracked_paths": None, "hashed_tracked_paths": None, "gaps": [], "ignore_status": "unavailable"}
    if git_root != root or (root / ".git").is_symlink():
        return result, {}, set()
    cmd, env = git_command(root)
    if cmd is None:
        return result, {}, set()
    relative = target.relative_to(root).as_posix()
    try:
        raw = index_bytes([*cmd, "--literal-pathspecs", "ls-files", "--full-name", "--stage", "-z", "--", relative], env)
        if raw is None:
            return result, {}, set()
        tracked = {}
        for record in nul_paths(raw):
            metadata, path = record.split("\t", 1)
            mode, _, stage = metadata.split()
            # A conflict can have multiple entries for one path. Only regular stage-zero files count as hashed.
            tracked[path] = mode if stage == "0" else "unmerged"
            if max_entries is not None and len(tracked) > max_entries:
                return result, {}, set()
        head = index_bytes([*cmd, "rev-parse", "--verify", "HEAD"], env)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return result, {}, set()
    if head is not None and re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?\n", head):
        result["head"] = head.decode("ascii").strip()
    rows = {row["repo_path"]: row for row in inventory["files"]}
    for path, mode in sorted(tracked.items()):
        row = rows.get(path)
        if mode not in {"100644", "100755"}:
            reason = {"120000": "tracked_symlink", "160000": "submodule", "unmerged": "unmerged"}.get(mode, "unsupported_index_mode")
        elif row is None:
            reason = "not_indexed_from_filesystem"
        elif row["status"] != "hashed":
            reason = row["status"]
        else:
            continue
        result["gaps"].append({"path": path, "reason": reason})
    result.update(status="incomplete" if result["gaps"] else "complete", tracked_paths=len(tracked),
                  hashed_tracked_paths=len(tracked) - len(result["gaps"]))
    # check-ignore only sees already enumerated paths; it does not walk ignored trees.
    paths = sorted((rows.keys() | {row["repo_path"] for row in inventory["omissions"]}) - tracked.keys())
    # An explicit ./ protects colon-prefixed names without Git's unsupported check-ignore pathspec magic.
    payload = b"".join(b"./" + os.fsencode(path) + b"\0" for path in paths)
    if not payload:
        result["ignore_status"] = "complete"
        return result, tracked, set()
    try:
        ignored = subprocess.run([*cmd, "check-ignore", "-z", "--stdin"], env=env, input=payload,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=GIT_TIMEOUT)
        if ignored.returncode in (0, 1):
            result["ignore_status"] = "complete"
            return result, tracked, {path.removeprefix("./") for path in nul_paths(ignored.stdout)}
    except (OSError, subprocess.TimeoutExpired):
        pass
    return result, tracked, set()


def source(path, **position):
    return {"path": path, **position}


def binding_locators(row):
    return tuple((ref["path"], tuple(ref.get("lines", ())), ref.get("field"), ref.get("pointer"))
                 for ref in (row["registrar"], row["source"]))


def binding(registrar, content, role, digest=None, canonical=None, **extra):
    return {"registrar": registrar, "source": content, "role": role, "sha256": digest,
            "canonical": canonical or content, "availability": "available" if digest else "unavailable",
            "exposure": "discovered", **extra}


def local_registrations(builder, catalogs):
    for path, catalog in sorted(catalogs.items()):
        plugins = catalog.get("plugins") if isinstance(catalog, dict) else None
        if not isinstance(plugins, list):
            yield source(path), None, "Unreadable marketplace structure."
            continue
        for index, plugin in enumerate(plugins):
            entry = source(path, field=f"plugins.{index}.source")
            value = plugin.get("source") if isinstance(plugin, dict) else None
            local = value.get("path") if isinstance(value, dict) and value.get("source") == "local" else value
            if not isinstance(local, str) or not (isinstance(value, dict) or local.startswith(".")):
                continue
            prefix = "." if local in {".", "./"} else local.removeprefix("./").rstrip("/")
            try:
                if prefix != ".":
                    builder.safe_relative(prefix)
            except builder.BuilderError:
                yield entry, None, "Local source escapes or has an unsupported path."
            else:
                yield entry, PurePosixPath(prefix), None


class BindingDiscovery:
    def __init__(self, target, root, builder):
        self.prefix = target.relative_to(root)
        self.builder = builder
        self.frozen = []
        self.catalogs = {}

    def __call__(self, row, file):
        path = (self.prefix / row["path"]).as_posix()
        if not path.endswith(".json"):
            return
        data = self.builder.read_inventory_file(file, row)
        if path not in MARKETPLACES and b'"evaluation-snapshot"' not in data:
            return
        try:
            value = self.builder.parse_json(data)
        except self.builder.BuilderError:
            if path in MARKETPLACES:
                self.catalogs[path] = None
            return
        if path in MARKETPLACES:
            self.catalogs[path] = value
        elif isinstance(value, dict) and value.get("kind") == "evaluation-snapshot":
            row["role"] = "frozen_evidence"
            for name in ("skill", "runner_context", "manifest"):
                field = value.get(name)
                if isinstance(field, dict) and isinstance(field.get("text"), str):
                    try:
                        digest = self.builder.sha256(field["text"].encode("utf-8"))
                    except UnicodeError:
                        continue
                    self.frozen.append((path, name + ".text", digest))

    def bindings(self, rows):
        entries = {path: row for path, row in rows.items()
                   if PurePosixPath(path).name == "SKILL.md" and row.get("text_candidate")}
        projected = set()
        found = []
        for entry, base, error in local_registrations(self.builder, self.catalogs):
            if error:
                found.append(binding(entry, entry, "registration", reason=error))
                continue
            # Marketplace local sources are relative to the marketplace's repository root.
            matches = []
            for candidate in entries:
                candidate_path = PurePosixPath(candidate)
                if candidate_path.is_relative_to(base):
                    suffix = candidate_path.relative_to(base).parts
                    if suffix and suffix[0] in {"SKILL.md", "skills"}:
                        matches.append(candidate)
            if not matches:
                found.append(binding(entry, entry, "registration", reason="No hashed skill entry at the registered local source."))
            for candidate in matches:
                row = entries[candidate]
                suffix = PurePosixPath(candidate).relative_to(base).as_posix()
                related = suffix if suffix in entries and suffix != candidate else None
                found.append(projection_binding(entry, row, entries.get(related), role="registered_skill"))
                if related:
                    projected.add(candidate)
        canonical_by_digest = {}
        for path, row in sorted(entries.items()):
            if path not in projected:
                row.setdefault("canonical_path", path)
                row.setdefault("role", "skill_entry")
                canonical_by_digest.setdefault(row["sha256"], []).append(path)
                found.append(binding(source(path), source(path), "skill_candidate", row["sha256"]))
        for path, field, digest in sorted(self.frozen):
            possible = canonical_by_digest.get(digest, [])
            location = source(path, field=field)
            found.append(binding(location, location, "frozen_evidence", digest,
                                 canonical=source(possible[0]) if len(possible) == 1 else None,
                                 exposure_risk="alternate_retrieval"))
        return found


def projection_binding(registrar, row, original, *, role):
    path = row["repo_path"]
    related = original["repo_path"] if original else None
    same = original["sha256"] == row["sha256"] if original else None
    row.update(role="registered_projection" if original else "skill_entry", reachability="registered",
               canonical_path=related if same else path)
    return binding(registrar, source(path), role, row["sha256"], canonical=source(row["canonical_path"]),
                   projection_of=related, same_bytes=same,
                   exposure_risk="alternate_retrieval" if original else None)


class ScopedResources:
    """Probe explicit repo-local paths without extending the primary tree walk."""

    def __init__(self, root, builder, inventory, coverage):
        self.root = root
        self.builder = builder
        self.coverage = coverage
        self.limits = inventory["limits"]
        self.files_left = self.limits["max_files"]
        self.entries_left = self.limits["max_entries"]
        if self.files_left is not None:
            self.files_left -= inventory["files_recorded"]
        if self.entries_left is not None:
            self.entries_left -= inventory["entries_seen"]
        self.bytes_read = inventory["bytes_hashed"]
        self.rows = {}
        self.probed = {}
        self.unavailable = set()
        self.bindings = []

    def read(self, path, registrar, role):
        if path in self.probed:
            return self.probed[path]
        result = (None, None)
        try:
            if self.entries_left is not None:
                require(self.entries_left > 0, "Scoped path budget exhausted.")
                self.entries_left -= 1
            member = self.root / path
            require(member.resolve() == member, "Scoped path traverses a symbolic link.")
            member.lstat()
            require(self.files_left is None or self.files_left > 0, "Scoped file budget exhausted.")
            limit = self.builder.audit_byte_allowance(self.limits["max_file_bytes"], self.limits["max_total_bytes"],
                                                       self.bytes_read)
            evidence = self.builder.file_evidence(member, limit, classify_text=True)
            row = {"repo_path": path, "status": "hashed", "role": role, **evidence}
            data = self.builder.read_inventory_file(member, row) if role in {"marketplace", "plugin_manifest"} else None
            if self.coverage is not None:
                self.coverage.observe(row, member, path)
            if self.files_left is not None:
                self.files_left -= 1
            self.bytes_read += row["size_bytes"]
            self.rows[path] = row
            result = row, data
        except (FileNotFoundError, NotADirectoryError):
            pass
        except self.builder.ByteLimitExceeded:
            self.unavailable.add(path)
            self.bindings.append(binding(registrar, source(path), role, reason="Scoped file exceeds the audit byte allowance.",
                                         available_bytes=limit, coverage_gap="file_or_total_byte_budget"))
        except (OSError, RuntimeError, AuditError, self.builder.BuilderError):
            self.unavailable.add(path)
            self.bindings.append(binding(registrar, source(path), role,
                                         reason="Scoped path could not be read within the audit boundary and limits.",
                                         coverage_gap="unavailable_scoped_path"))
        self.probed[path] = result
        return result

    def json(self, path, registrar, role):
        row, data = self.read(path, registrar, role)
        if row is not None:
            try:
                value = self.builder.parse_json(data)
                require(isinstance(value, dict), "Expected a JSON object.")
                return value
            except (AuditError, self.builder.BuilderError):
                self.unavailable.add(path)
                self.bindings.append(binding(registrar, source(path), role, reason="Scoped JSON could not be parsed."))
        return None

    def discover(self, prefix, ancestors, primary):
        for directory in ancestors:
            for name in GOVERNING_FILES:
                path = (directory.relative_to(self.root) / name).as_posix()
                locator = source(path)
                row, _ = self.read(path, locator, "governing_candidate")
                if row is not None:
                    self.bindings.append(binding(locator, locator, "governing_candidate", row["sha256"]))
        catalogs = {path: self.json(path, source(path), "marketplace") for path in sorted(MARKETPLACES)}
        for registrar, base, error in local_registrations(
                self.builder, {path: catalog for path, catalog in catalogs.items() if catalog is not None}):
            if error:
                self.bindings.append(binding(registrar, registrar, "registration", reason=error))
                continue
            self.registered_skill(registrar, base, prefix, primary)

    def registered_skill(self, registrar, base, prefix, primary):
        original = (prefix / "SKILL.md").as_posix()
        if original not in primary or not primary[original].get("text_candidate"):
            return
        if base == prefix:
            self.bindings.append(projection_binding(registrar, primary[original], None, role="registered_skill"))
            return
        plugin_dir = ".claude-plugin" if registrar["path"].startswith(".claude-plugin/") else ".codex-plugin"
        manifest = (base / plugin_dir / "plugin.json").as_posix()
        manifest_value = self.json(manifest, registrar, "plugin_manifest")
        if manifest in self.unavailable:
            return
        directory = (manifest_value or {}).get("skills", "skills")
        try:
            require(isinstance(directory, str), "Expected a local skills directory.")
            if directory in {".", "./"}:
                directory = "."
            else:
                directory = self.builder.safe_relative(directory.removeprefix("./").rstrip("/"))
        except (AuditError, self.builder.BuilderError):
            self.bindings.append(binding(registrar, source(manifest), "registration",
                                         reason="The manifest skills path is unsupported."))
            return
        skills_root = base / directory
        if prefix.is_relative_to(skills_root) and prefix != skills_root:
            self.bindings.append(projection_binding(registrar, primary[original], None, role="registered_skill"))
            if manifest in self.rows:
                self.bindings.append(binding(registrar, source(manifest), "plugin_manifest", self.rows[manifest]["sha256"]))
            return
        if base == PurePosixPath(".") or prefix.parts[:1] != ("skills",):
            return
        staged = skills_root / PurePosixPath(*prefix.parts[1:])
        path = (staged / "SKILL.md").as_posix()
        if path in primary:
            return
        row, _ = self.read(path, registrar, "registered_projection")
        if row is None:
            return
        if manifest in self.rows:
            self.bindings.append(binding(registrar, source(manifest), "plugin_manifest", self.rows[manifest]["sha256"]))
        self.bindings.append(projection_binding(registrar, row, primary[original], role="registered_skill"))
        for canonical, original_row in primary.items():
            if canonical == original or original_row["status"] != "hashed":
                continue
            counterpart = (staged / PurePosixPath(canonical).relative_to(prefix)).as_posix()
            projected, _ = self.read(counterpart, registrar, "registered_projection")
            if projected is not None:
                self.bindings.append(projection_binding(registrar, projected, original_row, role="registered_projection"))


def audit_inputs(target, builder, *, scope="auto", repository_root=None, general=False):
    locations = (target, *target.parents)
    git_roots = [directory for directory in locations if os.path.lexists(directory / ".git")]
    git_root = next(iter(git_roots), None)
    repository = builder.audit_target(repository_root) if repository_root else git_root or target
    require(repository in locations, "The repository root must contain the audit target.")
    require(git_root is None or git_root.is_relative_to(repository), "The repository root must include the containing Git checkout.")
    if scope == "auto":
        entry = target / "SKILL.md"
        selects_repository = target == repository and (git_root is not None or repository_root)
        selects_subtree = general and target != repository
        has_entry = not entry.is_symlink() and entry.is_file()
        scope = "skill" if selects_subtree or (not selects_repository and has_entry) else "repository"
    require(scope != "repository" or target == repository,
            "For repository scope select the repository root, or use --scope skill for one skill.")
    boundary = max([repository, *git_roots], key=locations.index)
    return scope, repository, git_root, boundary


def inventory_for_target(target, builder, inputs, limits, *, scan_leads=True):
    scope, repository, git_root, boundary = inputs
    discover = BindingDiscovery(target, repository, builder)
    coverage = builder.coverage_review(builder) if scan_leads else None

    def observe(row, file):
        discover(row, file)
        if coverage is not None:
            coverage.observe(row, file, (discover.prefix / row["path"]).as_posix())

    inventory = builder.inspect_tree(target, **limits, classify_text=True, observe_file=observe)
    for row in [*inventory["files"], *inventory["omissions"]]:
        row["repo_path"] = (discover.prefix / row["path"]).as_posix()
    git, tracked, ignored = git_coverage(repository, target, git_root, inventory, limits["max_entries"])
    for row in [*inventory["files"], *inventory["omissions"]]:
        path = row["repo_path"]
        status = "tracked" if path in tracked else "ignored" if path in ignored else (
            "untracked" if git["ignore_status"] == "complete" else "unknown")
        row["git_status"] = status
    rows = {row["repo_path"]: row for row in inventory["files"]}
    bindings = discover.bindings(rows)
    for row in rows.values():
        row.setdefault("reachability", "unknown")
        row.setdefault("role", "unclassified")
    ancestors = [p for p in target.parents if p.is_relative_to(repository)] if scope == "skill" else ()
    scoped = ScopedResources(repository, builder, inventory, coverage)
    if ancestors:
        scoped.discover(discover.prefix, reversed(ancestors), rows)
    if any(row.get("coverage_gap") for row in scoped.bindings):
        inventory["coverage"] = "incomplete"
    inventory.update(scope=scope, repository_root=str(repository), output_boundary=str(boundary), git=git,
                     tracked_git_coverage=git["status"], bindings=[*bindings, *scoped.bindings],
                     scoped_sources=list(scoped.rows.values()), audit_coverage_review=coverage.result() if coverage else None,
                     governing_directories=[str(p) for p in reversed(ancestors)], audience_review="not_run",
                     claim_review_version=CLAIM_REVIEW_VERSION, evaluation_plan_version=EVALUATION_PLAN_VERSION)
    return inventory


def prepare(args, builder):
    target = builder.audit_target(args.target)
    inputs = audit_inputs(target, builder, scope=args.scope, repository_root=args.repository_root)
    *_, boundary = inputs
    requested_output = args.output or str(Path.home().resolve() / f"skill-builder-instruction-audit-{uuid.uuid4().hex}")
    destination = builder.checked_destination(requested_output, boundary)
    inventory = inventory_for_target(target, builder, inputs, builder.audit_limits(args))
    with builder.NewTree(destination) as output:
        output.write("inventory.json", builder.json_bytes(inventory))
    tracked = inventory["tracked_git_coverage"]
    builder.emit({"outcome": "instruction_inventory_prepared", "output": str(destination), "scope": inventory["scope"],
                  "inventory": "inventory.json", "coverage": inventory["coverage"], "tracked_coverage": tracked,
                  "audience_review": "not_run", "target_code_executed": False})
    material_gap = any(map(material_omission, inventory["omissions"])) or any(row.get("coverage_gap") for row in inventory["bindings"])
    return builder.EXIT_FAILED if tracked == "incomplete" or material_gap else builder.EXIT_COMPLETED


class ReportReview:
    def __init__(self, workspace, builder):
        self.builder = builder
        self.workspace = builder.audit_target(workspace)
        raw = self.artifact("inventory.json")
        self.inventory = object_value(builder.parse_json(raw), "inventory")
        self.inventory_sha256 = builder.sha256(raw)
        self.root = builder.audit_target(self.inventory["repository_root"])
        boundary = builder.audit_target(self.inventory["output_boundary"])
        require(self.root.is_relative_to(boundary) and not self.workspace.is_relative_to(boundary),
                "Report workspace must be outside the audited repository.")
        self.review = object_value(builder.parse_json(self.artifact("review.json")), "review")
        require(self.review.get("inventory_sha256") == self.inventory_sha256,
                "Review does not match the prepared inventory SHA-256.")
        files = self.inventory["files"]
        self.rows = {row["repo_path"]: row for row in files}
        self.sources = self.rows.copy()
        self.source_bytes = {}
        self.source_lines = {}
        self.source_json = {}
        self.read_bytes_total = 0
        self.bindings = list(self.inventory["bindings"])
        self.section_review = self.inventory.get("claim_review_version")
        require(self.section_review in (None, CLAIM_REVIEW_VERSION), "Unsupported claim review version.")
        require(len(self.rows) == len(files) == self.inventory["files_recorded"] and
                sum(row["size_bytes"] for row in files if row["status"] == "hashed") == self.inventory["bytes_hashed"],
                "Inventory file counts or hashed byte totals do not agree.")
        gaps = {row["path"] for row in self.inventory["git"]["gaps"]}
        git = self.inventory["git"]
        if git["status"] in {"complete", "incomplete"}:
            counted = sum(row["status"] == "hashed" and row["git_status"] == "tracked" and path not in gaps
                          for path, row in self.rows.items())
            require(counted == git["hashed_tracked_paths"] and counted + len(gaps) == git["tracked_paths"] and
                    (git["status"] == "incomplete") == bool(gaps), "Tracked coverage totals do not agree.")
        inventory_gap = (any(row["reason"] != DECLARED_EXCLUSION for row in self.inventory["omissions"])
                         or any(row.get("coverage_gap") for row in self.bindings))
        require((self.inventory["coverage"] == "incomplete") == inventory_gap,
                "Inventory coverage does not agree with its omissions and scoped gaps.")
        self.target = builder.audit_target(self.inventory["target"])
        require(self.target.is_relative_to(self.root), "Inventory target is outside its repository boundary.")
        self.scoped = set()
        for row in array_value(self.inventory.get("scoped_sources", []), "scoped sources"):
            row = object_value(row, "scoped source")
            path = self.extra_path(row.get("repo_path"), self.target)
            require(row.get("status") == "hashed", f"Scoped source {path} is missing its hash.")
            self.sources[path] = row
            self.scoped.add(path)
        for row in array_value(self.review.get("additional_sources", []), "additional sources"):
            row = object_value(row, "additional source")
            path = self.extra_path(row.get("path"), self.target)
            require(nonblank(row.get("reason")), f"Additional source {path} needs its scope evidence.")
            self.sources[path] = {**row, "status": "hashed"}
            self.sources[path]["text_candidate"] = builder.text_candidate(self.read_source(path))
        for path, row in self.sources.items():
            alias = row.get("canonical_path", path)
            if alias != path:
                canonical = self.sources.get(builder.safe_relative(alias), {})
                require(canonical.get("canonical_path", alias) == alias
                        and self.read_source(alias) == self.read_source(path),
                        f"Projection {path} must be byte-identical to canonical source {alias}.")

    def extra_path(self, value, target):
        path = self.builder.safe_relative(value)
        require(self.inventory["scope"] == "skill" and not (self.root / path).is_relative_to(target)
                and path not in self.sources,
                f"Additional source {path} must be unique and outside the selected skill but inside its repository.")
        return path

    def artifact(self, path):
        path = self.builder.safe_relative(path)
        member = self.workspace / path
        require(member.resolve() == member, "Report artifact paths must not traverse symbolic links.")
        require(member.is_file(), f"Missing required report artifact {path}.")
        return self.builder.read_regular_file(member)

    def read_source(self, path):
        if path not in self.source_bytes:
            row = self.sources.get(path)
            require(row and row.get("status") == "hashed", f"Source reference {path} must identify inventoried bytes.")
            file = self.root / self.builder.safe_relative(path)
            require(file.resolve() == file and file.is_file(),
                    f"Source reference {path} is missing or traverses a symbolic link.")
            limits = self.inventory["limits"]
            allowance = self.builder.audit_byte_allowance(limits["max_file_bytes"], limits["max_total_bytes"], self.read_bytes_total)
            size = row.get("size_bytes")
            require(type(size) is int and size >= 0, f"Source reference {path} requires an inventoried byte size.")
            require(allowance is None or size <= allowance, f"Source {path} exceeds the audit byte allowance.")
            try:
                data = self.builder.read_inventory_file(file, row)
            except self.builder.BuilderError as exc:
                raise AuditError(f"Could not verify referenced source {path}: {exc}") from exc
            self.source_bytes[path] = data
            self.read_bytes_total += len(data)
        return self.source_bytes[path]

    def lines(self, path):
        if path not in self.source_lines:
            try:
                self.source_lines[path] = self.builder.decoded_text(self.read_source(path)).splitlines()
            except UnicodeError as exc:
                raise AuditError(f"Source reference {path} is not decodable text.") from exc
        return self.source_lines[path]

    def reference(self, ref, *, positioned=False):
        ref = object_value(ref, "source reference")
        path = self.builder.safe_relative(ref.get("path"))
        self.read_source(path)
        locators = ref.keys() & {"lines", "field", "pointer"}
        require(len(locators) <= 1, f"Choose a line range, JSON field, or JSON Pointer for {path}.")
        require(not positioned or locators, f"Claim must cite source lines, a JSON field, or JSON Pointer in {path}.")
        if "lines" in locators:
            lines = ref["lines"]
            require(isinstance(lines, list) and len(lines) == 2 and all(type(n) is int for n in lines) and
                    1 <= lines[0] <= lines[1] <= len(self.lines(path)),
                    f"Source line range is outside inventoried text: {path} {lines!r}.")
        if locators & {"field", "pointer"}:
            pointer = "pointer" in locators
            locator = ref["pointer" if pointer else "field"]
            label = f"{path} {'JSON Pointer' if pointer else 'JSON field'} {locator!r}"
            if pointer:
                require(isinstance(locator, str) and (locator == "" or locator.startswith("/"))
                        and not re.search(r"~(?![01])", locator), f"Invalid JSON Pointer: {label}.")
                keys = [token.replace("~1", "/").replace("~0", "~") for token in locator.split("/")[1:]]
            else:
                require(nonblank(locator), f"Expected a JSON field path: {label}.")
                keys = locator.split(".")
            try:
                if path not in self.source_json:
                    self.source_json[path] = self.builder.parse_json(self.read_source(path))
                value = self.source_json[path]
            except self.builder.BuilderError as exc:
                raise AuditError(f"Could not read JSON at {label}: {exc}") from exc
            for key in keys:
                index = key.lstrip("0") or "0"
                if isinstance(value, dict) and key in value:
                    value = value[key]
                elif (isinstance(value, list) and key.isascii() and key.isdecimal() and
                      len(index) <= len(str(len(value))) and (not pointer or key == index) and int(index) < len(value)):
                    value = value[int(index)]
                else:
                    raise AuditError(f"Cited JSON field does not exist: {label} at {key!r}.")
        return path

    def review_sections(self, screened, complete):
        sections = {}
        for section in array_value(self.review.get("sections", []), "reviewed sections"):
            section = object_value(section, "reviewed section")
            ref = section.get("source")
            path = self.reference(ref)
            require(path in screened and self.sources[path].get("canonical_path", path) == path
                    and set(ref) <= {"path", "lines"},
                    f"Section in {path} must cite a screened canonical file or line range.")
            audience = section.get("audience")
            require(audience in {"agent", "human", "ambiguous", "non_instruction"} and nonblank(section.get("reason")),
                    f"Section in {path} needs an audience and evidence for that choice.")
            if "no_claims" in section:
                require(audience == "agent" and nonblank(section["no_claims"]),
                        f"Only an agent-facing section may record why no claims were found: {path}.")
            first, last = ref.get("lines", [1, len(self.lines(path))])
            sections.setdefault(path, []).append((first, last, section))
        for path, ranges in sections.items():
            ranges.sort(key=lambda item: item[:2])
            covered = 0
            lines = self.lines(path)
            for first, last, _ in ranges:
                require(first > covered, f"Reviewed sections overlap in {path}.")
                require(not complete or not any(line.strip() for line in lines[covered:first - 1]),
                        f"Complete instruction review leaves unclassified lines in {path}.")
                covered = last
            require(not complete or not any(line.strip() for line in lines[covered:]),
                    f"Complete instruction review leaves unclassified lines in {path}.")
        if complete:
            for path in sorted(screened):
                row = self.sources[path]
                require(not row.get("text_candidate") or row.get("canonical_path", path) != path or path in sections,
                        f"Complete instruction review needs a section assessment for {path}.")
        return sections

    def claim_section(self, path, ref, sections):
        lines = ref.get("lines")
        for first, last, section in sections.get(path, ()):
            if "lines" not in section["source"] or (lines and first <= lines[0] <= lines[1] <= last):
                require(section["audience"] == "agent" and "no_claims" not in section,
                        f"Claim in {path} must belong to a section with agent-facing claims.")
                return path, first
        raise AuditError(f"Claim in {path} must belong to a reviewed agent-facing section.")

    def validate_evidence(self):
        coverage = object_value(self.review.get("coverage"), "review coverage")
        status = coverage.get("status")
        require(status in {"complete", "partial"}, "Declare completed or partial instruction review coverage.")
        gaps = array_value(coverage.get("gaps"), "review gaps")
        require(all(nonblank(gap) for gap in gaps) and bool(gaps) == (status == "partial"),
                "Partial instruction reviews need concrete coverage gaps.")
        screened = array_value(coverage.get("screened"), "screened sources")
        require(all(isinstance(path, str) and path in self.sources for path in screened) and
                len(screened) == len(set(screened)), "Screened paths must be unique inventory sources.")
        screened = set(screened)
        required = {path for path, row in self.sources.items() if row.get("text_candidate")}
        missing_bindings = {binding_locators(row): row for row in self.inventory["bindings"] if row["role"] in {
            "governing_candidate", "registered_skill", "registered_projection"}}
        gaps = list(gaps)
        gaps.extend(f"Binding unavailable: {row['source']['path']}" for row in self.inventory["bindings"]
                    if row["availability"] == "unavailable")
        for row in array_value(self.review.get("bindings"), "review bindings"):
            row = object_value(row, "review binding")
            require(row.get("role") in {"governing", "registered", "adopted", "referenced", "background", "runner",
                                        "frozen_evidence", "unresolved"} and nonblank(row.get("reason")),
                    "Each reviewed binding needs an explicit relationship and evidence.")
            self.reference(row.get("registrar"))
            if row["role"] == "unresolved":
                path = self.builder.safe_relative(object_value(row.get("source"), "unresolved binding source").get("path"))
                gaps.append(f"Unresolved binding: {path}")
                identity = None
                canonical = None
            else:
                path = self.reference(row.get("source"))
                source_row = self.sources[path]
                identity = source_row["sha256"]
                alias = source_row.get("canonical_path", path)
                canonical = source(alias) if alias != path else None
                missing_bindings.pop(binding_locators(row), None)
            exposure = row.get("exposure")
            require(exposure in {"discovered", "opened", "injected", "unknown"}, "Specify binding exposure status.")
            if exposure in {"opened", "injected"}:
                require(nonblank(row.get("exposure_evidence")), "Observed exposure requires a detached evidence file.")
                self.artifact(row.get("exposure_evidence"))
            self.bindings.append({**row, **binding(row["registrar"], row["source"], row["role"], identity, canonical,
                                                    exposure=exposure)})
        gaps.extend(f"Binding needs review: {row['source']} (from {row['registrar']})" for row in missing_bindings.values())
        gaps.extend(f"Unscreened text: {path}" for path in sorted(required - screened))
        gaps.extend(f"Unreviewed path: {row['repo_path']} ({row['reason']})" for row in self.inventory["omissions"]
                    if material_omission(row))
        gaps.extend(f"Changed during preparation: {path}" for path in self.inventory.get("changed_during_check", ()))
        git_status = self.inventory["git"]["status"]
        if git_status == "unavailable":
            gaps.append("Git index coverage could not be verified for this checkout.")
        gaps.extend(f"Unverified tracked path: {row['path']} ({row['reason']})" for row in self.inventory["git"]["gaps"])
        non_text = {path for path, row in self.sources.items() if row["status"] == "hashed" and path not in required}
        for entry in array_value(coverage.get("non_text", []), "non-text assessments"):
            entry = object_value(entry, "non-text assessment")
            path = self.builder.safe_relative(entry.get("path"))
            require(path in non_text and nonblank(entry.get("reason")),
                    f"Non-text assessment must identify a unique inventoried path and explain its handling: {path}.")
            non_text.remove(path)
        gaps.extend(f"Non-text item needs assessment: {path}" for path in sorted(non_text))
        gaps.extend(f"Instruction text is not decodable: {path}" for path, row in sorted(self.sources.items())
                    if row["status"] == "hashed" and path not in required
                    and (PurePosixPath(path).suffix.lower() in {".md", ".mdx", ".txt"}
                         or row.get("role") in {"governing_candidate", "registered_projection"}
                         or PurePosixPath(path).name.lower().startswith("agents.")))
        require(status != "complete" or not gaps,
                "Active coverage gaps prevent a complete instruction review. " + " | ".join(gaps))
        sections = self.review_sections(screened, status == "complete") if self.section_review else {}
        claims = array_value(self.review.get("claims"), "claims")
        reviewed = set()
        sections_with_claims = set()
        markers = {}
        for row in claims:
            row = object_value(row, "claim")
            path = self.reference(row.get("source"), positioned=True)
            require(path in screened and self.sources[path].get("canonical_path", path) == path,
                    "Claims must refer to screened canonical sources; use the binding for registered aliases.")
            disposition = row.get("disposition")
            require(nonblank(row.get("claim")) and disposition in {"restates", "enforceable", "judgment", "preserved", "unresolved"},
                    "Each claim needs a summary and valid disposition.")
            if disposition == "unresolved":
                gaps.append(f"Unresolved claim in {path}: {row['claim']}")
            evidence = object_value(row.get("evidence"), "claim evidence")
            require(nonblank(evidence.get("reason")), "Each claim needs an evidence explanation.")
            references = array_value(evidence.get("sources"), "claim evidence sources")
            require(references or disposition not in {"restates", "enforceable"},
                    "A mechanical claim needs a cited owner or implementation seam.")
            for ref in references:
                self.reference(ref)
            require(disposition != "enforceable" or nonblank(evidence.get("acceptance")),
                    "An enforceable claim needs an acceptance check.")
            if self.section_review:
                sections_with_claims.add(self.claim_section(path, row["source"], sections))
                if disposition == "judgment":
                    require(nonblank(evidence.get("decision")) and nonblank(evidence.get("candidate")),
                            f"Judgment in {path} needs the decision it affects and concise candidate wording.")
                if disposition == "preserved":
                    marker = evidence.get("marker")
                    require(marker is not None and self.reference(marker, positioned=True) == path and "lines" in marker,
                            f"Preserved claim in {path} needs a line citation to its preservation marker.")
                    if path not in markers:
                        markers[path] = set(marker_lines(self.lines(path)))
                    start, end = marker["lines"]
                    require(start == end and start in markers[path],
                            f"Preserved claim in {path} must cite an active preservation marker, line {start}.")
            reviewed.add(path)
        for path, ranges in sections.items():
            for first, _, section in ranges:
                require(section["audience"] != "agent" or "no_claims" in section or (path, first) in sections_with_claims,
                        f"Agent-facing section in {path} at line {first} needs claims or a reason it has none.")
        require(status != "complete" or not gaps,
                "Active coverage gaps prevent a complete instruction review. " + " | ".join(gaps))
        self.gaps = gaps
        self.coverage_status = status
        git = self.inventory["git"]
        tracked = git["status"].replace("_", " ")
        if git["tracked_paths"] is not None:
            tracked += f" ({git['hashed_tracked_paths']}/{git['tracked_paths']})"
        filesystem = self.inventory["coverage"].replace("_", " ")
        line = (f"Tracked coverage is {tracked}. Filesystem coverage is {filesystem}. "
                f"Instruction review is {status} ({len(screened)} screened paths, {len(reviewed)} sources with claims).")
        return line

    def verify_snapshot(self):
        require(self.section_review == CLAIM_REVIEW_VERSION,
                "Prepare a new inventory with section-level coverage before delivering a report.")
        args = audit_inputs(self.target, self.builder, scope=self.inventory["scope"], repository_root=str(self.root))
        current = inventory_for_target(self.target, self.builder, args, {
            name: self.inventory["limits"][name] for name in self.builder.AUDIT_LIMITS}, scan_leads=False)
        for key in ("files", "scoped_sources", "omissions"):
            before = {row["repo_path"]: row for row in self.inventory[key]}
            after = {row["repo_path"]: row for row in current[key]}
            changed = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
            require(not changed, "Target changed since preparation. Reconcile and review affected paths: " + ", ".join(changed))
        for key in ("git", "bindings", "coverage"):
            require(current[key] == self.inventory[key], f"Target {key} changed since preparation. Refresh the inventory.")

    def evaluation_plan(self):
        evaluation = object_value(self.review.get("evaluation"), "evaluation")
        version = self.inventory.get("evaluation_plan_version", 1)
        require(version in (1, EVALUATION_PLAN_VERSION), "Unsupported evaluation plan version.")
        # Earlier detached audits used an authored worksheet. Preserve their validation.
        if "evaluation_plan_version" not in self.inventory and "plan" not in evaluation:
            require(evaluation == {"status": "unrun", "scores": []},
                    "A read-only instruction audit records an unrun study with no scores.")
            return None
        require(set(evaluation) == {"status", "scores", "plan"} and
                evaluation["status"] == "unrun" and evaluation["scores"] == [],
                "A read-only instruction audit requires a structured plan and an unrun study with no scores.")
        plan = object_value(evaluation["plan"], "evaluation plan")
        tasks = array_value(plan.get("tasks"), "evaluation tasks")
        identity = self.builder.sha256(self.builder.json_bytes(
            {"inventory_sha256": self.review["inventory_sha256"], "plan": plan}))
        body = ["# Blinded instruction evaluation", "", UNRUN, "", f"Draft plan SHA-256 is `{identity}`.", ""]
        if not tasks:
            require(set(plan) == {"tasks", "blocked_reason"}, "An empty study needs a blocked reason.")
            body += ["## Blocked", "", plan_text(plan["blocked_reason"], "the blocked reason")]
        else:
            body.extend(self.evaluation_tasks(plan, tasks, version))
        return "\n".join([*body, "", "## Scorecard", "", SCORECARD, ""])

    def formatted_locator(self, ref):
        path = self.reference(ref, positioned=True)
        if "lines" in ref:
            first, last = ref["lines"]
            location = f"lines {first}–{last}"
        elif "pointer" in ref:
            location = f"JSON Pointer {ref['pointer']!r}"
        else:
            location = f"field {ref['field']}"
        return plan_text(f"{path}, {location}", "the cited source")

    def evaluation_tasks(self, plan, tasks, version):
        require(set(plan) == {"tasks", "minimum_gain", "leak_probes"} and 1 <= len(tasks) <= 2,
                "Plan one or two tasks, a pruning threshold, and leakage probes.")
        gain = plan["minimum_gain"]
        require(type(gain) is int and 1 <= gain <= 10, "The pruning threshold must be 1 to 10 points.")
        probes = self.plan_checks(plan["leak_probes"], "leakage probes")
        body = ["## Tasks and scoring"]
        names = set()
        routing = []
        native_tasks = 0
        for task in tasks:
            task = object_value(task, "evaluation task")
            fields = {"name", "source", "request", "rubric", "hard_gates"}
            require(set(task) == (fields if version == 1 else fields | {"native_routing"}),
                    "Each task needs a name, cited source, request, rubric, hard gates"
                    + ("." if version == 1 else ", and a native routing assessment."))
            name = plan_text(task["name"], "the task name")
            require(name not in names, "Evaluation task names must be distinct.")
            names.add(name)
            location = self.formatted_locator(task["source"])
            request = plan_text(task["request"], "the representative request")
            if version != 1:
                require(not SKILL_SELECTOR.search(task["request"]),
                        f"Task {task['name']} needs a skill-neutral request for the no-skill condition.")
                checks = self.routing_checks(task["native_routing"])
                routing += [f"### {name}", "", *checks, ""]
                native_tasks += "checks" in task["native_routing"]
            body += ["", f"### {name}", "", request, "", f"Based on {location}.", "",
                     "Rubric (10 points)", ""]
            criteria = array_value(task["rubric"], "rubric criteria")
            checks = {}
            for criterion in criteria:
                criterion = object_value(criterion, "rubric criterion")
                check = plan_text(criterion.get("check"), "the rubric check")
                points = criterion.get("points")
                require(set(criterion) == {"check", "points"} and type(points) is int and points > 0 and check not in checks,
                        "Use distinct rubric checks with positive integer points.")
                checks[check] = points
            require(sum(checks.values()) == 10, "Rubric points must sum to 10 for each task.")
            body += [f"- {points} points · {check}" for check, points in checks.items()]
            body += ["", "Hard gates", "", *self.plan_checks(task["hard_gates"], "hard gates")]
        count = len(CONDITIONS) * REPLICATES * len(tasks)
        native = []
        if version != 1:
            native = [
                "## Native routing comparison", "",
                "Use a separate matched baseline and candidate with native skill discovery and the same neutral task, "
                "host, fixtures and permissions. Do not supply the instruction text inline. Inline exposure measures answer quality only.",
                "",
                f"Plan {REPLICATES} fresh sessions per version for each applicable task, "
                f"{2 * REPLICATES * native_tasks} native sessions total.",
                "",
                "First verify an allowed passage and a blocked alternate source in a setup check. Record the exact returned "
                "passage and command order; for a conditional read, evidence must finish returning before the read starts. "
                "Record startup injection, catalog availability and tool-returned text separately. Mark missing trace evidence "
                "unknown. Score routing checks independently of blinded answer quality.",
                "", *routing,
            ]
        return [
            *body, "", "## Conditions and controls", "",
            *(f"- **{name}** · {description}" for name, description in CONDITIONS.items()),
            "",
            f"Plan {REPLICATES} fresh, randomized sessions per task and condition, {count} total. "
            "Freeze clean source identities, exact fixtures, host, tools, model settings and budgets before trials. "
            "Keep protected prose, executable code and required build inputs identical. Separate build access from "
            "instruction exposure. Treat isolation or protected-prose conflicts as registration blockers.",
            "",
            "## Leakage and independent grading", "",
            *probes, "",
            "Record tool-returned reads separately from startup injection. Mark unknown exposure and invalidate "
            "material contamination. Give a separate judge only the frozen rubric and anonymized diffs and built "
            "artifacts. Keep the condition mapping private, remove identifying cues, and retain automated probes "
            "alongside blinded judgments.",
            "",
            *native,
            "## Pruning decision", "",
            "Register the exact plan digest before collecting results. Choose the smallest treatment that clears all "
            f"hard gates. Retain a larger treatment only if it clears the same gates and improves the mean of task "
            f"medians by at least {gain}/10 points over the smaller treatment. Report per-task medians, hard-gate "
            "outcomes, and the registered decision. Preserve every attempt and distinguish never-opened, injected-only, "
            "and unavailable sources. Verify replacement enforcement before pruning and use regressions for recurring "
            "checkable failures.",
        ]

    def routing_checks(self, value):
        value = object_value(value, "native routing")
        if set(value) == {"not_applicable"}:
            return ["Unavailable for this task. " + plan_text(value["not_applicable"], "the native routing limitation")]
        require(set(value) == {"checks"}, "Specify native routing checks or a task-specific limitation.")
        checks = array_value(value["checks"], "native routing checks")
        require(checks, "Provide at least one native routing check.")
        rendered = []
        passages = set()
        for check in checks:
            check = object_value(check, "native routing check")
            outcome = check.get("expect")
            fields = {"passage", "expect"}
            require(outcome in {"read", "unread", "read_after"}
                    and set(check) == (fields | {"trigger"} if outcome == "read_after" else fields),
                    "A native routing check needs a passage and read, unread, or read_after with trigger.")
            passage = self.formatted_locator(check["passage"])
            require(passage not in passages, f"Provide one routing expectation for {passage}.")
            passages.add(passage)
            if outcome == "read_after":
                trigger = self.formatted_locator(check["trigger"])
                require(trigger != passage, "A conditional read needs a distinct trigger citation.")
                rendered.append(f"- Read {passage} after evidence from {trigger} has been returned.")
            elif outcome == "read":
                rendered.append(f"- Retrieve {passage}.")
            else:
                rendered.append(f"- Leave {passage} unread. Verify complete read receipts and record injection separately.")
        return rendered

    @staticmethod
    def plan_checks(value, label):
        checks = [plan_text(check, label) for check in array_value(value, label)]
        require(checks and len(checks) == len(set(checks)), f"Provide distinct, nonempty {label}.")
        return [f"- {check}" for check in checks]

    def links(self, doc, text):
        links = set()
        for angle, bare in LOCAL_LINK.findall(text):
            link = angle or bare
            if link.startswith(("https://", "http://")):
                continue
            file, _, fragment = unquote(link).partition("#")
            if Path(file).is_absolute():
                # Codex-style source links use an optional :line suffix.
                location, _, line = file.rpartition(":")
                source_path = Path(location if line.isascii() and line.isdecimal() else file)
                require(source_path.is_relative_to(self.root), "Absolute source link is outside the audited repository.")
                ref = source(source_path.relative_to(self.root).as_posix())
                if source_path != Path(file):
                    ref["lines"] = [int(line)] * 2
                self.reference(ref)
                continue
            target = file or doc
            raw = self.artifact(target)
            if fragment:
                headings = re.findall(r"^#{1,6} (.+)$", raw.decode("utf-8"), re.MULTILINE)
                slugs = {re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-") for heading in headings}
                require(fragment in slugs, "A local report link has a missing heading anchor.")
            links.add(target)
        return links

    def validate_report(self, coverage, generated):
        brief = self.artifact("REPORT.md").decode("utf-8")
        evidence = self.artifact("EVIDENCE.md").decode("utf-8")
        evaluation = self.artifact("EVALUATION-PLAN.md").decode("utf-8")
        require(coverage in brief.splitlines(), "Main report coverage must match the calculated coverage line.")
        require({"EVIDENCE.md", "EVALUATION-PLAN.md"} <= self.links("REPORT.md", brief),
                "Main report must link the evidence and evaluation plan.")
        require({"inventory.json", "review.json"} <= self.links("EVIDENCE.md", evidence),
                "Evidence must link the raw inventory and structured review.")
        if generated is None:
            require(UNRUN in evaluation.splitlines(), "Evaluation plan must explicitly record that the study is unrun.")
            scorecard = re.split(r"^## Scorecard\s*$", evaluation, flags=re.MULTILINE)
            require(len(scorecard) == 2 and scorecard[1].strip() == SCORECARD,
                    "Use the unrun scorecard as the final section of the evaluation plan.")
        else:
            require(evaluation == generated, "Evaluation plan Markdown must match the generated plan and unrun scorecard.")
        self.links("EVALUATION-PLAN.md", evaluation)


def incomplete(builder, gaps):
    builder.emit({"outcome": "audit_incomplete", "coverage_status": "incomplete", "gaps": gaps})
    return builder.EXIT_FAILED


def validate_general_report(workspace, builder):
    workspace = builder.audit_target(workspace)
    review = ReportReview(workspace / "instruction-audit", builder)
    require(not workspace.is_relative_to(review.root), "Audit report must be outside the audited repository.")

    def artifact(name):
        member = workspace / builder.safe_relative(name)
        require(member.resolve() == member and member.is_file(), f"Missing or unsupported audit evidence: {name}.")
        return builder.read_regular_file(member)

    inputs = {name: artifact(name) for name in ("inventory.json", "static-checks.json", "rule-selection.json")}
    actual_hashes = {name: builder.sha256(raw) for name, raw in inputs.items()}
    require(actual_hashes["inventory.json"] == review.inventory_sha256,
            "The general and instruction audit inventories must match.")
    preparation = object_value(builder.parse_json(artifact("summary.json")), "audit preparation summary")
    require(preparation.get("evidence_sha256") == actual_hashes, "Audit preparation evidence changed. Refresh the workspace.")
    checks = object_value(builder.parse_json(inputs["static-checks.json"]), "static checks")
    if checks.get("outcome") not in {"passed", "failed"}:
        return incomplete(builder, ["Portable format checks are unfinished. " + str(checks.get("reason", ""))])
    instruction_coverage = review.validate_evidence()
    if review.coverage_status != "complete":
        return incomplete(builder, review.gaps)
    review.validate_report(instruction_coverage, review.evaluation_plan())

    coverage = object_value(builder.parse_json(artifact("audit-coverage.json")), "audit coverage")
    require(coverage.get("inventory_sha256") == review.inventory_sha256 and nonblank(coverage.get("scope")),
            "Name the agreed audit scope and bind the review to the prepared inventory SHA-256.")
    gaps = list(array_value(coverage.get("gaps"), "audit gaps"))
    require(all(map(nonblank, gaps)), "Every audit gap needs a concrete explanation.")
    remaining = review.sources.copy()
    for item in array_value(coverage.get("files"), "reviewed audit files"):
        item = object_value(item, "reviewed audit file")
        path = builder.safe_relative(item.get("path"))
        row = remaining.pop(path, None)
        require(row and row["status"] == "hashed" and row["sha256"] == item.get("sha256")
                and nonblank(item.get("evidence")), f"File review needs a unique inventoried identity and review evidence: {path}.")
    gaps.extend(f"Missing functional or scope assessment: {path}" for path in sorted(remaining))

    def verify_rule_reference(entry):
        reference = entry["ref"]
        detached = reference.startswith("workspace:")
        path, sep, position = reference.removeprefix("workspace:").rpartition(":")
        if not sep or not position.isascii() or not position.isdecimal():
            path, position = reference.removeprefix("workspace:"), None
        if detached:
            data = artifact(path)
            digest = builder.sha256(data)
            if position is not None:
                require(1 <= int(position) <= len(builder.decoded_text(data).splitlines()),
                        f"Audit evidence line is missing: {reference}.")
        else:
            row = review.sources.get(builder.safe_relative(path))
            require(row and row["status"] == "hashed", f"Rule evidence is outside the verified inventory: {reference}.")
            digest = row["sha256"]
            if position is not None:
                review.reference(source(path, lines=[int(position)] * 2))
        require(entry.get("sha256") in (None, digest), f"Rule evidence hash differs: {reference}.")

    ledger = object_value(builder.parse_json(artifact("rule-traceability.json")), "rule ledger")
    selection = object_value(builder.parse_json(inputs["rule-selection.json"]), "prepared rule selection")
    catalog = {row["id"]: row for row in builder.KnowledgeBase().json("catalogs/requirements.json")["rules"]}
    prepared = {row["rule_id"]: row["decision"] for row in selection["rules"]}
    require(prepared.keys() == catalog.keys(), "The prepared rule selection must match the canonical rule catalog.")
    expected = set(catalog)
    failed_rules = set()
    for item in array_value(ledger.get("records"), "rule ledger records"):
        item = object_value(item, "rule ledger record")
        rule = item.get("rule_id")
        require(isinstance(rule, str) and rule in expected, "The rule ledger contains a duplicate or unknown rule.")
        expected.remove(rule)
        verification = object_value(item.get("verification"), "rule verification")
        outcome = verification.get("outcome")
        if (item.get("decision") == "not_applicable" and outcome == "not_applicable"
                and nonblank(item.get("reason")) and nonblank(verification.get("procedure"))
                and verification.get("method") in {"automated", "manual", "mixed"}):
            if prepared[rule] == "adopted" and catalog[rule]["strength"] == "required":
                gaps.append(f"Required rule needs evidence or a revised scope and inventory: {rule}")
            continue
        evidence = array_value(item.get("evidence"), "rule evidence")
        if (item.get("decision") != "adopted" or outcome not in {"passed", "failed"}
                or verification.get("method") not in {"automated", "manual", "mixed"}
                or not nonblank(verification.get("procedure")) or not evidence
                or not all(isinstance(entry, dict) and nonblank(entry.get("ref")) and nonblank(entry.get("scope"))
                           for entry in evidence)):
            gaps.append(f"Rule assessment unfinished: {rule}")
            continue
        for entry in evidence:
            verify_rule_reference(entry)
        if outcome == "failed":
            failed_rules.add(rule)
    gaps.extend(f"Missing rule assessment: {rule}" for rule in sorted(expected))
    findings_rules = set()
    for finding in array_value(coverage.get("findings", []), "audit findings"):
        finding = object_value(finding, "audit finding")
        require(nonblank(finding.get("observation")), "Record what was observed for each audit finding.")
        review.reference(finding.get("source"), positioned=True)
        rules = array_value(finding.get("rules"), "finding rules")
        require(all(isinstance(rule, str) and rule in catalog for rule in rules), "An audit finding cites an unknown rule.")
        findings_rules.update(rules)
    gaps.extend(f"Missing evidence-linked finding for failed rule: {rule}" for rule in sorted(failed_rules - findings_rules))
    if gaps:
        return incomplete(builder, gaps)

    summary = f"Audit coverage complete for the declared scope ({len(review.sources)} files assessed)."
    report = artifact("AUDIT-REPORT.md").decode("utf-8")
    require(summary in report.splitlines(), "The audit report must include the verified coverage statement. " + summary)
    links = {unquote(angle or bare) for angle, bare in LOCAL_LINK.findall(report)}
    require({"audit-coverage.json", "rule-traceability.json", "static-checks.json", "instruction-audit/REPORT.md"} <= links,
            "The audit report must link file, rule and static evidence and the validated instruction report.")
    review.verify_snapshot()
    builder.emit({"outcome": "audit_report_validated", "coverage_status": "complete", "coverage_line": summary,
                  "inventory_sha256": review.inventory_sha256})
    return builder.EXIT_COMPLETED


def run(args, builder):
    if args.command == "audit-agent-instructions":
        return prepare(args, builder)
    if args.command == "validate-audit-report":
        return validate_general_report(args.workspace, builder)
    review = ReportReview(args.workspace, builder)
    coverage = review.validate_evidence()
    if not args.coverage_only and review.coverage_status != "complete":
        return incomplete(builder, review.gaps)
    evaluation = review.evaluation_plan()
    result = {"coverage_line": coverage, "coverage_status": review.coverage_status}
    if args.bindings:
        result["bindings"] = review.bindings
    if args.coverage_only:
        result["gaps"] = review.gaps
        if evaluation is not None:
            result["evaluation_plan"] = evaluation
        builder.emit({"outcome": "review_validated", "study_status_line": UNRUN, "scorecard": SCORECARD, **result})
    else:
        review.validate_report(coverage, evaluation)
        review.verify_snapshot()
        builder.emit({"outcome": "report_validated", "study_status": "unrun", **result})
    return builder.EXIT_COMPLETED
