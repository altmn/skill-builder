"""Read-only coverage, instruction bindings, and detached report validation."""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import threading
from urllib.parse import unquote
import uuid


INDEX_BYTES = 16 * 1024 * 1024
GIT_TIMEOUT = 15
MARKETPLACES = {".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"}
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
    with subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        deadline = threading.Timer(GIT_TIMEOUT, process.kill)
        deadline.start()
        try:
            raw = process.stdout.read(INDEX_BYTES + 1)
            if len(raw) > INDEX_BYTES:
                process.kill()
            return raw if process.wait() == 0 and len(raw) <= INDEX_BYTES else None
        except BaseException:
            process.kill()
            raise
        finally:
            deadline.cancel()
            deadline.join()


def nul_paths(raw):
    return [os.fsdecode(path) for path in raw.rstrip(b"\0").split(b"\0") if path]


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
            if len(tracked) > max_entries:
                return result, {}, set()
        head = index_bytes([*cmd, "rev-parse", "--verify", "HEAD"], env)
    except (OSError, ValueError):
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
    if len(payload) <= INDEX_BYTES:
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


def binding(registrar, content, role, digest=None, canonical=None, **extra):
    return {"registrar": registrar, "source": content, "role": role, "sha256": digest,
            "canonical": canonical or content, "availability": "available" if digest else "unavailable",
            "exposure": "discovered", **extra}


class BindingDiscovery:
    def __init__(self, target, root, builder):
        self.prefix = target.relative_to(root)
        self.builder = builder
        self.frozen = []
        self.catalogs = {}

    def __call__(self, row, data):
        path = (self.prefix / row["path"]).as_posix()
        if path not in MARKETPLACES and not (path.endswith(".json") and b'"evaluation-snapshot"' in data):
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
        for path, catalog in sorted(self.catalogs.items()):
            plugins = catalog.get("plugins") if isinstance(catalog, dict) else None
            if not isinstance(plugins, list):
                found.append(binding(source(path), source(path), "registration", reason="Unreadable marketplace structure."))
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
                        self.builder.safe_relative(prefix)
                except self.builder.BuilderError:
                    found.append(binding(entry, entry, "registration", reason="Local source escapes or has an unsupported path."))
                    continue
                base = PurePosixPath(prefix)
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
                    original = entries.get(suffix)
                    related = suffix if original is not None and suffix != candidate else None
                    alias = related if related and original["sha256"] == row["sha256"] else None
                    row.update(role="registered_projection" if related else "skill_entry", reachability="registered",
                               canonical_path=alias or candidate)
                    if related:
                        projected.add(candidate)
                    found.append(binding(entry, source(candidate), "registered_skill", row["sha256"],
                                         canonical=source(alias) if alias else None, projection_of=related,
                                         same_bytes=(alias is not None) if related else None,
                                         exposure_risk="alternate_retrieval" if alias else None))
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


def inventory_for_target(target, builder, inputs, limits):
    scope, repository, git_root, boundary = inputs
    discover = BindingDiscovery(target, repository, builder)
    inventory = builder.inspect_tree(target, **limits, classify_text=True, observe_file=discover)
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
    inventory.update(scope=scope, repository_root=str(repository), output_boundary=str(boundary), git=git,
                     tracked_git_coverage=git["status"], bindings=bindings,
                     governing_directories=[str(p) for p in reversed(ancestors)], audience_review="not_run",
                     evaluation_plan_version=1)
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
    material_gap = any(row["reason"] != DECLARED_EXCLUSION and row["git_status"] != "ignored"
                       for row in inventory["omissions"])
    return builder.EXIT_FAILED if tracked == "incomplete" or material_gap else builder.EXIT_COMPLETED


class ReportReview:
    def __init__(self, workspace, builder):
        self.builder = builder
        self.workspace = builder.audit_target(workspace)
        raw = self.artifact("inventory.json")
        self.inventory = object_value(builder.parse_json(raw), "inventory")
        self.root = builder.audit_target(self.inventory["repository_root"])
        boundary = builder.audit_target(self.inventory["output_boundary"])
        require(self.root.is_relative_to(boundary) and not self.workspace.is_relative_to(boundary),
                "Report workspace must be outside the audited repository.")
        self.review = object_value(builder.parse_json(self.artifact("review.json")), "review")
        require(self.review.get("inventory_sha256") == builder.sha256(raw),
                "Review does not match the prepared inventory SHA-256.")
        files = self.inventory["files"]
        self.rows = {row["repo_path"]: row for row in files}
        self.sources = self.rows.copy()
        self.source_bytes = {}
        self.read_bytes_total = 0
        self.bindings = list(self.inventory["bindings"])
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
        filesystem_gap = any(row["reason"] != DECLARED_EXCLUSION for row in self.inventory["omissions"])
        require((self.inventory["coverage"] == "incomplete") == filesystem_gap,
                "Filesystem coverage does not agree with its omissions.")
        target = builder.audit_target(self.inventory["target"])
        require(target.is_relative_to(self.root), "Inventory target is outside its repository boundary.")
        for row in array_value(self.review.get("additional_sources", []), "additional sources"):
            row = object_value(row, "additional source")
            path = builder.safe_relative(row.get("path"))
            require(self.inventory["scope"] == "skill" and not (self.root / path).is_relative_to(target)
                    and path not in self.sources and nonblank(row.get("reason")),
                    "Additional sources must be unique references outside the selected skill and inside its repository.")
            self.sources[path] = {**row, "status": "hashed"}
            self.read_source(path)

    def artifact(self, path):
        path = self.builder.safe_relative(path)
        member = self.workspace / path
        require(member.resolve() == member, "Report artifact paths must not traverse symbolic links.")
        require(member.is_file(), f"Missing required report artifact {path}.")
        return self.builder.bounded_read(member, INDEX_BYTES)

    def read_source(self, path):
        if path not in self.source_bytes:
            row = self.sources.get(path)
            require(row and row.get("status") == "hashed", "Source reference must identify inventoried bytes.")
            file = self.root / self.builder.safe_relative(path)
            require(file.resolve() == file and file.is_file(), "Source reference is missing or traverses a symbolic link.")
            limits = self.inventory["limits"]
            remaining = limits["max_total_bytes"] - self.read_bytes_total
            data = self.builder.bounded_read(file, min(remaining, limits["max_file_bytes"]))
            require(len(data) == row.get("size_bytes") and self.builder.sha256(data) == row.get("sha256"),
                    "Referenced source changed since it was inventoried.")
            self.source_bytes[path] = data
            self.read_bytes_total += len(data)
        return self.source_bytes[path]

    def reference(self, ref, *, positioned=False):
        ref = object_value(ref, "source reference")
        path = self.builder.safe_relative(ref.get("path"))
        data = self.read_source(path)
        lines, field = ref.get("lines"), ref.get("field")
        require(not (lines is not None and field is not None), "Choose a line range or JSON field per reference.")
        require(not positioned or lines is not None or field is not None, "Claim must cite source lines or a JSON field.")
        if lines is not None:
            require(isinstance(lines, list) and len(lines) == 2 and all(type(n) is int for n in lines) and
                    1 <= lines[0] <= lines[1] <= len(self.builder.decoded_text(data).splitlines()),
                    "Source line range is outside inventoried text.")
        if field is not None:
            require(nonblank(field), "Expected a JSON field path.")
            value = self.builder.parse_json(data)
            for key in field.split("."):
                if isinstance(value, list) and key.isascii() and key.isdecimal() and int(key) < len(value):
                    value = value[int(key)]
                else:
                    require(isinstance(value, dict) and key in value, "Cited JSON field does not exist.")
                    value = value[key]
        return path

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
        required = {path for path, row in self.rows.items() if row.get("text_candidate")}
        unresolved_binding = any(row["availability"] == "unavailable" for row in self.inventory["bindings"])
        for row in array_value(self.review.get("bindings"), "review bindings"):
            row = object_value(row, "review binding")
            require(row.get("role") in {"governing", "registered", "adopted", "referenced", "background", "runner",
                                        "frozen_evidence", "unresolved"} and nonblank(row.get("reason")),
                    "Each reviewed binding needs an explicit relationship and evidence.")
            self.reference(row.get("registrar"))
            if row["role"] == "unresolved":
                self.builder.safe_relative(object_value(row.get("source"), "unresolved binding source").get("path"))
                unresolved_binding = True
                identity = None
                canonical = None
            else:
                path = self.reference(row.get("source"))
                source_row = self.sources[path]
                identity = source_row["sha256"]
                alias = source_row.get("canonical_path", path)
                canonical = source(alias) if alias != path else None
            exposure = row.get("exposure")
            require(exposure in {"discovered", "opened", "injected", "unknown"}, "Specify binding exposure status.")
            if exposure in {"opened", "injected"}:
                require(nonblank(row.get("exposure_evidence")), "Observed exposure requires a detached evidence file.")
                self.artifact(row.get("exposure_evidence"))
            self.bindings.append({**row, **binding(row["registrar"], row["source"], row["role"], identity, canonical,
                                                    exposure=exposure)})
        require(status != "complete" or required <= screened and not unresolved_binding
                and self.inventory["git"]["status"] != "incomplete"
                and not self.inventory.get("changed_during_check")
                and all(row["reason"] == DECLARED_EXCLUSION or row["git_status"] == "ignored"
                        for row in self.inventory["omissions"]),
                "Active coverage gaps prevent a complete instruction review.")
        claims = array_value(self.review.get("claims"), "claims")
        reviewed = set()
        for row in claims:
            row = object_value(row, "claim")
            path = self.reference(row.get("source"), positioned=True)
            require(path in screened and self.sources[path].get("canonical_path", path) == path,
                    "Claims must refer to screened canonical sources; use the binding for registered aliases.")
            disposition = row.get("disposition")
            require(nonblank(row.get("claim")) and disposition in {"restates", "enforceable", "judgment", "preserved", "unresolved"},
                    "Each claim needs a summary and valid disposition.")
            evidence = object_value(row.get("evidence"), "claim evidence")
            require(nonblank(evidence.get("reason")), "Each claim needs an evidence explanation.")
            references = array_value(evidence.get("sources"), "claim evidence sources")
            require(references or disposition not in {"restates", "enforceable"},
                    "A mechanical claim needs a cited owner or implementation seam.")
            for ref in references:
                self.reference(ref)
            require(disposition != "enforceable" or nonblank(evidence.get("acceptance")),
                    "An enforceable claim needs an acceptance check.")
            reviewed.add(path)
        git = self.inventory["git"]
        tracked = git["status"].replace("_", " ")
        if git["tracked_paths"] is not None:
            tracked += f" ({git['hashed_tracked_paths']}/{git['tracked_paths']})"
        filesystem = self.inventory["coverage"].replace("_", " ")
        line = (f"Tracked coverage is {tracked}. Filesystem coverage is {filesystem}. "
                f"Instruction review is {status} ({len(screened)} screened paths, {len(reviewed)} sources with claims).")
        return line

    def evaluation_plan(self):
        evaluation = object_value(self.review.get("evaluation"), "evaluation")
        require(self.inventory.get("evaluation_plan_version", 1) == 1, "Unsupported evaluation plan version.")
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
            body.extend(self.evaluation_tasks(plan, tasks))
        return "\n".join([*body, "", "## Scorecard", "", SCORECARD, ""])

    def evaluation_tasks(self, plan, tasks):
        require(set(plan) == {"tasks", "minimum_gain", "leak_probes"} and 1 <= len(tasks) <= 2,
                "Plan one or two tasks, a pruning threshold, and leakage probes.")
        gain = plan["minimum_gain"]
        require(type(gain) is int and 1 <= gain <= 10, "The pruning threshold must be 1 to 10 points.")
        probes = self.plan_checks(plan["leak_probes"], "leakage probes")
        body = ["## Tasks and scoring"]
        names = set()
        for task in tasks:
            task = object_value(task, "evaluation task")
            require(set(task) == {"name", "source", "request", "rubric", "hard_gates"},
                    "Each task needs a name, cited source, request, rubric, and hard gates.")
            name = plan_text(task["name"], "the task name")
            require(name not in names, "Evaluation task names must be distinct.")
            names.add(name)
            path = self.reference(task["source"], positioned=True)
            where = task["source"].get("lines") or task["source"]["field"]
            location = f"lines {where[0]}–{where[-1]}" if isinstance(where, list) else f"field {where}"
            location = plan_text(f"{path}, {location}", "the task source")
            request = plan_text(task["request"], "the representative request")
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
            "## Pruning decision", "",
            "Register the exact plan digest before collecting results. Choose the smallest treatment that clears all "
            f"hard gates. Retain a larger treatment only if it clears the same gates and improves the mean of task "
            f"medians by at least {gain}/10 points over the smaller treatment. Report per-task medians, hard-gate "
            "outcomes, and the registered decision. Preserve every attempt and distinguish never-opened, injected-only, "
            "and unavailable sources. Verify replacement enforcement before pruning and use regressions for recurring "
            "checkable failures.",
        ]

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
        require(len(brief.split()) <= 350, "Keep the main report within 350 words and link supporting detail.")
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


def run(args, builder):
    if args.command == "audit-agent-instructions":
        return prepare(args, builder)
    review = ReportReview(args.workspace, builder)
    coverage = review.validate_evidence()
    evaluation = review.evaluation_plan()
    result = {"coverage_line": coverage}
    if args.bindings:
        result["bindings"] = review.bindings
    if args.coverage_only:
        if evaluation is not None:
            result["evaluation_plan"] = evaluation
        builder.emit({"outcome": "review_validated", "study_status_line": UNRUN, "scorecard": SCORECARD, **result})
    else:
        review.validate_report(coverage, evaluation)
        builder.emit({"outcome": "report_validated", "study_status": "unrun", **result})
    return builder.EXIT_COMPLETED
