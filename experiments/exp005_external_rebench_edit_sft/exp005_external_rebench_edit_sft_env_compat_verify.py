# %% [markdown]
# # exp005: verify repaired real tasks without internet
# No model inference or training. Compare unchanged empty/gold test acceptance.


# %% [markdown]
# ## Contents
# 1. Imports
# 2. Pinned inputs and grading environment
# 3. Offline runtime setup
# 4. Empty and gold verification
# 5. Save diagnostics


# %% [markdown]
# ## 1. Imports


# %%
from __future__ import annotations

import copy
import glob
import hashlib
import importlib.metadata
import json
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
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

# %% [markdown]
# ## 2. Pinned inputs and grading environment


# %%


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


# %%


def repair_tasks(plan):
    path = Path(plan["tasks_path"])
    if file_sha(path) != plan["selected_tasks_sha256"]:
        raise ValueError("Repair task selection changed")
    tasks = json.loads(path.read_text())
    if [t["instance_id"] for t in tasks] != plan["task_ids"]:
        raise ValueError("Repair task identifiers changed")
    return tasks


def find_repair_manifest(input_root, expected_sha):
    matches = [
        p
        for p in Path(input_root).rglob("input_manifest.json")
        if p.is_file() and file_sha(p) == expected_sha
    ]
    if not matches:
        raise ValueError("Pinned repair input manifest is not attached")
    return matches[0]


def checked_repair_file(root, name, expected):
    path = (Path(root) / name).resolve()
    if not path.is_relative_to(Path(root).resolve()) or file_sha(path) != expected:
        raise ValueError("Repair input file SHA/path mismatch: " + name)
    return path


def verify_repair_input(input_root, expected_sha, plan):
    path = find_repair_manifest(input_root, expected_sha)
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
        checked_repair_file(path.parent, name, expected)
    return path.parent, manifest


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
# ## 3. Offline runtime setup


# %%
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


if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Real task verification must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    PLAN = CONFIG["external_data"]["environment_compatibility_repair"]
    if PLAN.get("unresolved_decisions"):
        raise RuntimeError("Compatibility plan awaits a user decision before execution")
    EXPECTED = CONFIG["external_data"]["environment_compatibility_validation"][
        "prepared_manifest_sha256"
    ]
    INPUT, MANIFEST = verify_repair_input("/kaggle/input", EXPECTED, PLAN)
    prepare_official_wheel_input(CONFIG)
    install_offline_wheels(CONFIG)
    SETTINGS = copy.deepcopy(CONFIG["external_data"])
    SETTINGS["dependency_dirs"] = [str(INPUT)]
    OUTPUT = Path("artifacts/environment_verification").resolve()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    print(
        json.dumps(
            {
                "stage": "repair_verification_started",
                "plan_sha256": PLAN["plan_sha256"],
                "prepared_manifest_sha256": EXPECTED,
                "internet_enabled": False,
            }
        ),
        flush=True,
    )
    RESULTS = []


# %% [markdown]
# ## 4. Empty and gold verification


# %%
if __name__ == "__main__":
    for TASK in repair_tasks(PLAN):
        AUDIT = {"instance_id": TASK["instance_id"], "environment_verified": False}
        ENVIRONMENT = None
        try:
            ENVIRONMENT = ExternalEnvironment(TASK, INPUT, OUTPUT / TASK["instance_id"], SETTINGS)
            # verify creates and installs each patched grading source independently.
            AUDIT["empty"] = ENVIRONMENT.verify("", "empty")
            AUDIT["gold"] = ENVIRONMENT.verify(TASK["patch"], "gold")
            AUDIT["environment_verified"] = (
                AUDIT["empty"]["fail_to_pass_all_failed"] and AUDIT["gold"]["resolved"]
            )
            if not AUDIT["environment_verified"]:
                AUDIT["reason"] = "empty_or_gold_environment_check_failed"
        except Exception as ERROR:
            AUDIT.update(reason=str(ERROR), traceback=traceback.format_exc())
        finally:
            if ENVIRONMENT is not None:
                ENVIRONMENT.close()
        save_json(OUTPUT / TASK["instance_id"] / "audit.json", AUDIT)
        RESULTS.append(AUDIT)
        print(json.dumps({"stage": "repair_verification_result", **AUDIT}), flush=True)


# %% [markdown]
# ## 5. Save diagnostics


# %%
if __name__ == "__main__":
    save_json(
        OUTPUT / "summary.json",
        {
            "plan_sha256": PLAN["plan_sha256"],
            "prepared_manifest_sha256": EXPECTED,
            "internet_enabled": False,
            "tasks": RESULTS,
            "environment_verified": sum(row["environment_verified"] for row in RESULTS),
            "model_training_or_comparison": False,
        },
    )
    FILES = {str(p.relative_to(OUTPUT)): file_sha(p) for p in OUTPUT.rglob("*") if p.is_file()}
    save_json(OUTPUT / "input_manifest.json", {"files": FILES, "plan_sha256": PLAN["plan_sha256"]})
    print(
        json.dumps(
            {
                "stage": "repair_verification_complete",
                "tasks": len(RESULTS),
                "environment_verified": sum(r["environment_verified"] for r in RESULTS),
            }
        ),
        flush=True,
    )
