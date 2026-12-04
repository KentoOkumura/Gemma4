"""Restore an external task independently of the public-task dependency repair."""

from __future__ import annotations

import hashlib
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
import xml.etree.ElementTree as ET
from pathlib import Path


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
