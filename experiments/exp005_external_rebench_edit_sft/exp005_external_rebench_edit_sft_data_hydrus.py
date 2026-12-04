# %% [markdown]
# # exp005_external_rebench_edit_sft: external task preparation
# Replay gold-derived edits with the official tools. Split repositories before expansion.


# %% [markdown]
# ## Contents
# 1. Imports
# 2. Input and split helpers
# 3. External environment and tools
# 4. Teacher generation helpers
# 5. Setup and input checks
# 6. Replay tasks
# 7. Save corpus and diagnostics


# %% [markdown]
# ## 1. Imports


# %%
from __future__ import annotations

import copy
import glob
import gzip
import hashlib
import importlib
import importlib.metadata
import json
import lzma
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import traceback
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

import yaml

DATA_STARTED = time.monotonic()


# %% [markdown]
# ## 2. Input and split helpers


# %%


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def resume_issue(directory, contract, inherited_contract=None):
    directory = Path(directory)
    receipt = directory / "issue_checkpoint.json"
    if not receipt.exists():
        return None
    checkpoint = json.loads(receipt.read_text())
    expected = contract
    if inherited_contract is not None:
        if any(contract[key] != inherited_contract[key] for key in ("task", "input")):
            raise ValueError("issue_resume_inherited_identity_mismatch")
        expected = inherited_contract
    if checkpoint["contract"] != expected:
        raise ValueError("issue_resume_contract_mismatch")
    for name, expected in checkpoint["files"].items():
        if file_sha(safe_path(directory, name)) != expected:
            raise ValueError("issue_resume_content_mismatch")
    audit = json.loads((directory / "audit.json").read_text())
    examples = json.loads((directory / "examples.json").read_text())
    if examples and not audit.get("environment_verified"):
        raise ValueError("failed_issue_has_teacher_examples")
    return audit, examples


def seal_issue(directory, contract, audit, examples):
    directory = Path(directory)
    save_json(directory / "audit.json", audit)
    save_json(directory / "examples.json", examples)
    files = {
        str(path.relative_to(directory)): file_sha(path)
        for path in directory.rglob("*")
        if path.is_file()
        and path.name != "issue_checkpoint.json"
        and "workspace" not in path.relative_to(directory).parts
    }
    save_json(directory / "issue_checkpoint.json", {"contract": contract, "files": files})


def safe_path(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or ".git" in relative.parts:
        raise ValueError(f"Unsafe source path: {name}")
    result = (Path(root) / name).resolve()
    if not result.is_relative_to(Path(root).resolve()):
        raise ValueError(f"Source path escapes workspace: {name}")
    return result


def changed_tokens(patch):
    lines = [
        line
        for line in patch.splitlines()
        if line[:1] in {"+", "-"} and not line.startswith(("+++", "---"))
    ]
    return re.findall(r"\w+|[^\w\s]", "\n".join(lines))


def shingles(tokens, size):
    return {tuple(tokens[i : i + size]) for i in range(len(tokens) - size + 1)}


def identity_keys(row, canonical_repo=None):
    keys = {
        (name, str(row[name]).strip().lower())
        for name in ("issue_url", "pr_url", "commit_url", "merge_commit_sha", "commit_sha")
        if row.get(name)
    }
    # Dataset instance IDs preserve the original PR number. Scope it to repo.
    keys.add(("instance", row["instance_id"].lower()))
    issue = re.search(r"[-_](\d+)$", row["instance_id"])
    if issue and canonical_repo:
        keys.add(("source_issue", canonical_repo.lower(), issue.group(1)))
    metadata = row.get("meta") or {}
    for name in ("issue_url", "pr_url", "commit_url", "merge_commit_sha", "commit_sha"):
        if metadata.get(name):
            keys.add((name, str(metadata[name]).strip().lower()))
    for url in re.findall(
        r"https://github.com/[^\s)<>]+/(?:issues|pull|commit)/[\w-]+", row.get("origin_urls", "")
    ):
        keys.add(("url", url.lower().rstrip("/")))
    return keys


def split_tasks(rows, public_rows, ancestry, policy):
    """Group BEFORE filtering or teacher expansion; retain exclusion evidence."""
    all_rows = [(False, row) for row in rows] + [(True, row) for row in public_rows]
    parent = {}

    def find(repo):
        parent.setdefault(repo, repo)
        if parent[repo] != repo:
            parent[repo] = find(parent[repo])
        return parent[repo]

    def union(a, b):
        left, right = sorted((find(a), find(b)))
        parent[right] = left

    unavailable_repos = set()
    for _, row in all_rows:
        repo = row["repo"].lower()
        if repo not in ancestry or (
            not ancestry[repo].get("verified") and not ancestry[repo].get("unavailable_reason")
        ):
            raise ValueError(f"Fork ancestry not verified: {repo}")
        if not ancestry[repo].get("verified"):
            unavailable_repos.add(repo)
        union(repo, ancestry[repo]["source"].lower())
    # Exact source identities join fork/repo groups even if the row is later ineligible.
    identity_owner, token_sets, base_sets = {}, [], []
    duplicate_of = {}
    candidate_index = defaultdict(set)
    uncertain, long_rows = set(), set()
    for index, (_, row) in enumerate(all_rows):
        keys = identity_keys(row, ancestry[row["repo"].lower()]["source"])
        tokens = changed_tokens(row.get("patch", ""))
        paths = tuple(re.findall(r"^\+\+\+ (.+)$", row.get("patch", ""), re.MULTILINE))
        exact = (paths, tuple(tokens))
        if exact:
            scope = (
                ancestry[row["repo"].lower()]["source"].lower()
                if len(tokens) < policy["near_min_tokens"]
                else "all_repos"
            )
            if tokens:
                keys.add(("patch", scope, digest(exact)))
        for key in keys:
            if key in identity_owner:
                other = identity_owner[key]
                union(row["repo"].lower(), all_rows[other][1]["repo"].lower())
                duplicate_of.setdefault(index, other)
            else:
                identity_owner[key] = index
        is_long = len(tokens) >= policy["near_min_tokens"]
        token_set = shingles(tokens, policy["ngram_size"]) if is_long else set()
        base = set(row.get("base_code_fingerprints", []))
        unavailable = row["repo"].lower() in unavailable_repos
        if is_long:
            possible = set().union(*(candidate_index[value] for value in base))
            possible |= long_rows if unavailable else uncertain
            for other in sorted(possible):
                other_set = token_sets[other]
                score = len(token_set & other_set) / max(1, len(token_set | other_set))
                if score >= policy["near_jaccard"] and (
                    base & base_sets[other] or unavailable or other in uncertain
                ):
                    union(row["repo"].lower(), all_rows[other][1]["repo"].lower())
                    duplicate_of.setdefault(index, other)
            for value in base:
                candidate_index[value].add(index)
            long_rows.add(index)
            if unavailable:
                uncertain.add(index)
        token_sets.append(token_set)
        base_sets.append(base)
    public_groups = {find(row["repo"].lower()) for public, row in all_rows if public}
    unavailable_groups = {find(repo) for repo in unavailable_repos}
    members = defaultdict(set)
    for repo in parent:
        members[find(repo)].add(repo)
    groups = sorted(
        set(members) - public_groups - unavailable_groups,
        key=lambda group: hashlib.sha256(
            (policy["split_prefix"] + ":".join(sorted(members[group]))).encode()
        ).hexdigest(),
    )
    first, second = math.floor(len(groups) * 0.8), math.floor(len(groups) * 0.9)
    group_split = {
        group: "train" if i < first else "dev" if i < second else "confirm"
        for i, group in enumerate(groups)
    }
    accepted, rejected = [], []
    for index, row in enumerate(rows):
        group = find(row["repo"].lower())
        reason = None
        if group in public_groups:
            reason = "public_repository_or_connected_duplicate"
        elif group in unavailable_groups:
            reason = "unverified_repository_metadata_or_connected_duplicate"
        elif row.get("language") != "python":
            reason = "not_python"
        elif row.get("license") not in policy["licenses"]:
            reason = "unsupported_or_unknown_license"
        elif not all(
            row.get(key)
            for key in ("base_commit", "problem_statement", "patch", "test_patch", "install_config")
        ):
            reason = "missing_required_field"
        elif index in duplicate_of:
            reason = "duplicate_issue_or_patch"
        if reason:
            rejected.append(
                {
                    "instance_id": row["instance_id"],
                    "repo": row["repo"],
                    "reason": reason,
                    "duplicate_of": duplicate_of.get(index),
                }
            )
        else:
            accepted.append(
                {**row, "group_repos": sorted(members[group]), "split": group_split[group]}
            )
    return {
        "tasks": accepted,
        "excluded": rejected,
        "group_splits": [{"repos": sorted(members[g]), "split": group_split[g]} for g in groups],
        "counts": dict(Counter(row["split"] for row in accepted)),
    }


# %% [markdown]
# ## 3. External environment and tools


# %%


def run_checked(argv, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, text=True, **kwargs).stdout


def run_task_command(argv, *, timeout, **kwargs):
    """A timed-out shell must not leave pip/compiler/pytest children running."""
    if kwargs.pop("capture_output", False):
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            raise subprocess.TimeoutExpired(argv, timeout, output=stdout, stderr=stderr) from None
        except BaseException:
            # The corpus deadline also has to terminate shell descendants.
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def restore_snapshot(task, snapshot, workspace):
    """Input is git archive of exactly base_commit, never a future Git history."""
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    with tarfile.open(snapshot) as archive:
        for item in archive.getmembers():
            destination = (workspace / item.name).resolve()
            if not destination.is_relative_to(workspace.resolve()) or item.issym() or item.islnk():
                raise ValueError("unsafe_snapshot_member")
        archive.extractall(workspace, filter="data")
    run_checked(["git", "init", "-q"], cwd=workspace)
    run_checked(["git", "add", "."], cwd=workspace)
    run_checked(
        [
            "git",
            "-c",
            "user.name=teacher",
            "-c",
            "user.email=teacher@localhost",
            "commit",
            "-qm",
            task["base_commit"],
        ],
        cwd=workspace,
    )


def test_node_contract_sha256(task):
    """Bind a spelling correction to the immutable task and grading inputs."""
    value = {key: task[key] for key in ("instance_id", "base_commit", "test_patch")}
    value["test_cmd"] = task["install_config"]["test_cmd"]
    for key in ("FAIL_TO_PASS", "PASS_TO_PASS"):
        value[key] = json.loads(task[key]) if isinstance(task[key], str) else task[key]
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def test_nodes(task, settings=None):
    def unpack(value):
        return json.loads(value) if isinstance(value, str) else value

    fail = unpack(task["FAIL_TO_PASS"])
    passed = unpack(task["PASS_TO_PASS"])
    if not fail or any(not isinstance(node, str) or not node for node in [*fail, *passed]):
        raise ValueError("missing_required_test_nodes")
    policy = (settings or {}).get("test_node_mappings", {}).get(task.get("instance_id"))
    if policy is None:
        return fail, passed
    if policy["base_commit"] != task["base_commit"] or policy[
        "source_contract_sha256"
    ] != test_node_contract_sha256(task):
        raise ValueError("test_node_mapping_contract_mismatch")
    aliases = policy["pass_to_pass"]
    if (
        not isinstance(aliases, dict)
        or not aliases
        or not set(aliases) <= set(passed)
        or set(aliases) & set(fail)
    ):
        raise ValueError("test_node_mapping_must_preserve_fail_to_pass")
    targets = []
    for short, names in aliases.items():
        if (
            not isinstance(names, list)
            or not names
            or any(
                not isinstance(name, str)
                or not name.strip()
                or name == short
                or name.split(maxsplit=1)[0] != short
                for name in names
            )
        ):
            raise ValueError("test_node_mapping_invalid_expansion")
        targets.extend(names)
    if len(targets) != len(set(targets)) or set(targets) & set([*fail, *passed]):
        raise ValueError("test_node_mapping_overlapping_targets")
    # Explicit fixed names, never a live prefix match or a successful candidate.
    passed = [name for node in passed for name in aliases.get(node, [node])]
    return fail, passed


def task_dependency_constraints(task, settings):
    """Limit a repair to the recorded task and immutable base commit."""
    policy = settings.get("dependency_compatibility", {}).get(task["instance_id"])
    if policy is None:
        return []
    if policy["base_commit"] != task["base_commit"]:
        raise ValueError("dependency_compatibility_base_commit_mismatch")
    requirements = policy["requirements"]
    if not requirements or any(
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*==[A-Za-z0-9][A-Za-z0-9_.+!-]*", row)
        for row in requirements
    ):
        raise ValueError("dependency_compatibility_requires_exact_versions")
    names = [re.sub(r"[-_.]+", "-", row.split("==")[0]).lower() for row in requirements]
    if len(names) != len(set(names)):
        raise ValueError("duplicate_dependency_compatibility_package")
    return list(requirements)


def apply_dependency_constraints(task, settings, env, output):
    """Apply the same constraint to online install, wheel collection and offline replay."""
    requirements = task_dependency_constraints(task, settings)
    # Never inherit an unrelated user's constraints or uv exclusions.
    for name in ("PIP_CONSTRAINT", "PIP_BUILD_CONSTRAINT", "UV_CONSTRAINT", "UV_BUILD_CONSTRAINT"):
        env.pop(name, None)
    if requirements:
        path = Path(output) / "compatibility_constraints.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(requirements) + "\n")
        env["PIP_CONSTRAINT"] = str(path.resolve())
        env["UV_CONSTRAINT"] = str(path.resolve())
    return requirements


def verify_dependency_constraints(installed, requirements):
    versions = {}
    for row in installed.splitlines():
        if "==" in row and not row.startswith("#"):
            name, version = row.strip().split("==", 1)
            versions[re.sub(r"[-_.]+", "-", name).lower()] = version
    for requirement in requirements:
        name, version = requirement.split("==")
        if versions.get(re.sub(r"[-_.]+", "-", name).lower()) != version:
            raise ValueError("dependency_compatibility_version_mismatch: " + requirement)


def task_test_runtime(task, settings):
    policy = settings.get("task_test_runtime", {}).get(task["instance_id"], {})
    if policy and policy["base_commit"] != task["base_commit"]:
        raise ValueError("test_runtime_base_commit_mismatch")
    return policy


def configure_test_command(task, settings, dependency_root, receipt, output):
    """Enable only the approved cache plugin and seed a fresh, verified inventory."""
    command = task["install_config"]["test_cmd"]
    policy = task_test_runtime(task, settings)
    if not policy:
        return command
    if receipt.get("test_runtime") != policy:
        raise ValueError("test_runtime_receipt_mismatch")
    inventory = policy["inventory"]
    for name in (inventory["raw_file"], inventory["json_file"]):
        source = (Path(dependency_root) / name).resolve()
        if not source.is_relative_to(Path(dependency_root).resolve()):
            raise ValueError("test_runtime_input_path_escapes")
        if hashlib.sha256(source.read_bytes()).hexdigest() != receipt["files"].get(name):
            raise ValueError("test_runtime_input_sha_mismatch")
    cache = Path(output).resolve() / "pytest_cache"
    if cache.exists():
        raise ValueError("test_runtime_cache_must_be_fresh")
    target = (cache / "v" / inventory["cache_key"]).resolve()
    if not target.is_relative_to(cache / "v"):
        raise ValueError("test_runtime_cache_path_escapes")
    data = json.loads((Path(dependency_root) / inventory["json_file"]).read_text())
    if data.get("project") != inventory["project"] or not data.get("count"):
        raise ValueError("test_runtime_inventory_invalid")
    argv = shlex.split(command)
    if argv[0] != "pytest" or argv.count("no:cacheprovider") != 1:
        raise ValueError("test_runtime_expected_cache_disable_option_missing")
    index = argv.index("no:cacheprovider")
    if not index or argv[index - 1] != "-p":
        raise ValueError("test_runtime_unexpected_cache_disable_option")
    argv[index] = "cacheprovider"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(data))
    argv.extend(["-o", "cache_dir=" + str(cache)])
    effective = shlex.join(argv)
    (Path(output) / "test_runtime.json").write_text(
        json.dumps(
            {
                "policy": policy,
                "original_command": command,
                "effective_command": effective,
                "inventory_sha256": receipt["files"][inventory["json_file"]],
                "test_nodes_or_acceptance_changed": False,
            },
            indent=2,
        )
    )
    return effective


def parse_junit(path, required):
    tree = ET.parse(path)
    observed = {}
    for case in tree.iter("testcase"):
        file = case.get("file", "").replace("\\", "/")
        classname = case.get("classname", "")
        name = case.get("name", "")
        outcome = "passed"
        for tag in ("error", "failure", "skipped"):
            if case.find(tag) is not None:
                outcome = tag
                break
        # pytest xunit1 includes file. classname also contains nested classes.
        if not file:
            parts = classname.split(".")
            position = next((i for i, part in enumerate(parts) if part[:1].isupper()), len(parts))
            file = "/".join(parts[:position]) + ".py"
            classes = parts[position:]
        else:
            dotted = file.removesuffix(".py").replace("/", ".")
            classes = classname.removeprefix(dotted).strip(".").split(".")
            classes = [part for part in classes if part]
        node = "::".join([file, *classes, name])
        if node in observed:
            raise ValueError(f"duplicate_junit_node: {node}")
        observed[node] = outcome
    return {node: observed.get(node, "missing") for node in required}


def verify_junit_report(task, settings, report, returncode):
    """Grade saved or fresh JUnit using the same complete test requirements."""
    report = Path(report)
    fail, passed = test_nodes(task, settings)
    states = parse_junit(report, [*fail, *passed]) if report.exists() else {}
    verification = {
        "returncode": returncode,
        "tests": states,
        "resolved": returncode == 0
        and bool(states)
        and all(states.get(node) == "passed" for node in [*fail, *passed]),
        "fail_to_pass_all_failed": bool(states)
        and all(states.get(node) == "failure" for node in fail)
        and all(states.get(node) == "passed" for node in passed),
        "collection_errors": [
            case.get("name")
            for case in ET.parse(report).iter("testcase")
            if case.find("error") is not None
            and "collect" in case.find("error").get("message", "").lower()
        ]
        if report.exists()
        else [],
    }
    policy = settings.get("test_node_mappings", {}).get(task.get("instance_id"))
    if policy:
        verification["test_node_mapping"] = policy
    return verification


def install_task_offline(task, venv, workspace, output, wheelhouse, settings, runner=None):
    """Replay original install commands in a fresh environment using saved wheels only."""
    runner = run_task_command if runner is None else runner
    venv, workspace, output, wheelhouse = map(Path, (venv, workspace, output, wheelhouse))
    output.mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        PATH=str(venv / "bin") + os.pathsep + os.environ.get("PATH", ""),
        PIP_NO_INDEX="1",
        PIP_FIND_LINKS=str(wheelhouse.resolve()),
        PIP_NO_CACHE_DIR="1",
        PIP_CONFIG_FILE=os.devnull,
        UV_OFFLINE="1",
        UV_FIND_LINKS=str(wheelhouse.resolve()),
        UV_NO_CACHE="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    constraints = apply_dependency_constraints(task, settings, env, output)
    deadline = time.monotonic() + settings["install_timeout_seconds"]
    logs = []

    def execute(argv, stage):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("external_environment_install_deadline")
        started = time.monotonic()
        entry = {"stage": stage, "command": argv}
        print(json.dumps({"stage": stage, "instance_id": task["instance_id"]}), flush=True)
        try:
            result = runner(
                argv, cwd=workspace, env=env, capture_output=True, text=True, timeout=remaining
            )
            entry.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr)
            if result.returncode:
                raise RuntimeError("external_environment_install_failed: " + stage)
            return result.stdout
        except subprocess.TimeoutExpired as error:
            entry.update(
                error="timeout",
                stdout=error.stdout.decode(errors="replace")
                if isinstance(error.stdout, bytes)
                else error.stdout,
                stderr=error.stderr.decode(errors="replace")
                if isinstance(error.stderr, bytes)
                else error.stderr,
            )
            raise
        except Exception as error:
            entry["error"] = str(error)
            raise
        finally:
            entry["elapsed_seconds"] = time.monotonic() - started
            logs.append(entry)
            (output / "installation.json").write_text(json.dumps(logs, indent=2))

    version = execute(
        [
            str(venv / "bin/python"),
            "-c",
            "import sys; print(f'{sys.version_info.major}{sys.version_info.minor}')",
        ],
        "verify_python",
    )
    required = re.search(r"python_base_(\d+)", task["install_config"].get("base_image_name", ""))
    if required and version.strip() != required.group(1):
        raise RuntimeError("external_python_version_mismatch")
    execute(
        [
            sys.executable,
            "-m",
            "pip",
            "--python",
            str(venv / "bin/python"),
            "install",
            "--no-index",
            "--find-links",
            str(wheelhouse.resolve()),
            "pip",
        ],
        "bootstrap_pip",
    )
    for command in task["install_config"].get("install", []):
        execute(["bash", "-c", command], "task_install")
    freeze = execute([str(venv / "bin/python"), "-m", "pip", "freeze"], "freeze")
    (output / "dependencies.txt").write_text(freeze)
    verify_dependency_constraints(freeze, constraints)
    return {
        "python_version": version.strip(),
        "installed": freeze,
        "compatibility_constraints": constraints,
    }


class ExternalEnvironment:
    """One isolated venv per task; apply test_patch only in fresh grading copies."""

    def __init__(self, task, inputs, output, settings):
        excluded = settings.get("environment_exclusions", {}).get(task["instance_id"])
        if excluded:
            if excluded["base_commit"] != task["base_commit"]:
                raise ValueError("environment_exclusion_base_commit_mismatch")
            raise RuntimeError("external_environment_excluded: " + excluded["reason"])
        from swegemma.sandbox import SubprocessManager

        self.task, self.inputs, self.output, self.settings = (
            task,
            Path(inputs),
            Path(output),
            settings,
        )
        self.output.mkdir(parents=True, exist_ok=True)
        # Later preserved parts take precedence over the original seed. A recorded
        # failure must not fall back to an older successful receipt.
        dependency_roots = [self.inputs, *map(Path, settings.get("dependency_dirs", []))]
        self.dependency_root = next(
            (
                root
                for root in reversed(dependency_roots)
                if (root / "dependency_receipts" / (task["instance_id"] + ".json")).is_file()
            ),
            None,
        )
        if self.dependency_root is None:
            raise RuntimeError("external_dependency_receipt_missing")
        receipt = json.loads(
            (
                self.dependency_root / "dependency_receipts" / (task["instance_id"] + ".json")
            ).read_text()
        )
        (self.output / "dependency_receipt.json").write_text(json.dumps(receipt, indent=2))
        if receipt.get("instance_id") != task["instance_id"]:
            raise ValueError("external_dependency_receipt_identity_mismatch")
        if not receipt.get("ready"):
            raise RuntimeError(
                "external_dependency_preparation_failed: " + str(receipt.get("reason"))
            )
        constraints = task_dependency_constraints(task, settings)
        if receipt.get("compatibility_constraints", []) != constraints:
            raise ValueError("external_dependency_constraints_receipt_mismatch")
        verify_dependency_constraints(receipt.get("installed", ""), constraints)
        if receipt.get("test_runtime", {}) != task_test_runtime(task, settings):
            raise ValueError("test_runtime_receipt_mismatch")
        self.receipt = receipt
        self.manager = SubprocessManager(system_site_packages=False)
        self.sandbox_id = self.manager.start()
        try:
            self.workspace = Path(self.manager.sandboxes[self.sandbox_id]["workspace"])
            self.venv = Path(self.manager.sandboxes[self.sandbox_id]["venv"])
            self._restore(dependency_roots)
        except BaseException:
            self.close()
            raise

    def _restore(self, dependency_roots):
        task, settings = self.task, self.settings
        base_image = task["install_config"].get("base_image_name", "")
        match = re.search(r"python_base_(\d)(\d+)", base_image)
        if match:
            version = match.group(1) + "." + match.group(2)
            interpreter = next(
                (
                    root / "interpreters" / version / "bin/python3"
                    for root in dependency_roots
                    if (root / "interpreters" / version / "bin/python3").is_file()
                ),
                self.inputs / "interpreters" / version / "bin/python3",
            )
            if interpreter.exists():
                portable = Path(settings["dependency_python_cache_dir"]) / "runtime" / version
                if not portable.exists():
                    shutil.copytree(interpreter.parents[1], portable, symlinks=False)
                interpreter = portable / "bin/python3"
                interpreter.chmod(interpreter.stat().st_mode | 0o111)
                shutil.rmtree(self.venv)
                run_checked([str(interpreter), "-m", "venv", str(self.venv)])
        snapshot_name = task.get("snapshot_file", "snapshots/" + task["instance_id"] + ".tar")
        self.snapshot = next(
            (root / snapshot_name for root in dependency_roots if (root / snapshot_name).is_file()),
            self.inputs / snapshot_name,
        )
        restore_snapshot(task, self.snapshot, self.workspace)

    def install(self):
        wheelhouse = self.dependency_root / "wheels" / self.task["instance_id"]
        return install_task_offline(
            self.task, self.venv, self.workspace, self.output, wheelhouse, self.settings
        )

    def tools(self, config):
        from swegemma.budget import EvaluationBudget
        from swegemma.context import SwegemmaContext

        # Reset context for a teacher replay, with the parent's actual tool limits.
        context = SwegemmaContext(
            docker_manager=self.manager,
            container_id=self.sandbox_id,
            problem_statement=self.task["problem_statement"],
            repo=self.task["repo"],
            # Length probes are data preparation, not simulated model actions.
            # replay_teacher checks the final, retained sequence's call count.
            budget=EvaluationBudget(tool_calls=None, time_minutes=None, turns=None),
        )
        return context.create_tools()

    def verify(self, patch, label):
        # Same dependencies, clean source; test modifications never enter agent workspace.
        if label == "model":
            from swegemma.harness.verification import strip_protected_files_from_patch
            from swegemma.models.task import extract_test_files_from_patch

            patch = strip_protected_files_from_patch(
                patch, extra_protected_paths=extract_test_files_from_patch(self.task["test_patch"])
            )
        output = self.output / label
        grading = ExternalEnvironment(self.task, self.inputs, output, self.settings)
        try:
            return self._verify_in_environment(grading, patch, label)
        finally:
            grading.close()

    def _verify_in_environment(self, grading, patch, label):
        root, output = grading.workspace, grading.output
        for name, text in (("source.patch", patch), ("tests.patch", self.task["test_patch"])):
            path = output / name
            path.write_text(text)
            if text.strip():
                run_checked(["git", "apply", str(path.resolve())], cwd=root)
        # Rebuild against this patched source in an independent venv. Reusing the
        # agent venv or its base-tree binaries can grade the wrong implementation.
        grading.install()
        test_nodes(self.task, self.settings)
        report = output / "junit.xml"
        # Execute the dataset's test command. Append a JUnit sink only for pytest.
        # Non-pytest runners are recorded as unsupported BEFORE model comparisons.
        command = configure_test_command(
            self.task, self.settings, grading.dependency_root, grading.receipt, output
        )
        if "pytest" not in command:
            raise ValueError("external_test_runner_not_supported")
        command += " --junitxml=" + shlex.quote(str(report.resolve())) + " -o junit_family=xunit1"
        env = dict(
            os.environ,
            PATH=str(grading.venv / "bin") + os.pathsep + os.environ.get("PATH", ""),
            PYTHONPATH=str(root / "src") + os.pathsep + str(root),
            PYTHONDONTWRITEBYTECODE="1",
        )
        env = hydrus_test_environment(self.task, self.settings, env, output)
        print(
            json.dumps(
                {"stage": "test_started", "instance_id": self.task["instance_id"], "label": label}
            ),
            flush=True,
        )
        try:
            result = run_task_command(
                ["bash", "-c", command],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                timeout=self.settings["test_timeout_seconds"],
            )
        except subprocess.TimeoutExpired as error:
            for name, text in (("stdout", error.stdout), ("stderr", error.stderr)):
                (output / (name + ".txt")).write_text(
                    text.decode(errors="replace") if isinstance(text, bytes) else text or ""
                )
            raise
        (output / "stdout.txt").write_text(result.stdout)
        (output / "stderr.txt").write_text(result.stderr)
        verification = verify_junit_report(self.task, self.settings, report, result.returncode)
        (output / "verification.json").write_text(json.dumps(verification, indent=2))
        return verification

    def close(self):
        self.manager.stop(self.sandbox_id)


def official_schemas(tools, names):
    from google.adk.tools import FunctionTool

    declarations = []
    for name in names:
        declaration = (
            FunctionTool(tools[name])
            ._get_declaration()
            .model_dump(mode="json", exclude_none=True, by_alias=True)
        )
        parameters = declaration.get("parameters", declaration.get("parametersJsonSchema", {}))

        def lower_types(value):
            if isinstance(value, dict):
                return {
                    k: v.lower() if k == "type" and isinstance(v, str) else lower_types(v)
                    for k, v in value.items()
                }
            if isinstance(value, list):
                return [lower_types(v) for v in value]
            return value

        declarations.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": declaration.get("description", ""),
                    "parameters": lower_types(parameters),
                },
            }
        )
    return declarations


# %%


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def select_official_wheels(config):
    runtime = config["runtime"]
    wheelhouse = Path(runtime["wheelhouse_dir"])
    expected = runtime.get("original_wheel_sha256", runtime["official_wheels"])
    preservation = runtime.get("official_wheel_preservation", {})
    manifest_sha = preservation.get("manifest_sha256")
    if manifest_sha:
        input_root = Path(preservation["input_root"])
        print(
            json.dumps(
                {
                    "stage": "locating_official_wheels",
                    "configured_directory": str(wheelhouse),
                    "configured_directory_exists": wheelhouse.is_dir(),
                    "manifest_sha256": manifest_sha,
                }
            ),
            flush=True,
        )
        configured_manifest = wheelhouse / "input_manifest.json"
        if configured_manifest.is_file() and sha256_file(configured_manifest) == manifest_sha:
            manifest_path = configured_manifest
        else:
            manifest_path = next(
                (
                    path
                    for path in sorted(input_root.rglob("input_manifest.json"))
                    if path.is_file() and sha256_file(path) == manifest_sha
                ),
                None,
            )
        if manifest_path is None:
            raise FileNotFoundError(
                f"Preserved official wheel manifest {manifest_sha} is not attached under "
                f"{input_root}; configured directory: {wheelhouse}"
            )
        wheelhouse = manifest_path.parent
        manifest = json.loads(manifest_path.read_text())
        proof = json.loads((wheelhouse / "verification.json").read_text())
        if (
            manifest["files"] != expected
            or manifest["version"] != runtime["official_wheelhouse_version"]
            or proof["manifest_sha256"] != manifest_sha
            or proof["all_files_verified"] is not True
            or proof["verified_files"] != len(expected)
        ):
            raise ValueError("Preserved official wheel manifest or verification differs")
        print(
            json.dumps(
                {
                    "stage": "official_wheel_manifest_resolved",
                    "directory": str(wheelhouse),
                    "manifest_sha256": manifest_sha,
                }
            ),
            flush=True,
        )
    selected = {}
    for name, expected_sha in expected.items():
        if Path(name).name != name or not name.endswith(".whl"):
            raise ValueError("Unsafe official wheel filename: " + name)
        path = wheelhouse / name
        if not manifest_sha and name in runtime.get("official_override_wheels", {}):
            path = Path(runtime["evaluation_environment"]["wheelhouse_dir"]) / f"official__{name}"
        if not path.is_file():
            raise FileNotFoundError("Required official wheel is missing: " + str(path))
        actual_sha = sha256_file(path)
        if actual_sha != expected_sha:
            raise ValueError(
                f"Official wheel SHA mismatch: {path}; "
                f"expected={expected_sha}; observed={actual_sha}"
            )
        selected[name] = path
    print(
        json.dumps(
            {
                "stage": "official_wheels_verified",
                "verified_files": len(selected),
                "manifest_sha256": manifest_sha,
            }
        ),
        flush=True,
    )
    return selected


def prepare_official_wheel_input(config):
    """Keep the parent's installer unchanged while resolving its fixed input."""
    runtime = config["runtime"]
    if runtime.get("official_wheel_preservation", {}).get("manifest_sha256"):
        selected = select_official_wheels(config)
        if not selected:
            raise ValueError("Preserved official wheel manifest is empty")
        runtime["wheelhouse_dir"] = str(next(iter(selected.values())).parent)
        # The complete preservation manifest already contains the original bytes
        # of every override wheel. Do not redirect the unchanged parent installer
        # back to its legacy Dataset after validating this input.
        runtime["official_override_wheels"] = {}


# %%


def install_offline_wheels(config):
    runtime = config["runtime"]
    expected_python = runtime["required_python_version"]
    actual_python = f"{sys.version_info.major}.{sys.version_info.minor}"
    if actual_python != expected_python:
        raise RuntimeError(
            f"Official wheelhouse requires Python {expected_python}; observed {actual_python}. "
            "Check the pinned Kaggle container image before installing wheels."
        )
    wheelhouse = Path(runtime["wheelhouse_dir"])
    selected = {}
    for name, digest in runtime.get("original_wheel_sha256", runtime["official_wheels"]).items():
        path = wheelhouse / name
        if name in runtime.get("official_override_wheels", {}):
            path = Path(runtime["evaluation_environment"]["wheelhouse_dir"]) / f"official__{name}"
        if not path.exists() or sha256_file(path) != digest:
            raise ValueError(f"Original official wheel content changed or missing: {name}")
        selected[name] = path
    os.environ.update(runtime["environment"])
    # Match the official starter's offline preparation for stripped +cu128 names.
    for pattern in (
        "/usr/local/lib/python*/dist-packages/*cutlass*.pth",
        "/usr/local/lib/python*/site-packages/*cutlass*.pth",
    ):
        for path in glob.glob(pattern):
            Path(path).unlink(missing_ok=True)
    wheel_dir = Path("/tmp/budget-fit-wheelhouse")
    wheel_dir.mkdir(exist_ok=True)
    wheels = []
    paths = (
        selected
        if "original_wheel_sha256" in runtime
        else {path.name: path for path in wheelhouse.glob("*.whl")}
    )
    for original_name, path in sorted(paths.items()):
        if "cutlass" in original_name.lower():
            continue
        name = (
            original_name.replace("cu128", "+cu128")
            if "cu128" in original_name and "+" not in original_name
            else original_name
        )
        target = wheel_dir / name
        target.unlink(missing_ok=True)
        target.symlink_to(path)
        wheels.append(str(target))
    if not wheels:
        raise FileNotFoundError("No offline wheels")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--force-reinstall",
            *wheels,
        ],
        check=True,
    )
    importlib.invalidate_caches()
    versions = {name: importlib.metadata.version(name) for name in runtime["official_versions"]}
    if versions != runtime["official_versions"]:
        raise RuntimeError(f"Installed official package versions differ: {versions}")
    return versions


# %% [markdown]
# ## 4. Teacher generation helpers


# %%


def is_test(name):
    path = PurePosixPath(name)
    return any(part in {"test", "tests", "__tests__"} for part in path.parts) or (
        path.name.startswith("test_") or path.name.endswith("_test.py")
    )


def patch_sections(patch):
    """Reject unsupported operations before parsing unified hunks."""
    if not patch.strip():
        raise ValueError("empty_patch")
    sections = []
    for block in re.split(r"(?=^diff --git )", patch, flags=re.MULTILINE):
        if not block.strip():
            continue
        if any(
            flag in block
            for flag in (
                "GIT binary patch",
                "Binary files ",
                "rename from ",
                "deleted file mode",
                "old mode ",
                "new mode ",
                "new file mode 120000",
                "new file mode 160000",
            )
        ):
            raise ValueError("unsupported_patch_operation")
        match = re.search(r"^\+\+\+ b/(.+)$", block, re.MULTILINE)
        if not match:
            raise ValueError("unsupported_patch_path")
        name = match.group(1)
        safe_path(Path.cwd(), name)
        if is_test(name):
            raise ValueError("source_patch_changes_tests")
        hunks = []
        for part in re.split(r"(?=^@@ )", block, flags=re.MULTILINE)[1:]:
            lines = part.splitlines(keepends=True)
            header = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", lines[0])
            if not header:
                raise ValueError("invalid_hunk")
            old, new = [], []
            for position, line in enumerate(lines[1:], 1):
                if line.startswith("\\ No newline"):
                    if old and lines[position - 1].startswith(("-", " ")):
                        old[-1] = old[-1].removesuffix("\n")
                    if new and lines[position - 1].startswith(("+", " ")):
                        new[-1] = new[-1].removesuffix("\n")
                elif line.startswith(" "):
                    old.append(line[1:])
                    new.append(line[1:])
                elif line.startswith("-"):
                    old.append(line[1:])
                elif line.startswith("+"):
                    new.append(line[1:])
                elif line.strip():
                    raise ValueError("invalid_hunk_line")
            old_count = int(header.group(2) or 1)
            new_count = int(header.group(4) or 1)
            if len(old) != old_count or len(new) != new_count:
                raise ValueError("hunk_line_count_mismatch")
            start = int(header.group(1)) - (1 if old_count else 0)
            hunks.append({"start": start, "old": "".join(old), "new": "".join(new)})
        if not hunks:
            raise ValueError("missing_hunks")
        sections.append({"path": name, "new_file": "--- /dev/null" in block, "hunks": hunks})
    if not sections or len({item["path"] for item in sections}) != len(sections):
        raise ValueError("invalid_patch_sections")
    return sorted(sections, key=lambda item: item["path"])


def plan_edits(root, patch):
    """Use reverse-order hunks and widen context until old_string is unique."""
    operations, expected = [], {}
    for section in patch_sections(patch):
        path = section["path"]
        file = safe_path(root, path)
        if section["new_file"]:
            if file.exists() or len(section["hunks"]) != 1:
                raise ValueError("invalid_new_file")
            text = section["hunks"][0]["new"]
            operations.append(
                {
                    "name": "write_file",
                    "arguments": {"filepath": path, "content": text},
                    "start": 0,
                    "end": 0,
                }
            )
            expected[path] = text
            continue
        text = file.read_bytes().decode("utf-8")
        for hunk in sorted(section["hunks"], key=lambda h: h["start"], reverse=True):
            lines = text.splitlines(keepends=True)
            start, old = hunk["start"], hunk["old"]
            length = len(old.splitlines(keepends=True))
            if "".join(lines[start : start + length]) != old:
                raise ValueError("base_hunk_mismatch")
            left, right = start, start + length
            while not old or text.count(old) != 1:
                if left == 0 and right == len(lines):
                    raise ValueError("nonunique_or_empty_edit")
                left, right = max(0, left - 1), min(len(lines), right + 1)
                old = "".join(lines[left:right])
            new = "".join(lines[left:start]) + hunk["new"] + "".join(lines[start + length : right])
            operations.append(
                {
                    "name": "edit_file",
                    "arguments": {
                        "filepath": path,
                        "old_string": old,
                        "new_string": new,
                        "allow_multiple": False,
                    },
                    "start": left,
                    "end": right,
                }
            )
            text = text.replace(old, new, 1)
        expected[path] = text
    return operations, expected


def call_message(name, arguments, index):
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": f"call_{index}",
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    }


def response_message(name, response, index):
    return {
        "role": "tool",
        "name": name,
        "tool_call_id": f"call_{index}",
        "content": json.dumps(response, ensure_ascii=False),
    }


def tokenize_edit(tokenizer, messages, tools, max_length):
    """Render the official template; loss covers exactly the last tool span."""
    rendered = tokenizer.apply_chat_template(
        messages, tools=tools, tokenize=False, add_generation_prompt=False, enable_thinking=True
    )
    boundary = rendered.rfind("<|turn>model\n")
    begin = rendered.find("<|tool_call>", boundary)
    end = rendered.rfind("<tool_call|>") + len("<tool_call|>")
    if begin < 0 or end <= begin:
        raise ValueError("missing_current_tool_span")
    # Empty thought is input context. Do not ask the template to invent reasoning.
    prefix = rendered[boundary + len("<|turn>model\n") : begin]
    if "<|channel>thought" not in prefix:
        rendered = rendered[:begin] + "<|channel>thought\n<channel|>" + rendered[begin:]
        begin = rendered.find("<|tool_call>", boundary)
        end = rendered.rfind("<tool_call|>") + len("<tool_call|>")
    encoded = tokenizer(rendered, add_special_tokens=False, return_offsets_mapping=True)
    ids, offsets = encoded["input_ids"], encoded["offset_mapping"]
    if len(ids) > max_length:
        return None
    selected = [i for i, (a, b) in enumerate(offsets) if b > a and a >= begin and b <= end]
    if not selected or offsets[selected[0]][0] != begin or offsets[selected[-1]][1] != end:
        raise ValueError("tool_span_token_boundary_mismatch")
    labels = [-100] * len(ids)
    for i in selected:
        labels[i] = ids[i]
    return {
        "input_ids": ids,
        "attention_mask": [1] * len(ids),
        "labels": labels,
        "supervised_tokens": len(selected),
    }


def replay_teacher(task, root, tools, schemas, tokenizer, config):
    """Actual official tools, atomic issue acceptance, no gold/test text in input."""
    operations, expected = plan_edits(root, task["patch"])
    examples, history = [], []
    for index, operation in enumerate(operations):
        name, arguments = operation["name"], operation["arguments"]
        base_messages = [
            {"role": "system", "content": config["agent"]["instruction"]},
            {"role": "user", "content": task["problem_statement"]},
        ]
        example, current_reads = None, []
        # Remove oldest completed turns first, THEN shrink current source context.
        attempts = [
            (count, config["teacher"]["context_lines"][0])
            for count in range(min(len(history), config["teacher"]["history"]), -1, -1)
        ]
        attempts += [(0, width) for width in config["teacher"]["context_lines"][1:]]
        for count, width in attempts:
            current_reads = []
            read_path = (
                arguments["filepath"]
                if name == "edit_file"
                else next((old["path"] for old in reversed(history) if old.get("path")), None)
            )
            if read_path:
                read_args = {"filepath": read_path}
                if name == "edit_file":
                    read_args.update(
                        start_line=max(1, operation["start"] + 1 - width),
                        end_line=max(1, operation["end"] + width),
                    )
                response = tools["read_file"](**read_args)
                if response.get("status") != "ok":
                    raise ValueError("teacher_read_failed")
                if (
                    name == "edit_file"
                    and arguments["old_string"].rstrip("\n") not in (response["content"])
                ):
                    if width == config["teacher"]["context_lines"][-1]:
                        raise ValueError("teacher_replacement_not_visible")
                    continue
                current_reads = [
                    call_message("read_file", read_args, f"r{index}"),
                    response_message("read_file", response, f"r{index}"),
                ]
            completed = [
                message
                for old in (history[-count:] if count else [])
                for message in old["messages"]
            ]
            target = call_message(name, arguments, f"e{index}")
            example = tokenize_edit(
                tokenizer,
                base_messages + completed + current_reads + [target],
                schemas,
                config["teacher"]["max_tokens"],
            )
            if example is not None:
                break
        if example is None:
            return [], {
                "reason": "issue_exceeds_token_window",
                "edits": len(operations),
                "files": len(expected),
            }
        response = tools[name](**arguments)
        if response.get("status") != "ok":
            raise ValueError("teacher_edit_failed")
        history.append(
            {
                "path": arguments["filepath"],
                "messages": current_reads + [target, response_message(name, response, f"e{index}")],
            }
        )
        if (
            sum(len(item["messages"]) // 2 for item in history)
            > config["agent"]["evaluation"]["max_tool_calls"]
        ):
            raise ValueError("teacher_tool_budget_exceeded")
        examples.append(
            {
                **example,
                "instance_id": task["instance_id"],
                "edit_index": index,
                "repo": task["repo"],
                "split": task["split"],
            }
        )
    for path, text in expected.items():
        if safe_path(root, path).read_bytes() != text.encode():
            raise ValueError("teacher_final_content_mismatch")
    actual = subprocess.run(
        ["git", "diff", "--no-ext-diff", "--binary", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    # Include new untracked files in git diff without altering their contents.
    new_files = [
        item["arguments"]["filepath"] for item in operations if item["name"] == "write_file"
    ]
    if new_files:
        subprocess.run(["git", "add", "--intent-to-add", "--", *new_files], cwd=root, check=True)
        actual = subprocess.run(
            ["git", "diff", "HEAD"], cwd=root, check=True, capture_output=True, text=True
        ).stdout
    identifiers = []
    for patch in (actual, task["patch"]):
        output = subprocess.run(
            ["git", "patch-id", "--stable"], input=patch, capture_output=True, text=True, check=True
        ).stdout.split()
        identifiers.append(output[0] if output else None)
    if identifiers[0] != identifiers[1] or not identifiers[0]:
        raise ValueError("teacher_patch_identity_mismatch")
    return examples, {
        "reason": None,
        "patch_sha256": digest(actual),
        "content_sha256": digest(expected),
        "edits": len(operations),
        "files": len(expected),
    }


# %%


def verify_tokenizers(training_dir, inference_dir):
    from transformers import AutoTokenizer

    trained, serving = [
        AutoTokenizer.from_pretrained(
            str(path), local_files_only=True, use_fast=True, trust_remote_code=False
        )
        for path in (training_dir, inference_dir)
    ]
    if (
        trained.get_vocab() != serving.get_vocab()
        or trained.all_special_ids != serving.all_special_ids
    ):
        raise ValueError("training_serving_tokenizer_mismatch")
    if not serving.chat_template:
        raise ValueError("missing_parent_chat_template")
    return serving


# %%


# %%


# %%


def corpus_config_digest(config):
    value = copy.deepcopy(config)
    value["runtime"].pop("kaggle", None)
    value["experiment"].pop("notebooks", None)
    value["external_data"].pop("corpus_recovery", None)
    value["external_data"].pop("dependency_preparation_next_source_sha256", None)
    return digest(value)


def checked_corpus_issue(root, task, expected_contract):
    directory = safe_path(root, "task_audits/" + task["instance_id"])
    checkpoint = json.loads((directory / "issue_checkpoint.json").read_text())
    contract = {"task": digest(task), **expected_contract}
    if checkpoint["contract"] != contract:
        raise ValueError("recovery_issue_contract_mismatch")
    if not {"audit.json", "examples.json"} <= checkpoint["files"].keys():
        raise ValueError("recovery_required_files_missing")
    if any(
        "workspace" in Path(n).parts or n == "issue_checkpoint.json" for n in checkpoint["files"]
    ):
        raise ValueError("recovery_unexpected_checkpoint_file")
    audit, examples = resume_issue(directory, contract)
    if audit["instance_id"] != task["instance_id"] or audit["split"] != task["split"]:
        raise ValueError("recovery_audit_identity_mismatch")
    if any(
        row["instance_id"] != task["instance_id"] or row["split"] != task["split"]
        for row in examples
    ):
        raise ValueError("recovery_example_identity_mismatch")
    if examples and (
        not audit.get("teacher_tests", {}).get("resolved") or task["split"] == "confirm"
    ):
        raise ValueError("recovery_examples_without_passing_tests")
    return checkpoint, audit, examples


def attach_corpus_recovery(config, output, split, input_manifest, package, consumer_config_digest):
    entry = config["external_data"].get("corpus_recovery")
    if not entry:
        return {}
    if (
        entry["consumer_config_sha256"] != consumer_config_digest
        or file_sha(Path(package) / "exp005_external_rebench_edit_sft_data_hydrus.py")
        != entry["consumer_source_sha256"]
    ):
        raise ValueError("recovery_consumer_contract_mismatch")
    paths = [
        p
        for p in Path(entry["input_root"]).rglob("input_manifest.json")
        if file_sha(p) == entry["manifest_sha256"]
    ]
    if len(paths) != 1:
        raise ValueError("recovery_pinned_manifest_missing_or_ambiguous")
    root = paths[0].parent
    manifest = json.loads(paths[0].read_text())
    proof = json.loads((root / "verification.json").read_text())
    if (
        manifest["plan_sha256"] != entry["plan_sha256"]
        or manifest["source_contract"] != entry["source_contract"]
        or proof["manifest_sha256"] != entry["manifest_sha256"]
        or not proof["all_files_verified"]
        or proof["verified_files"] != len(manifest["files"])
        or manifest["revision"] != config["external_data"]["revision"]
        or digest(input_manifest) != manifest["source_contract"]["input"]
    ):
        raise ValueError("recovery_input_contract_mismatch")
    for name, expected in manifest["files"].items():
        if file_sha(safe_path(root, name)) != expected:
            raise ValueError("recovery_input_content_mismatch")
    if digest(json.loads((root / "split_manifest.json").read_text())) != digest(split):
        raise ValueError("recovery_split_mismatch")
    tasks = {t["instance_id"]: t for t in split["tasks"]}
    ids = manifest["retained_tasks"]
    if len(ids) != len(set(ids)) or set(ids) & set(manifest["archived_tasks"]):
        raise ValueError("recovery_retained_task_set_invalid")
    result = {}
    for issue in ids:
        checkpoint, _, _ = checked_corpus_issue(root, tasks[issue], manifest["source_contract"])
        prefix = "task_audits/" + issue + "/"
        names = [prefix + n for n in checkpoint["files"]] + [prefix + "issue_checkpoint.json"]
        if any(n not in manifest["files"] for n in names):
            raise ValueError("recovery_checkpoint_not_in_manifest")
        for name in names:
            target = safe_path(output, name)
            if target.exists():
                raise ValueError("recovery_destination_not_empty")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(safe_path(root, name), target)
            if file_sha(target) != manifest["files"][name]:
                raise ValueError("recovery_restore_sha_mismatch")
        result[issue] = checkpoint["contract"]
    save_json(
        Path(output) / "inherited_corpus.json",
        {
            "manifest_sha256": entry["manifest_sha256"],
            "plan_sha256": entry["plan_sha256"],
            "retained_tasks": ids,
            "archived_tasks": manifest["archived_tasks"],
            "source_contract": manifest["source_contract"],
        },
    )
    print(
        json.dumps(
            {
                "stage": "corpus_recovery_attached",
                "retained_issues": len(result),
                "teacher_examples": manifest["teacher_examples"],
                "manifest_sha256": entry["manifest_sha256"],
            }
        ),
        flush=True,
    )
    return result


# %%


class CorpusDeadline(BaseException):
    """Bypass per-task Exception handlers and save only complete task results."""


class CorpusTimeBudget:
    def __init__(self, deadline):
        self.deadline = deadline

    def __enter__(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise CorpusDeadline()
        self.previous = signal.getsignal(signal.SIGALRM)
        signal.signal(signal.SIGALRM, self.expired)
        signal.setitimer(signal.ITIMER_REAL, remaining)
        return self

    def expired(self, *_):
        raise CorpusDeadline()

    def __exit__(self, *_):
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, self.previous)


# %% [markdown]
# ## Fixed offline Hydrus vocabulary

# %%


def hydrus_test_environment(task, settings, env, output):
    policy = settings.get("hydrus_offline_vocabulary")
    if not policy or task["instance_id"] not in policy["tasks"]:
        return dict(env)
    if task["base_commit"] != policy["tasks"][task["instance_id"]]["base_commit"]:
        raise ValueError("hydrus_vocabulary_base_commit_mismatch")
    if task["install_config"]["test_cmd"] != policy["tasks"][task["instance_id"]]["test_command"]:
        raise ValueError("hydrus_vocabulary_test_command_mismatch")
    root = Path(policy["directory"]).resolve()
    manifest_path = root / "manifest.json"
    if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != policy["manifest_sha256"]:
        raise ValueError("hydrus_vocabulary_manifest_mismatch")
    manifest = json.loads(manifest_path.read_text())
    for spec in manifest["sources"].values():
        path = (root / spec["file"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("hydrus_vocabulary_unsafe_path")
        if hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
            raise ValueError("hydrus_vocabulary_file_mismatch")
    plugin = Path(policy["plugin"]).resolve()
    if hashlib.sha256(plugin.read_bytes()).hexdigest() != policy["plugin_sha256"]:
        raise ValueError("hydrus_vocabulary_plugin_mismatch")
    destination = Path(output).resolve() / "offline_vocabulary"
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(plugin, destination / "_exp005_hydrus_vocabulary.py")
    # The command, original source, tests, JUnit parser and acceptance stay unchanged.
    result = dict(env)
    result["PYTHONPATH"] = str(destination) + os.pathsep + env.get("PYTHONPATH", "")
    result["PYTEST_PLUGINS"] = ",".join(
        dict.fromkeys(
            [p for p in env.get("PYTEST_PLUGINS", "").split(",") if p]
            + ["_exp005_hydrus_vocabulary"]
        )
    )
    result["EXP005_HYDRUS_VOCABULARY"] = str(manifest_path)
    result["EXP005_HYDRUS_VOCABULARY_SHA256"] = policy["manifest_sha256"]
    receipt = {
        "instance_id": task["instance_id"],
        "base_commit": task["base_commit"],
        "manifest_sha256": policy["manifest_sha256"],
        "plugin_sha256": policy["plugin_sha256"],
        "urls": sorted(manifest["sources"]),
        "test_command_changed": False,
        "test_nodes_or_acceptance_changed": False,
    }
    (destination / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"stage": "hydrus_vocabulary_ready", **receipt}), flush=True)
    return result


# %% [markdown]
# ## Verified saved corpus and assigned task range

# %%


def parallel_config_digest(config):
    value = copy.deepcopy(config)
    value["external_data"].pop("corpus_parallel", None)
    return corpus_config_digest(value)


def partition_corpus_tasks(tasks, retained_ids, worker_count, reserved_ids=None):
    ids = [task["instance_id"] for task in tasks]
    retained = list(retained_ids)
    if (
        len(ids) != len(set(ids))
        or len(retained) != len(set(retained))
        or not set(retained) <= set(ids)
        or worker_count < 1
    ):
        raise ValueError("corpus_partition_identity_invalid")
    retained_set = set(retained)
    reserved = list(reserved_ids or [])
    if (
        len(reserved) != len(set(reserved))
        or not set(reserved) <= set(ids)
        or retained_set.intersection(reserved)
    ):
        raise ValueError("corpus_reserved_identity_invalid")
    remaining = [issue for issue in ids if issue not in retained_set | set(reserved)]
    if len(remaining) < worker_count:
        raise ValueError("corpus_partition_empty_worker")
    size, extra = divmod(len(remaining), worker_count)
    groups, start = [], 0
    for index in range(worker_count):
        stop = start + size + (index < extra)
        selected = remaining[start:stop]
        groups.append({"index": index, "task_ids": selected, "task_ids_sha256": digest(selected)})
        start = stop
    if [issue for group in groups for issue in group["task_ids"]] != remaining:
        raise ValueError("corpus_partition_coverage_mismatch")
    result = {
        "expected_issues": len(ids),
        "retained_tasks": retained,
        "retained_task_ids_sha256": digest(retained),
        "remaining_issues": len(remaining),
        "task_order_sha256": digest(ids),
        "groups": groups,
    }
    if reserved_ids is not None:
        result.update(
            reserved_tasks=reserved,
            reserved_task_ids_sha256=digest(reserved),
            reserved_issues=len(reserved),
        )
    return result


def locate_corpus_manifest(input_root, expected_sha256):
    paths = [
        path
        for path in Path(input_root).rglob("input_manifest.json")
        if file_sha(path) == expected_sha256
    ]
    if len(paths) != 1:
        raise ValueError("corpus_pinned_manifest_missing_or_ambiguous")
    return paths[0].parent


def verified_corpus_partition_config(config):
    """Keep declared conditions separate from paths resolved during setup."""
    snapshot = copy.deepcopy(config)
    entry = snapshot["external_data"]["corpus_parallel"]
    if (
        digest(entry["plan"]) != entry["plan_sha256"]
        or parallel_config_digest(snapshot) != entry["consumer_config_sha256"]
    ):
        raise ValueError("corpus_partition_config_mismatch")
    return snapshot


def select_corpus_partition(config, split, worker_index):
    config = verified_corpus_partition_config(config)
    entry = config["external_data"]["corpus_parallel"]
    plan = entry["plan"]
    owner, slug = plan["verification_kernel"].split("/")
    root = Path(entry["input_root"])
    paths = [
        root / slug / "artifacts/output_verification/verification.json",
        root / "notebooks" / owner / slug / "artifacts/output_verification/verification.json",
    ]
    matching = [p for p in paths if p.is_file() and file_sha(p) == entry["verification_sha256"]]
    if len(matching) != 1:
        raise ValueError("verified_partition_receipt_missing_or_ambiguous")
    proof = json.loads(matching[0].read_text())
    base = plan["base_retained_tasks"]
    receipts = proof["source_receipts"]
    retained = base + [issue for receipt in receipts for issue in receipt["task_ids"]]
    expected = partition_corpus_tasks(
        split["tasks"], retained, plan["worker_count"], plan["reserved_tasks"]
    )
    identities = [
        {
            k: r[k]
            for k in (
                "kernel",
                "version",
                "manifest_sha256",
                "processed_issues",
                "teacher_examples",
            )
        }
        for r in receipts
    ]
    if (
        not proof["all_files_verified"]
        or not all(r["all_files_verified"] and r["manifest_itself_verified"] for r in receipts)
        or any(len(r["task_ids"]) != r["processed_issues"] for r in receipts)
        or proof["plan_sha256"] != plan["verification_plan_sha256"]
        or identities != plan["verified_sources"]
        or digest(base) != plan["base_retained_task_ids_sha256"]
        or len(base) != proof["retained_processed_issues"]
        or len(retained) != proof["published_processed_issues"]
        or len(retained) != plan["processed_issues"]
        or proof["published_teacher_examples"] != plan["teacher_examples"]
        or expected["expected_issues"] != plan["expected_issues"]
        or expected["task_order_sha256"] != plan["task_order_sha256"]
        or digest(expected) != entry["partitions_sha256"]
        or not 0 <= worker_index < plan["worker_count"]
    ):
        raise ValueError("verified_partition_provenance_mismatch")
    group = expected["groups"][worker_index]
    tasks = {task["instance_id"]: task for task in split["tasks"]}
    selected = [tasks[issue] for issue in group["task_ids"]]
    provenance = {
        **group,
        "plan_sha256": entry["plan_sha256"],
        "verification_sha256": entry["verification_sha256"],
        "verified_sources": identities,
        "base_preservation": plan["base_preservation"],
        "global_expected_issues": plan["expected_issues"],
        "base_processed_issues": plan["processed_issues"],
        "reserved_issues": len(plan["reserved_tasks"]),
    }
    print(
        json.dumps(
            {
                "stage": "corpus_partition_verified",
                "worker_index": worker_index,
                "assigned_issues": len(selected),
                "task_ids_sha256": group["task_ids_sha256"],
                "base_processed_issues": plan["processed_issues"],
                "reserved_issues": len(plan["reserved_tasks"]),
                "verification_sha256": entry["verification_sha256"],
            }
        ),
        flush=True,
    )
    return selected, provenance


# %%


def tokenizer_file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def verified_teacher_tokenizer_input(config, kind, destination):
    """Resolve transport paths without changing the scientific config or tokenizer bytes."""
    policy = config["runtime"]["kaggle"][kind]["tokenizer_input"]
    expected_models = {
        "training": config["training"]["kaggle_model"],
        "serving": policy["serving_model"],
    }
    serving_path = "/kaggle/input/models/" + expected_models["serving"].lower()
    if config["runtime"]["model_dir"].lower() != serving_path:
        raise ValueError("tokenizer_input_serving_model_mismatch")
    candidates = [Path(value) / "tokenizer_manifest.json" for value in policy["input_dirs"]]
    manifests = {path.resolve() for path in candidates if path.is_file()}
    if len(manifests) != 1:
        raise ValueError("tokenizer_input_missing_or_ambiguous")
    manifest_path = manifests.pop()
    if tokenizer_file_sha(manifest_path) != policy["manifest_sha256"]:
        raise ValueError("tokenizer_input_manifest_sha_mismatch")
    manifest = json.loads(manifest_path.read_text())
    if manifest["schema_version"] != 1 or manifest["models"] != expected_models:
        raise ValueError("tokenizer_input_model_version_mismatch")
    names = {"config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja"}
    expected = {f"{role}/{name}" for role in expected_models for name in names}
    if set(manifest["files"]) != expected:
        raise ValueError("tokenizer_input_file_set_mismatch")
    root = manifest_path.parent
    verified = {}
    # Check every source before creating tokenizer directories or invoking Transformers.
    for relative, entry in manifest["files"].items():
        source = root / relative.replace("/", "__")
        if source.is_symlink() or not source.is_file() or source.resolve().parent != root:
            raise ValueError("tokenizer_input_unsafe_or_missing_file")
        if source.stat().st_size != entry["bytes"] or tokenizer_file_sha(source) != entry["sha256"]:
            raise ValueError("tokenizer_input_file_mismatch:" + relative)
        verified[relative] = source
    destination = Path(destination)
    for relative, source in verified.items():
        target = destination / relative
        if target.is_symlink() or any(p.is_symlink() for p in target.parents):
            raise ValueError("tokenizer_input_unsafe_destination")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if (
                not target.is_file()
                or tokenizer_file_sha(target) != manifest["files"][relative]["sha256"]
            ):
                raise ValueError("tokenizer_input_destination_conflict")
        else:
            shutil.copyfile(source, target)
        if tokenizer_file_sha(target) != manifest["files"][relative]["sha256"]:
            raise ValueError("tokenizer_input_copy_mismatch")
    proof = {
        "stage": "teacher_tokenizer_input_verified",
        "models": expected_models,
        "manifest_sha256": policy["manifest_sha256"],
        "files": manifest["files"],
        "verified_file_count": len(verified),
        "model_weights_loaded": False,
    }
    print(json.dumps({key: value for key, value in proof.items() if key != "files"}), flush=True)
    return destination / "training", destination / "serving", proof


# %%


def place_dependency_input(original, destination, name):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if name.startswith("interpreters/"):
        if destination.is_symlink():
            destination.unlink()
        if not destination.exists():
            shutil.copy2(original, destination)
        if "/bin/" in name:
            destination.chmod(destination.stat().st_mode | 0o111)
    elif not destination.exists():
        destination.symlink_to(original.resolve())


def rebuild_external_metadata(config):
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    settings = config["external_data"]
    bootstrap = Path(settings["dependency_bootstrap_dir"])
    if not (bootstrap / "source_specification.json").is_file():
        assemble_dependency_metadata(config)
    specification = json.loads((bootstrap / "source_specification.json").read_text())
    if specification["revision"] != settings["revision"]:
        raise ValueError("Bootstrap source revision mismatch")
    output = Path(settings["dependency_source_cache_dir"])
    output.mkdir(parents=True, exist_ok=True)
    additions_path = bootstrap / specification.get("additions_file", "task_additions.json.gz")
    compressed_open = lzma.open if additions_path.suffix == ".xz" else gzip.open
    with compressed_open(additions_path, "rt", encoding="utf-8") as stream:
        additions = json.load(stream)
    with (output / "tasks.jsonl").open("w") as tasks:
        for name, expected in specification["parquet_files"].items():
            raw = output / "raw" / name
            raw.parent.mkdir(parents=True, exist_ok=True)
            if not raw.is_file():
                url = (
                    "https://huggingface.co/datasets/"
                    + settings["dataset"]
                    + "/resolve/"
                    + settings["revision"]
                    + "/"
                    + name
                )
                urllib.request.urlretrieve(url, raw)
            if file_sha(raw) != expected:
                raise ValueError("Pinned parquet content mismatch")
            for batch in pq.ParquetFile(raw).iter_batches(
                batch_size=settings["parquet_batch_size"],
                columns=specification["columns"],
                use_threads=False,
            ):
                for row in batch.filter(pc.equal(batch.column("language"), "python")).to_pylist():
                    row.update(additions[row["instance_id"]])
                    tasks.write(json.dumps(row) + "\n")
    for name in ("ancestry.json", "public_tasks.jsonl"):
        shutil.copy2(bootstrap / name, output / name)
    for name, expected in specification["expected_files"].items():
        if file_sha(output / name) != expected:
            raise ValueError(
                "Reconstructed task metadata differs from the immutable input: " + name
            )
    save_json(
        output / "input_manifest.json",
        {
            "revision": settings["revision"],
            "dataset": settings["dataset"],
            "parquet_files": specification["parquet_files"],
            "files": specification["expected_files"],
            "dependency_preparation_finished": False,
        },
    )
    print(
        json.dumps(
            {
                "dependency_source_metadata_verified": True,
                "tasks_sha256": specification["expected_files"]["tasks.jsonl"],
            }
        ),
        flush=True,
    )
    return output


def assemble_dependency_metadata(config):
    settings = config["external_data"]
    transport = settings["dependency_metadata_transport"]
    bootstrap = Path(settings["dependency_bootstrap_dir"])
    bootstrap.mkdir(parents=True, exist_ok=True)
    archive = bootstrap / "metadata.tar.xz"
    with archive.open("wb") as stream:
        for part in transport["parts"]:
            matches = [
                path
                for path in Path(transport["input_root"]).rglob(part["name"])
                if path.is_file() and file_sha(path) == part["sha256"]
            ]
            if not matches:
                raise ValueError("Verified Kaggle metadata part missing: " + part["name"])
            stream.write(matches[0].read_bytes())
    if file_sha(archive) != transport["archive_sha256"]:
        raise ValueError("Kaggle metadata archive changed")
    with tarfile.open(archive) as contents:
        for member in contents.getmembers():
            if (
                not (bootstrap / member.name).resolve().is_relative_to(bootstrap.resolve())
                or member.issym()
                or member.islnk()
            ):
                raise ValueError("Unsafe Kaggle metadata archive")
        contents.extractall(bootstrap, filter="data")


class InputVerification:
    """One setup-scoped index; cache SHA only on read-only input filesystems."""

    def __init__(self, config):
        self.config = config
        runtime = config.get("runtime", {})
        self.interval_files = runtime.get("checkpoint_progress_interval_files", 50)
        self.interval_seconds = runtime.get("kaggle_log_retry_seconds", 30)
        if self.interval_files <= 0 or self.interval_seconds <= 0:
            raise ValueError("Input verification progress intervals must be positive")
        self.started = self.last_log = time.monotonic()
        self.files = self.bytes = self.cache_hits = 0
        self.hashes = {}
        self.manifests = None
        self.input_root = Path(
            config["external_data"]
            .get("dependency_metadata_transport", {})
            .get("input_root", "/kaggle/input")
        )
        self.note("input_verification_start", force=True)

    def note(self, stage, *, force=False, **fields):
        now = time.monotonic()
        if force or now - self.last_log >= self.interval_seconds:
            print(
                json.dumps(
                    {
                        "stage": stage,
                        "hashed_files": self.files,
                        "hashed_bytes": self.bytes,
                        "cache_hits": self.cache_hits,
                        "elapsed_seconds": round(now - self.started, 3),
                        **fields,
                    }
                ),
                flush=True,
            )
            self.last_log = now

    @staticmethod
    def identity(path):
        info = path.stat()
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def immutable(self, path):
        # Timestamps alone are insufficient on filesystems with coarse time
        # resolution. Writable generated files must always be read again.
        return path.is_relative_to(self.input_root.resolve()) and bool(
            os.statvfs(path).f_flag & os.ST_RDONLY
        )

    def sha(self, path):
        path = Path(path).resolve(strict=True)
        before = self.identity(path)
        immutable = self.immutable(path)
        if immutable and before in self.hashes:
            self.cache_hits += 1
            return self.hashes[before]
        self.note("input_file_hash_start", file=str(path), file_size=before[2])
        digest = hashlib.sha256()
        read = 0
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
                read += len(chunk)
                self.bytes += len(chunk)
                self.note(
                    "input_file_hash_progress", file=str(path), file_bytes=read, file_size=before[2]
                )
        if self.identity(path) != before or read != before[2]:
            raise ValueError("Input changed during SHA verification: " + str(path))
        result = digest.hexdigest()
        if immutable:
            self.hashes[before] = result
        self.files += 1
        self.note(
            "input_files_verified", force=self.files % self.interval_files == 0, file=str(path)
        )
        return result

    def check(self, path, expected):
        if self.sha(path) != expected:
            raise ValueError("Dependency output hash mismatch: " + str(path))

    def planned_manifest(self, expected):
        # Consolidated outputs have a fixed, SHA-named layout. Try it before
        # walking any mounted repository snapshots or model directories.
        groups = self.config["external_data"].get("dependency_consolidation", {}).get("groups", [])
        settings = self.config.get("runtime", {}).get("kaggle", {})
        for group in groups:
            if not any(part["manifest_sha256"] == expected for part in group["parts"]):
                continue
            kernel = settings.get(group["kind"], {}).get("kernel_id", "")
            if not kernel or len(kernel.split("/")) != 2:
                continue
            owner, slug = kernel.split("/")
            for mount in (self.input_root / "notebooks" / owner / slug, self.input_root / slug):
                path = mount / "artifacts/checkpoint/parts" / expected / "input_manifest.json"
                if path.is_file():
                    self.check(path, expected)
                    return path
        for entry in self.config["external_data"].get("verified_environment_repairs", []):
            if entry["manifest_sha256"] != expected:
                continue
            kernel = entry.get("kernel", "")
            if len(kernel.split("/")) != 2:
                continue
            owner, slug = kernel.split("/")
            for mount in (self.input_root / "notebooks" / owner / slug, self.input_root / slug):
                path = mount / "artifacts/environment_repair/input_manifest.json"
                if path.is_file():
                    self.check(path, expected)
                    return path
        return None

    def manifest_root(self, value, expected):
        direct = Path(value) / "input_manifest.json" if value is not None else None
        if direct is not None and direct.is_file():
            self.check(direct, expected)
            return direct.parent
        planned = self.planned_manifest(expected)
        if planned is not None:
            return planned.parent
        if self.manifests is None:
            self.note("input_manifest_discovery_start", force=True, root=str(self.input_root))
            self.manifests = {}
            directories = 0
            for root, _, files in os.walk(self.input_root, followlinks=False):
                directories += 1
                self.note(
                    "input_manifest_discovery_progress", directory=root, directories=directories
                )
                if "input_manifest.json" in files:
                    path = Path(root) / "input_manifest.json"
                    self.manifests.setdefault(self.sha(path), []).append(path)
            self.note(
                "input_manifest_discovery_complete",
                force=True,
                directories=directories,
                manifests=sum(map(len, self.manifests.values())),
            )
        for path in self.manifests.get(expected, []):
            if path.is_file() and self.sha(path) == expected:
                return path.parent
        raise ValueError("Verified immutable dependency checkpoint is not attached")


def dependency_part_root(config, value, verification=None):
    root = Path(value)
    expected = config["external_data"].get("dependency_part_manifests", {}).get(str(value))
    if expected and verification is not None:
        return verification.manifest_root(value, expected)
    if expected and not (root / "input_manifest.json").is_file():
        input_root = (
            config["external_data"]
            .get("dependency_metadata_transport", {})
            .get("input_root", "/kaggle/input")
        )
        for candidate in Path(input_root).rglob("input_manifest.json"):
            if file_sha(candidate) == expected:
                return candidate.parent
        raise ValueError("Verified immutable dependency checkpoint is not attached")
    if expected and file_sha(root / "input_manifest.json") != expected:
        raise ValueError("Immutable dependency checkpoint manifest changed")
    return root


def external_input_view(config, verification=None):
    """Expose uploaded directory shards as the original immutable input layout."""
    source = Path(config["external_data"]["input_dir"])
    index_path = source / "seed_index.json"
    if not index_path.is_file():
        if not (source / "input_manifest.json").is_file():
            output = Path(config["external_data"]["dependency_source_cache_dir"])
            for value in config["external_data"].get("dependency_dirs", []):
                part = dependency_part_root(config, value, verification)
                archive = part / "source_metadata.tar.gz"
                if not archive.is_file():
                    continue
                manifest = json.loads((part / "input_manifest.json").read_text())
                if (verification.sha(archive) if verification else file_sha(archive)) != manifest[
                    "files"
                ][archive.name]:
                    raise ValueError("Source metadata archive changed")
                if verification:
                    verification.note(
                        "source_metadata_extract_start", force=True, file=str(archive)
                    )
                with tarfile.open(archive) as contents:
                    for member in contents.getmembers():
                        if (
                            not (output / member.name).resolve().is_relative_to(output.resolve())
                            or member.issym()
                            or member.islnk()
                        ):
                            raise ValueError("Unsafe source metadata archive")
                    contents.extractall(output, filter="data")
                if verification:
                    verification.note(
                        "source_metadata_extract_complete", force=True, root=str(output)
                    )
                return output
            return rebuild_external_metadata(config)
        return source
    index = json.loads(index_path.read_text())
    if index["revision"] != config["external_data"]["revision"]:
        raise ValueError("Seed revision mismatch")
    output = Path(config["external_data"]["dependency_source_cache_dir"])
    output.mkdir(parents=True, exist_ok=True)
    extracted = set()
    for name, location in index["mapping"].items():
        if any(
            Path(value).is_absolute() or ".." in Path(value).parts for value in (name, location)
        ):
            raise ValueError("Unsafe source manifest path")
        original = source / name if (source / name).is_file() else source / location
        if not original.is_file():
            group = location.split("/", 1)[0]
            archive = source / (group + ".tar")
            cache = output / "archive_cache" / group
            if group not in extracted:
                with tarfile.open(archive) as contents:
                    for member in contents.getmembers():
                        if (
                            not (cache / member.name).resolve().is_relative_to(cache.resolve())
                            or member.issym()
                            or member.islnk()
                        ):
                            raise ValueError("Unsafe seed archive member")
                    contents.extractall(cache, filter="data")
                extracted.add(group)
            original = cache / location.split("/", 1)[1]
        destination = output / name
        if (
            not destination.resolve().is_relative_to(output.resolve())
            and not destination.is_symlink()
        ):
            raise ValueError("Unsafe source manifest path")
        place_dependency_input(original, destination, name)
    save_json(output / "input_manifest.json", index["manifest"])
    return output


def verified_dependency_roots(config, verification=None):
    verification = verification or InputVerification(config)
    roots = []
    values = config["external_data"].get("dependency_dirs", [])
    for number, value in enumerate(values, 1):
        verification.note(
            "dependency_root_start",
            force=True,
            root_index=number,
            total_roots=len(values),
            configured_root=str(value),
        )
        root = dependency_part_root(config, value, verification)
        manifest = json.loads((root / "input_manifest.json").read_text())
        if (
            manifest["revision"] != config["external_data"]["revision"]
            or manifest["preparation_source_sha256"]
            != config["external_data"]["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Dependency output was produced by a different contract")
        for name, expected in manifest["files"].items():
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("Unsafe dependency manifest path")
            verification.check(root / name, expected)
        view = Path(config["external_data"]["dependency_source_cache_dir"]) / (
            "dependency_views/" + hashlib.sha256(str(root).encode()).hexdigest()
        )
        view.mkdir(parents=True, exist_ok=True)
        verification.note("dependency_view_start", force=True, root_index=number, root=str(root))
        for placed, name in enumerate(manifest["files"], 1):
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("Unsafe dependency manifest path")
            place_dependency_input(root / name, view / name, name)
            verification.note(
                "dependency_view_progress",
                root_index=number,
                placed_files=placed,
                total_files=len(manifest["files"]),
                file=name,
            )
        save_json(view / "input_manifest.json", manifest)
        roots.append(view)
        verification.note(
            "dependency_root_verified",
            force=True,
            root_index=number,
            total_roots=len(values),
            root=str(root),
            manifest_files=len(manifest["files"]),
        )
    config["external_data"]["dependency_dirs"] = [str(root) for root in roots]
    return roots


def verify_input_manifest(root, expected_revision=None, verification=None):
    root = Path(root)
    manifest = json.loads((root / "input_manifest.json").read_text())
    if expected_revision and manifest["revision"] != expected_revision:
        raise ValueError("input_revision_mismatch")
    for name, expected in manifest["files"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("manifest_path_traversal")
        if verification is not None:
            actual = verification.sha(path)
        else:
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"input_content_mismatch: {name}")
    return manifest


def repair_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def find_repair_manifest(input_root, expected_sha):
    matches = [
        p
        for p in Path(input_root).rglob("input_manifest.json")
        if p.is_file() and file_sha(p) == expected_sha
    ]
    if not matches:
        raise ValueError("Pinned repair input manifest is not attached")
    return matches[0]


def checked_repair_file(root, name, expected, verification=None):
    path = (Path(root) / name).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError("Repair input file SHA/path mismatch: " + name)
    actual = verification.sha(path) if verification else file_sha(path)
    if actual != expected:
        raise ValueError("Repair input file SHA/path mismatch: " + name)
    return path


def verify_repair_input(input_root, expected_sha, plan, verification=None):
    path = (
        verification.manifest_root(None, expected_sha) / "input_manifest.json"
        if verification
        else find_repair_manifest(input_root, expected_sha)
    )
    manifest = json.loads(path.read_text())
    if (
        manifest["plan_sha256"] != plan["plan_sha256"]
        or manifest["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
    ):
        raise ValueError("Repair input implementation changed")
    proof = json.loads((path.parent / "verification.json").read_text())
    if (
        proof["manifest_sha256"] != expected_sha
        or not proof["all_files_verified"]
        or proof["verified_files"] != len(manifest["files"])
    ):
        raise ValueError("Repair preservation verification mismatch")
    for name, expected in manifest["files"].items():
        checked_repair_file(path.parent, name, expected, verification)
    return path.parent, manifest


def attach_verified_repair_inputs(config, verification=None):
    """Append verified repairs after old receipts without replacing immutable inputs."""
    settings = config["external_data"]
    roots, selected = [], set()
    for entry in settings.get("verified_environment_repairs", []):
        if verification:
            verification.note(
                "repair_input_start", force=True, manifest_sha256=entry["manifest_sha256"]
            )
        plan = settings[entry["plan_key"]]
        if (
            repair_digest({k: v for k, v in plan.items() if k != "plan_sha256"})
            != plan["plan_sha256"]
        ):
            raise ValueError("Repair plan changed before teacher generation")
        tasks = entry["task_ids"]
        if not tasks or len(set(tasks)) != len(tasks) or selected.intersection(tasks):
            raise ValueError("Duplicate or empty repair task selection")
        root, manifest = verify_repair_input(
            settings["dependency_metadata_transport"]["input_root"],
            entry["manifest_sha256"],
            plan,
            verification,
        )
        if (
            manifest["source_manifest_sha256"] != plan["source_manifest_sha256"]
            or manifest["tasks"] != plan["task_ids"]
            or not set(tasks) <= set(manifest["ready_tasks"])
        ):
            raise ValueError("Repair source or ready tasks mismatch")
        receipt_names = {"dependency_receipts/" + issue + ".json" for issue in tasks}
        if not receipt_names <= manifest["files"].keys():
            raise ValueError("Repair task receipt missing from manifest")
        inventory_files = set()
        for issue in tasks:
            receipt = json.loads((root / "dependency_receipts" / (issue + ".json")).read_text())
            if (
                receipt["instance_id"] != issue
                or not receipt["ready"]
                or not receipt.get("offline_install_verified")
                or receipt["repair_plan_sha256"] != plan["plan_sha256"]
                or receipt["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
                or any(manifest["files"].get(name) != sha for name, sha in receipt["files"].items())
            ):
                raise ValueError("Repair receipt identity or file contract mismatch")
            inventory = receipt.get("test_runtime", {}).get("inventory", {})
            for key in ("raw_file", "json_file"):
                if key in inventory:
                    name = inventory[key]
                    if name not in receipt["files"]:
                        raise ValueError("Repair inventory missing from receipt")
                    checked_repair_file(root, name, receipt["files"][name], verification)
                    inventory_files.add(name)
        view = Path(settings["dependency_source_cache_dir"]) / (
            "verified_repairs/" + entry["manifest_sha256"]
        )
        if view.exists():
            raise ValueError("Repair input view must be fresh")
        view.mkdir(parents=True)
        for placed, name in enumerate(manifest["files"], 1):
            # Expose receipts only for tasks explicitly selected from this version.
            if name.startswith("dependency_receipts/") and name not in receipt_names:
                continue
            if name in inventory_files:
                # Runtime checks deliberately require real files inside this view.
                target = (view / name).resolve()
                if not target.is_relative_to(view.resolve()):
                    raise ValueError("Repair inventory destination escapes")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / name, target)
                checked_repair_file(view, name, manifest["files"][name], verification)
            else:
                place_dependency_input(root / name, view / name, name)
            if verification:
                verification.note(
                    "repair_view_progress",
                    placed_files=placed,
                    total_files=len(manifest["files"]),
                    file=name,
                )
        save_json(
            view / "repair_input_reference.json",
            {"manifest_sha256": entry["manifest_sha256"], "selected_tasks": tasks},
        )
        roots.append(str(view))
        selected.update(tasks)
        print(
            json.dumps(
                {
                    "stage": "teacher_repair_input_verified",
                    "manifest_sha256": entry["manifest_sha256"],
                    "verified_files": len(manifest["files"]),
                    "selected_tasks": tasks,
                }
            ),
            flush=True,
        )
    settings["dependency_dirs"] = [*settings.get("dependency_dirs", []), *roots]
    return roots


# %%


def task_input_name(name):
    path = Path(name)
    if not name or path.is_absolute() or ".." in path.parts or str(path) != name:
        raise ValueError("Unsafe task dependency manifest path: " + str(name))
    return name


class TaskDependencyInputs:
    """Index pinned manifests, preserving existing receipt and file precedence."""

    def __init__(self, config, inputs, manifest, verification):
        self.config, self.verification = config, verification
        self.settings = config["external_data"]
        self.entries, self.receipts, self.first_files = [], {}, {}
        self.interpreters = {}
        self.output = Path(self.settings["dependency_source_cache_dir"]) / "task_input_views"
        self.add(Path(inputs), manifest, verification.sha(Path(inputs) / "input_manifest.json"))
        for value in self.settings.get("dependency_dirs", []):
            expected = self.settings["dependency_part_manifests"][str(value)]
            root = dependency_part_root(config, value, verification)
            document = json.loads((root / "input_manifest.json").read_text())
            if (
                document["revision"] != self.settings["revision"]
                or document["preparation_source_sha256"]
                != self.settings["dependency_preparation_source_sha256"]
            ):
                raise ValueError("Dependency output was produced by a different contract")
            self.add(root, document, expected)
        repaired = set()
        for selected in self.settings.get("verified_environment_repairs", []):
            plan = self.settings[selected["plan_key"]]
            if (
                repair_digest({k: v for k, v in plan.items() if k != "plan_sha256"})
                != plan["plan_sha256"]
            ):
                raise ValueError("Repair plan changed before teacher generation")
            tasks = selected["task_ids"]
            if not tasks or len(set(tasks)) != len(tasks) or repaired.intersection(tasks):
                raise ValueError("Duplicate or empty repair task selection")
            expected = selected["manifest_sha256"]
            root = verification.manifest_root(None, expected)
            document = json.loads((root / "input_manifest.json").read_text())
            proof = json.loads((root / "verification.json").read_text())
            if (
                document["plan_sha256"] != plan["plan_sha256"]
                or document["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
                or document["source_manifest_sha256"] != plan["source_manifest_sha256"]
                or document["tasks"] != plan["task_ids"]
                or not set(tasks) <= set(document["ready_tasks"])
                or proof["manifest_sha256"] != expected
                or not proof["all_files_verified"]
                or proof["verified_files"] != len(document["files"])
            ):
                raise ValueError("Repair preservation verification mismatch")
            names = {f"dependency_receipts/{issue}.json" for issue in tasks}
            if not names <= document["files"].keys():
                raise ValueError("Repair task receipt missing from manifest")
            self.add(root, document, expected, names, plan)
            repaired.update(tasks)
        verification.note(
            "task_dependency_index_ready",
            force=True,
            roots=len(self.entries),
            receipts=len(self.receipts),
            payload_files_verified=0,
        )

    def add(self, root, manifest, expected, receipt_names=None, repair_plan=None):
        self.verification.check(root / "input_manifest.json", expected)
        entry = {
            "root": root,
            "manifest": manifest,
            "sha256": expected,
            "repair_plan": repair_plan,
        }
        self.entries.append(entry)
        files = manifest["files"]
        for name in files:
            task_input_name(name)
            if name.startswith("dependency_receipts/"):
                if receipt_names is None or name in receipt_names:
                    self.receipts[name] = entry
            else:
                self.first_files.setdefault(name, entry)
        for name in files:
            match = re.fullmatch(r"interpreters/([^/]+)/bin/python3", name)
            if match:
                prefix = f"interpreters/{match[1]}/"
                self.interpreters.setdefault(
                    match[1], (entry, [key for key in files if key.startswith(prefix)])
                )

    def checked(self, entry, name):
        task_input_name(name)
        root = entry["root"].resolve()
        original = (root / name).resolve(strict=True)
        if not original.is_relative_to(root):
            raise ValueError("Task dependency input escapes its verified root")
        self.verification.check(original, entry["manifest"]["files"][name])
        return original

    def stage(self, task):
        """Materialize the exact receipt/wheels and first matching Python/snapshot."""
        issue = task["instance_id"]
        if Path(issue).name != issue or issue in {".", ".."}:
            raise ValueError("Unsafe task identity")
        receipt_name = f"dependency_receipts/{issue}.json"
        if receipt_name not in self.receipts:
            raise ValueError("Task dependency receipt missing from pinned manifests")
        entry = self.receipts[receipt_name]
        verification = self.verification
        verification.note("task_input_verification_start", force=True, instance_id=issue)
        verification.check(entry["root"] / "input_manifest.json", entry["sha256"])
        receipt = json.loads(self.checked(entry, receipt_name).read_text())
        if receipt["instance_id"] != issue:
            raise ValueError("Task dependency receipt identity mismatch")
        if any(entry["manifest"]["files"].get(k) != v for k, v in receipt.get("files", {}).items()):
            raise ValueError("Task receipt file contract mismatch")
        plan = entry["repair_plan"]
        if plan and (
            not receipt["ready"]
            or not receipt.get("offline_install_verified")
            or receipt["repair_plan_sha256"] != plan["plan_sha256"]
            or receipt["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
        ):
            raise ValueError("Repair receipt identity or file contract mismatch")
        selected = {receipt_name: entry}
        inventory_names = set()
        interpreter_prefix = None
        if receipt["ready"]:
            selected.update({name: entry for name in receipt.get("files", {})})
            selected.update(
                {
                    name: entry
                    for name in entry["manifest"]["files"]
                    if name.startswith(f"wheels/{issue}/")
                }
            )
            inventory = receipt.get("test_runtime", {}).get("inventory", {})
            for key in ("raw_file", "json_file"):
                if key in inventory:
                    name = inventory[key]
                    if name not in receipt.get("files", {}):
                        raise ValueError("Repair inventory missing from receipt")
                    inventory_names.add(name)
            snapshot = task.get("snapshot_file", f"snapshots/{issue}.tar")
            if snapshot not in self.first_files:
                raise ValueError("Task snapshot missing from pinned manifests")
            selected[snapshot] = self.first_files[snapshot]
            if selected[snapshot]["manifest"]["files"][snapshot] != task["snapshot_sha256"]:
                raise ValueError("Task snapshot contract mismatch")
            match = re.search(
                r"python_base_(\d)(\d+)", task["install_config"].get("base_image_name", "")
            )
            if match:
                version = match[1] + "." + match[2]
                if version in self.interpreters:
                    origin, names = self.interpreters[version]
                    selected.update({name: origin for name in names})
                    interpreter_prefix = f"interpreters/{version}"
        view = self.output / issue
        if view.exists():
            raise ValueError("Task dependency input view must be fresh")
        view.mkdir(parents=True)
        checked_roots = set()
        for number, (name, origin) in enumerate(selected.items(), 1):
            identity = str(origin["root"])
            if identity not in checked_roots:
                verification.check(origin["root"] / "input_manifest.json", origin["sha256"])
                checked_roots.add(identity)
            original = self.checked(origin, name)
            destination = view / name
            shared_python = (
                interpreter_prefix is not None
                and name.startswith(interpreter_prefix + "/")
                and verification.immutable(original)
            )
            if shared_python:
                # Reuse the verified file view as well as its read-only SHA cache.
                # Only manifest-listed files are exposed; never link the entire
                # original tree, which could include unverified extra files.
                destination = self.output.parent / "verified_task_python" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            # The runtime requires the offline Sphinx inventory to be a real file.
            if name in inventory_names or not verification.immutable(original):
                shutil.copy2(original, destination)
                verification.check(destination, origin["manifest"]["files"][name])
            else:
                if shared_python and destination.is_symlink():
                    if destination.resolve(strict=True) != original:
                        raise ValueError("Verified Python view changed")
                else:
                    destination.symlink_to(original)
            verification.note(
                "task_input_verification_progress",
                instance_id=issue,
                verified_files=number,
                total_files=len(selected),
            )
        if interpreter_prefix:
            shared = self.output.parent / "verified_task_python" / interpreter_prefix
            if shared.exists():
                destination = view / interpreter_prefix
                # A tree mixing writable and immutable inputs is not shareable.
                if destination.exists():
                    raise ValueError("Python input tree has mixed mutability")
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.symlink_to(shared, target_is_directory=True)
        settings = copy.deepcopy(self.settings)
        settings["dependency_dirs"] = []
        verification.note(
            "task_input_verification_complete",
            force=True,
            instance_id=issue,
            verified_files=len(selected),
            receipt_ready=receipt["ready"],
            receipt_manifest_sha256=entry["sha256"],
        )
        return view, settings


# %% [markdown]
# ## 5. Setup and input checks


# %%
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("First full preparation must run on Kaggle")
    CONSUMER_CONFIG_DIGEST = corpus_config_digest(CONFIG)
    PARTITION_CONFIG = verified_corpus_partition_config(CONFIG)
    DATA_DEADLINE = (
        DATA_STARTED
        + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600
        - CONFIG["training"]["deadline_margin_minutes"] * 60
    )
    TEACHER_TRAIN_TOKENIZER, TEACHER_SERVE_TOKENIZER, TOKENIZER_INPUT_PROOF = (
        verified_teacher_tokenizer_input(
            CONFIG, "data_worker_005", PACKAGE_DIR / "teacher_tokenizers"
        )
    )
    prepare_official_wheel_input(CONFIG)
    install_offline_wheels(CONFIG)
    INPUT_VERIFICATION = InputVerification(CONFIG)
    INPUT = external_input_view(CONFIG, INPUT_VERIFICATION)
    INPUT_MANIFEST = verify_input_manifest(
        INPUT, CONFIG["external_data"]["revision"], INPUT_VERIFICATION
    )
    TOKENIZER = verify_tokenizers(TEACHER_TRAIN_TOKENIZER, TEACHER_SERVE_TOKENIZER)
    OUTPUT = PACKAGE_DIR / "artifacts" / "corpus"
    RESUME = CONFIG["external_data"].get("resume_dir")
    if RESUME:
        verify_input_manifest(RESUME, CONFIG["external_data"]["revision"], INPUT_VERIFICATION)
        if OUTPUT.exists() and any(OUTPUT.iterdir()):
            raise ValueError("corpus_resume_destination_not_empty")
        shutil.copytree(RESUME, OUTPUT, dirs_exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    save_json(OUTPUT / "tokenizer_input_verification.json", TOKENIZER_INPUT_PROOF)
    DATA_SESSION_SECONDS = CONFIG["runtime"]["notebook_time_limit_hours"] * 3600
    DATA_ISSUE_LIMIT = (
        4 * CONFIG["external_data"]["install_timeout_seconds"]
        + 3 * CONFIG["external_data"]["test_timeout_seconds"]
        + CONFIG["training"]["deadline_margin_minutes"] * 60
    )
    DATA_CONFIG_CONTRACT = copy.deepcopy(CONFIG)
    DATA_CONFIG_CONTRACT["runtime"].pop("kaggle", None)
    DATA_CONFIG_CONTRACT["external_data"].pop("resume_dir", None)
    INPUT_VERIFICATION.note("input_setup_verified", force=True)
    ROWS = [json.loads(line) for line in (INPUT / "tasks.jsonl").read_text().splitlines()]
    PUBLIC = [json.loads(line) for line in (INPUT / "public_tasks.jsonl").read_text().splitlines()]
    SPLIT = split_tasks(
        ROWS, PUBLIC, json.loads((INPUT / "ancestry.json").read_text()), CONFIG["external_data"]
    )
    PARTITION_TASKS, PARTITION = select_corpus_partition(PARTITION_CONFIG, SPLIT, 0)
    TASK_INPUTS = TaskDependencyInputs(CONFIG, INPUT, INPUT_MANIFEST, INPUT_VERIFICATION)
    INHERITED_CONTRACTS = {}
    save_json(OUTPUT / "partition_manifest.json", PARTITION)
    save_json(OUTPUT / "split_manifest.json", SPLIT)
    print(
        json.dumps({"split_counts": SPLIT["counts"], "excluded": len(SPLIT["excluded"])}),
        flush=True,
    )


# %% [markdown]
# ## 6. Replay tasks
# Test patches stay in independent grading workspaces.


# %%
if __name__ == "__main__":
    ELIGIBLE, EXAMPLES, AUDITS = [], [], []
    RECORDED = set()
    for TASK in PARTITION_TASKS:
        DIRECTORY = OUTPUT / "task_audits" / TASK["instance_id"]
        ISSUE_CONTRACT = {
            "task": digest(TASK),
            "input": digest(INPUT_MANIFEST),
            "config": digest(DATA_CONFIG_CONTRACT),
            "source": file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_data_hydrus.py"),
        }
        CACHED = resume_issue(
            DIRECTORY, ISSUE_CONTRACT, INHERITED_CONTRACTS.get(TASK["instance_id"])
        )
        if CACHED is not None:
            AUDITS.append(CACHED[0])
            EXAMPLES.extend(CACHED[1])
            if CACHED[0].get("environment_verified"):
                ELIGIBLE.append(TASK)
            RECORDED.add(TASK["instance_id"])
    print(
        json.dumps(
            {
                "stage": "corpus_resume_verified",
                "retained_issues": len(RECORDED),
                "teacher_examples": len(EXAMPLES),
            }
        ),
        flush=True,
    )
    for INDEX, TASK in enumerate(PARTITION_TASKS):
        if TASK["instance_id"] in RECORDED:
            continue
        if time.monotonic() - DATA_STARTED >= DATA_SESSION_SECONDS - DATA_ISSUE_LIMIT:
            print("Save partial corpus and resume in the next CPU session", flush=True)
            break
        DIRECTORY = OUTPUT / "task_audits" / TASK["instance_id"]
        DIRECTORY.mkdir(parents=True, exist_ok=True)
        ISSUE_CONTRACT = {
            "task": digest(TASK),
            "input": digest(INPUT_MANIFEST),
            "config": digest(DATA_CONFIG_CONTRACT),
            "source": file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_data_hydrus.py"),
        }
        try:
            with CorpusTimeBudget(DATA_DEADLINE):
                TASK_INPUT, TASK_SETTINGS = TASK_INPUTS.stage(TASK)
                ENVIRONMENT = None
                ACCEPTED_EXAMPLES = []
                AUDIT = {
                    "instance_id": TASK["instance_id"],
                    "split": TASK["split"],
                    "environment_verified": False,
                }
                try:
                    if TASK.get("preparation_error"):
                        raise RuntimeError(TASK["preparation_error"])
                    ENVIRONMENT = ExternalEnvironment(TASK, TASK_INPUT, DIRECTORY, TASK_SETTINGS)
                    ENVIRONMENT.install()
                    EMPTY = ENVIRONMENT.verify("", "empty")
                    GOLD = ENVIRONMENT.verify(TASK["patch"], "gold")
                    AUDIT.update(empty=EMPTY, gold=GOLD)
                    if not EMPTY["fail_to_pass_all_failed"] or not GOLD["resolved"]:
                        raise RuntimeError("empty_or_gold_environment_check_failed")
                    AUDIT["environment_verified"] = True
                    if TASK["split"] in {"train", "dev"}:
                        try:
                            TOOLS = ENVIRONMENT.tools(CONFIG)
                            SCHEMAS = official_schemas(TOOLS, CONFIG["agent"]["tools"])
                            ISSUE_EXAMPLES, REPLAY = replay_teacher(
                                TASK, ENVIRONMENT.workspace, TOOLS, SCHEMAS, TOKENIZER, CONFIG
                            )
                            AUDIT["teacher"] = REPLAY
                            if ISSUE_EXAMPLES:
                                PATCH = subprocess.run(
                                    ["git", "diff", "HEAD"],
                                    cwd=ENVIRONMENT.workspace,
                                    capture_output=True,
                                    text=True,
                                    check=True,
                                ).stdout
                                VERIFIED = ENVIRONMENT.verify(PATCH, "teacher")
                                AUDIT["teacher_tests"] = VERIFIED
                                if not VERIFIED["resolved"]:
                                    raise RuntimeError("teacher_tests_failed")
                                ACCEPTED_EXAMPLES = ISSUE_EXAMPLES
                        except Exception as error:
                            AUDIT["teacher_error"] = str(error)
                except Exception as error:
                    AUDIT.update(reason=str(error), traceback=traceback.format_exc())
                finally:
                    if ENVIRONMENT is not None:
                        ENVIRONMENT.close()
        except CorpusDeadline:
            print(
                json.dumps(
                    {
                        "stage": "corpus_deadline",
                        "instance_id": TASK["instance_id"],
                        "sealed": False,
                    }
                ),
                flush=True,
            )
            break
        seal_issue(DIRECTORY, ISSUE_CONTRACT, AUDIT, ACCEPTED_EXAMPLES)
        AUDITS.append(AUDIT)
        EXAMPLES.extend(ACCEPTED_EXAMPLES)
        if AUDIT["environment_verified"]:
            ELIGIBLE.append(TASK)
        print(
            json.dumps(
                {
                    "stage": "task_result",
                    "completed": len(AUDITS),
                    "task_index": INDEX + 1,
                    "total": len(PARTITION_TASKS),
                    "instance_id": TASK["instance_id"],
                    "environment_verified": AUDIT["environment_verified"],
                    "reason": AUDIT.get("reason"),
                    "teacher_error": AUDIT.get("teacher_error"),
                    "teacher_rejection": AUDIT.get("teacher", {}).get("reason"),
                    "teacher_examples": len(ACCEPTED_EXAMPLES),
                }
            ),
            flush=True,
        )


# %% [markdown]
# ## 7. Save corpus and diagnostics


# %%
if __name__ == "__main__":
    for NAME in ("train", "dev"):
        ROWS = [row for row in EXAMPLES if row["split"] == NAME]
        (OUTPUT / f"{NAME}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in ROWS))
    save_json(OUTPUT / "eligible_tasks.json", ELIGIBLE)
    save_json(OUTPUT / "environment_audits.json", AUDITS)
    save_json(
        OUTPUT / "diagnostics.json",
        {
            "raw_counts": SPLIT["counts"],
            "eligible_counts": dict(Counter(row["split"] for row in ELIGIBLE)),
            "example_counts": dict(Counter(row["split"] for row in EXAMPLES)),
            "repositories": len({row["repo"] for row in ELIGIBLE}),
            "teacher_rejections": [
                row
                for row in AUDITS
                if row.get("teacher_error") or row.get("teacher", {}).get("reason")
            ],
        },
    )
    save_json(
        OUTPUT / "input_manifest.json",
        {
            "revision": CONFIG["external_data"]["revision"],
            "execution_finished": len(AUDITS) == len(PARTITION_TASKS),
            "processed_issues": len(AUDITS),
            "expected_issues": len(PARTITION_TASKS),
            "source_manifest": INPUT_MANIFEST,
            "global_expected_issues": len(SPLIT["tasks"]),
            "partition": PARTITION,
            "config_sha256": file_sha(PACKAGE_DIR / "config.yaml"),
            "files": {
                str(path.relative_to(OUTPUT)): file_sha(path)
                for path in OUTPUT.rglob("*")
                if path.is_file() and path.name != "input_manifest.json"
            },
        },
    )
    print((OUTPUT / "diagnostics.json").read_text(), flush=True)
