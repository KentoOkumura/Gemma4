# %% [markdown]
# # Hydrus cancellation diagnosis
# Reproduce only tasks 590 and 591; no teacher generation.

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
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
import traceback
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml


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


def run_checked(argv, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, text=True, **kwargs).stdout


def original_task_command(argv, *, timeout, **kwargs):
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
# ## Passive resource and command observations

# %%


def resource_observation():
    result = {"stage": "diagnostic_resources", "monotonic": time.monotonic()}
    for name in ("memory.current", "memory.peak", "memory.max", "memory.events", "pids.current"):
        path = Path("/sys/fs/cgroup") / name
        if path.is_file():
            result[name] = path.read_text().strip()
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in {"MemTotal", "MemAvailable", "SwapFree"}:
            memory[key] = value.strip()
    result["host_memory"] = memory
    rss, count, largest = 0, 0, []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            status = dict(
                line.split(":", 1) for line in (entry / "status").read_text().splitlines()
            )
            size = int(status.get("VmRSS", "0 kB").split()[0])
            count += 1
            rss += size
            largest.append((size, int(entry.name), status.get("Name", "").strip()))
        except (OSError, ValueError):
            continue
    result.update(
        process_count=count,
        process_rss_sum_kib=rss,
        largest_processes=sorted(largest, reverse=True)[:5],
        disk_free_bytes=shutil.disk_usage("/tmp").free,
        parent_pid=os.getpid(),
    )
    return result


class DiagnosticTelemetry:
    def __init__(self, output, interval):
        self.output, self.interval = Path(output), interval
        self.output.mkdir(parents=True, exist_ok=True)
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def loop(self):
        while not self.stop_event.is_set():
            try:
                row = resource_observation()
                with (self.output / "resources.jsonl").open("a") as stream:
                    stream.write(json.dumps(row) + "\n")
                print(json.dumps(row), flush=True)
            except Exception as error:
                print(
                    json.dumps({"stage": "diagnostic_telemetry_error", "error": str(error)}),
                    flush=True,
                )
            self.stop_event.wait(self.interval)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop_event.set()
        self.thread.join(timeout=self.interval + 1)


def diagnostic_command(original, output, argv, *, timeout, **kwargs):
    start = time.monotonic()
    row = {"stage": "diagnostic_command_start", "argv": argv, "timeout": timeout}
    print(json.dumps(row), flush=True)
    try:
        result = original(argv, timeout=timeout, **kwargs)
        row.update(
            returncode=result.returncode,
            stdout_bytes=len(result.stdout or ""),
            stderr_bytes=len(result.stderr or ""),
        )
        row["stdout_tail"] = (result.stdout or "")[-2000:]
        row["stderr_tail"] = (result.stderr or "")[-2000:]
        return result
    except subprocess.TimeoutExpired as error:
        row.update(timeout_expired=True, error_type=type(error).__name__)
        raise
    except BaseException as error:
        row.update(error_type=type(error).__name__, error=str(error))
        raise
    finally:
        row.update(stage="diagnostic_command_end", elapsed_seconds=time.monotonic() - start)
        with (Path(output) / "commands.jsonl").open("a") as stream:
            stream.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)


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
# ## Verify fixed inputs and reproduce the original environment checks

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Hydrus replay must run on Kaggle")
    DATA_STARTED = time.monotonic()
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    PLAN = CONFIG["hydrus_diagnostic"]
    OUTPUT = Path("artifacts/hydrus_diagnostic")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ORIGINAL_COMMAND = original_task_command

    def run_task_command(argv, *, timeout, **kwargs):
        if argv[:2] == ["bash", "-c"] and argv[2].startswith("pytest "):
            kwargs["env"] = hydrus_test_environment(
                TASK, CONFIG["external_data"], kwargs["env"], OUTPUT / TASK["instance_id"]
            )
        return diagnostic_command(ORIGINAL_COMMAND, OUTPUT, argv, timeout=timeout, **kwargs)

    PROOF = {"plan": PLAN, "tasks": {}, "teacher_generation_started": False}
    with DiagnosticTelemetry(OUTPUT, PLAN["telemetry_interval_seconds"]):
        prepare_official_wheel_input(CONFIG)
        install_offline_wheels(CONFIG)
        VERIFICATION = InputVerification(CONFIG)
        INPUT = external_input_view(CONFIG, VERIFICATION)
        MANIFEST = verify_input_manifest(INPUT, CONFIG["external_data"]["revision"], VERIFICATION)
        ROWS = [json.loads(line) for line in (INPUT / "tasks.jsonl").read_text().splitlines()]
        TASKS = {
            task["instance_id"]: task for task in ROWS if task["instance_id"] in PLAN["task_ids"]
        }
        if set(TASKS) != set(PLAN["task_ids"]):
            raise ValueError("diagnostic_task_missing")
        INPUTS = TaskDependencyInputs(CONFIG, INPUT, MANIFEST, VERIFICATION)
        for ISSUE in PLAN["task_ids"]:
            TASK = TASKS[ISSUE]
            ROW = {
                "instance_id": ISSUE,
                "base_commit": TASK["base_commit"],
                "test_command": TASK["install_config"]["test_cmd"],
            }
            PROOF["tasks"][ISSUE] = ROW
            ENVIRONMENT = None
            STARTED = time.monotonic()
            try:
                TASK_INPUT, SETTINGS = INPUTS.stage(TASK)
                ENVIRONMENT = ExternalEnvironment(TASK, TASK_INPUT, OUTPUT / ISSUE, SETTINGS)
                ENVIRONMENT.install()
                for LABEL, PATCH in (("empty", ""), ("gold", TASK["patch"])):
                    ROW[LABEL] = ENVIRONMENT.verify(PATCH, LABEL)
                    save_json(OUTPUT / "diagnostic.json", PROOF)
                    print(
                        json.dumps(
                            {
                                "stage": "diagnostic_test_complete",
                                "instance_id": ISSUE,
                                "label": LABEL,
                                "result": ROW[LABEL],
                            }
                        ),
                        flush=True,
                    )
            except Exception as ERROR:
                ROW.update(error=str(ERROR), traceback=traceback.format_exc())
            finally:
                if ENVIRONMENT is not None:
                    ENVIRONMENT.close()
                ROW["elapsed_seconds"] = time.monotonic() - STARTED
                save_json(OUTPUT / "diagnostic.json", PROOF)
                print(json.dumps({"stage": "diagnostic_task_complete", **ROW}), flush=True)

# %% [markdown]
# ## Save diagnostic receipt

# %%
if __name__ == "__main__":
    PROOF["finished"] = True
    PROOF["files"] = {
        str(p.relative_to(OUTPUT)): file_sha(p)
        for p in OUTPUT.rglob("*")
        if p.is_file() and p.name != "diagnostic.json"
    }
    save_json(OUTPUT / "diagnostic.json", PROOF)
    print(json.dumps({"stage": "diagnostic_complete", "tasks": list(PROOF["tasks"])}), flush=True)
