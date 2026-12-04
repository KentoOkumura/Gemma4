# %% [markdown]
# # exp005: repair dependencies for two tasks with dependency compatibility failures
# Keep original snapshots and install commands. Record new wheel versions separately.


# %% [markdown]
# ## Contents
# 1. Imports
# 2. Pinned input checks
# 3. Task dependency preparation
# 4. Run one attempt per task
# 5. Verify and save all output files


# %% [markdown]
# ## 1. Imports


# %%
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import urllib.request
from email.parser import Parser
from functools import partial
from pathlib import Path

import yaml

# %% [markdown]
# ## 2. Pinned input checks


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


# %% [markdown]
# ## 3. Task dependency preparation


# %%


class DependencyWindowExpired(RuntimeError):
    pass


class DependencyCapacityReached(DependencyWindowExpired):
    pass


class SnapshotContentMismatch(RuntimeError):
    pass


def ensure_task_snapshot(task, inputs, roots, config, deadline):
    name = task.get("snapshot_file", "snapshots/" + task["instance_id"] + ".tar")
    for root in roots:
        saved = Path(root) / name
        if saved.is_file():
            if file_sha(saved) != task["snapshot_sha256"]:
                raise SnapshotContentMismatch("Saved source archive differs from the fixed input")
            return saved
    mirror = Path(config["external_data"]["dependency_git_cache_dir"]) / (
        task["repo"].replace("/", "__") + ".git"
    )
    mirror.parent.mkdir(parents=True, exist_ok=True)
    if not mirror.exists():
        dependency_run(deadline, ["git", "init", "--bare", "-q", str(mirror)], check=True)
    present = dependency_run(
        deadline,
        ["git", "--git-dir", str(mirror), "cat-file", "-e", task["base_commit"] + "^{commit}"],
        capture_output=True,
    )
    if present.returncode:
        dependency_run(
            deadline,
            [
                "git",
                "--git-dir",
                str(mirror),
                "fetch",
                "--depth=1",
                "--no-tags",
                "https://github.com/" + task["repo"],
                task["base_commit"] + ":refs/exp005/" + task["base_commit"],
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    output = Path(inputs) / name
    output.parent.mkdir(parents=True, exist_ok=True)
    dependency_run(
        deadline,
        [
            str(Path(config["external_data"]["dependency_archive_git_dir"]) / "source/git"),
            "--git-dir",
            str(mirror),
            "archive",
            "--format=tar.gz",
            "--output",
            str(output),
            task["base_commit"],
        ],
        check=True,
    )
    if file_sha(output) != task["snapshot_sha256"]:
        output.unlink()
        raise SnapshotContentMismatch("Fetched source archive differs from the fixed input")
    print(
        json.dumps(
            {"snapshot_sha256_verified": task["instance_id"], "sha256": task["snapshot_sha256"]}
        ),
        flush=True,
    )
    return output


def dependency_run(deadline, argv, **kwargs):
    timeout = kwargs.pop("timeout", None)
    deadline_limited = False
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise DependencyWindowExpired("Dependency preparation reached its save deadline")
        if timeout is None or remaining < timeout:
            timeout, deadline_limited = remaining, True
    check = kwargs.pop("check", False)
    if kwargs.pop("capture_output", False):
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    started = time.monotonic()
    minimum_free = int(os.environ.get("EXP005_DEPENDENCY_MIN_FREE_BYTES", "0"))
    disk_path = os.environ.get("EXP005_DEPENDENCY_DISK_PATH", "/tmp")
    poll_seconds = float(os.environ.get("EXP005_DEPENDENCY_CAPACITY_POLL_SECONDS", "2"))
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as process:
        try:
            while True:
                if minimum_free and shutil.disk_usage(disk_path).free < minimum_free:
                    raise DependencyCapacityReached("Saved before exhausting Kaggle disk space")
                remaining = None if timeout is None else timeout - (time.monotonic() - started)
                if remaining is not None and remaining <= 0:
                    raise subprocess.TimeoutExpired(argv, timeout)
                wait = remaining
                if minimum_free:
                    wait = poll_seconds if remaining is None else min(poll_seconds, remaining)
                try:
                    stdout, stderr = process.communicate(timeout=wait)
                    break
                except subprocess.TimeoutExpired:
                    if not minimum_free:
                        raise
        except DependencyCapacityReached:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            if deadline_limited:
                raise DependencyWindowExpired("Saved before the Kaggle session deadline") from None
            raise subprocess.TimeoutExpired(argv, timeout, output=stdout, stderr=stderr) from None
    if check and process.returncode:
        raise subprocess.CalledProcessError(process.returncode, argv, stdout, stderr)
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def dependency_checked(deadline, argv, **kwargs):
    return dependency_run(
        deadline, argv, check=True, capture_output=True, text=True, **kwargs
    ).stdout


def retained_build_requirements(directory):
    """Include static and hook-discovered build dependencies, at their actual versions."""
    requirements = set()
    # pip --no-clean retains isolated build environments, including both overlay
    # and normal prefixes. Do not include the project/dist-info in the source tree.
    for environment in Path(directory).glob("pip-build-env-*"):
        for metadata in environment.rglob("*.dist-info/METADATA"):
            value = Parser().parsestr(metadata.read_text())
            name, version = value.get("Name", ""), value.get("Version", "")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name) or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_.+!-]*", version
            ):
                raise ValueError("invalid_build_dependency_metadata")
            requirements.add(name + "==" + version)
    return sorted(requirements)


def prepare_one(task, config, source_inputs, inputs, roots, downloads, uv_env, deadline):
    if task.get("preparation_error"):
        raise ValueError(task["preparation_error"])
    if "pytest" not in task["install_config"]["test_cmd"]:
        raise ValueError("external_test_runner_not_supported")
    match = re.search(r"python_base_(\d)(\d+)", task["install_config"]["base_image_name"])
    if not match:
        raise ValueError("unsupported_python_base_image")
    version = match.group(1) + "." + match.group(2)
    portable = next(
        (
            Path(root) / "interpreters" / version
            for root in roots
            if (Path(root) / "interpreters" / version / "bin/python3").is_file()
        ),
        inputs / "interpreters" / version,
    )
    if not portable.exists():
        dependency_run(
            deadline,
            [
                "uv",
                "python",
                "install",
                "--install-dir",
                str(downloads),
                "--no-bin",
                "--no-registry",
                version,
            ],
            env=uv_env,
            check=True,
        )
        binary = Path(
            dependency_checked(
                deadline,
                ["uv", "python", "find", "--no-project", "--managed-python", version],
                env=uv_env,
            ).strip()
        )
        if not binary.is_relative_to(downloads):
            raise ValueError("unexpected_interpreter_installation")
        shutil.copytree(binary.parents[1], portable, symlinks=False)
    with tempfile.TemporaryDirectory(prefix="exp005-dependencies-") as temporary:
        temporary = Path(temporary)
        workspace = temporary / "workspace"
        snapshot = ensure_task_snapshot(task, inputs, roots, config, deadline)
        restore_snapshot(task, snapshot, workspace)
        venv = temporary / "venv"
        build_temporary = temporary / "pip-build"
        build_temporary.mkdir()
        dependency_run(
            deadline, [str(portable / "bin/python3"), "-m", "venv", str(venv)], check=True
        )
        env = dict(
            os.environ,
            PATH=str(venv / "bin") + os.pathsep + os.environ.get("PATH", ""),
            PYTHONDONTWRITEBYTECODE="1",
            PIP_NO_CLEAN="1",
            TMPDIR=str(build_temporary),
        )
        constraints = apply_dependency_constraints(task, config["external_data"], env, temporary)
        for command in task["install_config"].get("install", []):
            dependency_run(
                deadline,
                ["bash", "-c", command],
                cwd=workspace,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=config["external_data"]["install_timeout_seconds"],
            )
        freeze = dependency_checked(
            deadline, [str(venv / "bin/python"), "-m", "pip", "freeze"], cwd=workspace
        )
        verify_dependency_constraints(freeze, constraints)
        test_inputs = prepare_test_inventory(
            task, config["external_data"], inputs, venv / "bin/python", deadline
        )
        requirements = []
        for line in freeze.splitlines():
            if line.startswith(("-e ", "#")) or " @ file:" in line:
                continue
            requirements.append(line)
        requirement_file = temporary / "dependencies.txt"
        requirement_file.write_text("\n".join(requirements) + "\n")
        wheelhouse = inputs / "wheels" / task["instance_id"]
        wheelhouse.mkdir(parents=True, exist_ok=True)
        dependency_run(
            deadline,
            [
                str(venv / "bin/python"),
                "-m",
                "pip",
                "wheel",
                "--wheel-dir",
                str(wheelhouse),
                "-r",
                str(requirement_file),
                "pip",
                "setuptools",
                "wheel",
            ],
            cwd=workspace,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=config["external_data"]["install_timeout_seconds"],
        )
        build_requirements = retained_build_requirements(build_temporary)
        for requirement in build_requirements:
            # Distinct isolated builds may require different versions of the same
            # backend. Save each wheel without resolving them into one environment.
            dependency_run(
                deadline,
                [
                    str(venv / "bin/python"),
                    "-m",
                    "pip",
                    "wheel",
                    "--no-deps",
                    "--wheel-dir",
                    str(wheelhouse),
                    requirement,
                ],
                cwd=workspace,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=config["external_data"]["install_timeout_seconds"],
            )
        # An online install is insufficient evidence: replay from the untouched
        # archive and a pip-free venv, with indexes and caches disabled.
        offline_workspace, offline_venv = temporary / "offline-source", temporary / "offline-venv"
        restore_snapshot(task, snapshot, offline_workspace)
        dependency_run(
            deadline,
            [str(portable / "bin/python3"), "-m", "venv", "--without-pip", str(offline_venv)],
            check=True,
        )
        validation_output = inputs / "dependency_installation" / task["instance_id"]
        offline = install_task_offline(
            task,
            offline_venv,
            offline_workspace,
            validation_output,
            wheelhouse,
            config["external_data"],
            runner=partial(dependency_run, deadline),
        )
        result = {
            "instance_id": task["instance_id"],
            "ready": True,
            "python_version": dependency_checked(
                deadline, [str(portable / "bin/python3"), "--version"]
            ).strip(),
            "installed": freeze,
            "requirements": requirements,
            "build_requirements": build_requirements,
            "compatibility_constraints": constraints,
            "test_runtime": task_test_runtime(task, config["external_data"]),
            "offline_install_verified": True,
            "offline_installation": offline,
            "files": {
                str(path.relative_to(inputs)): file_sha(path) for path in wheelhouse.glob("*.whl")
            },
        }
        result["files"].update(
            {
                str(path.relative_to(inputs)): file_sha(path)
                for path in validation_output.iterdir()
                if path.is_file()
            }
        )
        result["files"].update(test_inputs)

    return result


# %%


def repair_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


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


def stage_repair_sources(plan, input_root, output):
    """Copy only selected source archives and their recorded Python interpreter."""
    if repair_digest({k: v for k, v in plan.items() if k != "plan_sha256"}) != plan["plan_sha256"]:
        raise ValueError("Repair plan changed")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    source_manifest = find_repair_manifest(input_root, plan["source_manifest_sha256"])
    source = json.loads(source_manifest.read_text())
    if source["preparation_source_sha256"] != plan["historical_preparation_source_sha256"]:
        raise ValueError("Historical preparation identity changed")
    archive_name = "source_metadata.tar.gz"
    metadata = checked_repair_file(
        source_manifest.parent, archive_name, source["files"][archive_name]
    )
    # Validate the complete original task file, then match the selected records.
    tasks = repair_tasks(plan)
    selected = {t["instance_id"]: t for t in tasks}
    found, task_hash = {}, hashlib.sha256()
    with tarfile.open(metadata) as archive:
        members = [m for m in archive if m.name == "tasks.jsonl" and m.isfile()]
        if len(members) != 1:
            raise ValueError("Expected one immutable task file")
        for line in archive.extractfile(members[0]):
            task_hash.update(line)
            task = json.loads(line)
            if task["instance_id"] in selected:
                found[task["instance_id"]] = task
    if task_hash.hexdigest() != plan["tasks_file_sha256"] or found != selected:
        raise ValueError("Selected tasks differ from immutable source metadata")
    copied = {}
    snapshots = {task["snapshot_file"]: task["snapshot_sha256"] for task in tasks}
    for name, expected in source["files"].items():
        if name in snapshots:
            if expected != snapshots[name]:
                raise ValueError("Task snapshot differs from preservation manifest")
        elif not name.startswith("interpreters/" + plan["python_version"] + "/"):
            continue
        original = checked_repair_file(source_manifest.parent, name, expected)
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, target)
        if file_sha(target) != expected:
            raise ValueError("Repair staging copy mismatch")
        copied[name] = expected
    if not snapshots.keys() <= copied.keys():
        raise ValueError("Missing selected source snapshots")
    binary = output / "interpreters" / plan["python_version"] / "bin/python3"
    binary.chmod(binary.stat().st_mode | 0o111)
    for issue in selected:
        name = "dependency_receipts/" + issue + ".json"
        original = checked_repair_file(source_manifest.parent, name, source["files"][name])
        save_json(
            output / "original_receipts" / (issue + ".json"), json.loads(original.read_text())
        )
    save_json(output / "repair_plan.json", plan)
    save_json(
        output / "source_copy_verification.json",
        {
            "source_manifest_sha256": plan["source_manifest_sha256"],
            "tasks_file_sha256": task_hash.hexdigest(),
            "verified_files": len(copied),
            "files": copied,
        },
    )
    print(
        json.dumps(
            {
                "stage": "repair_inputs_verified",
                "tasks": len(selected),
                "verified_files": len(copied),
            }
        ),
        flush=True,
    )


def prepare_repair_task(task, config, output, deadline, *, plan=None):
    """One preparation attempt per selected task; retain failures and version changes."""
    plan = plan if plan is not None else config["external_data"]["environment_repair"]
    if plan.get("dependency_compatibility", {}) != config["external_data"].get(
        "dependency_compatibility", {}
    ):
        raise ValueError("Repair dependency constraints differ from the fixed plan")
    if plan.get("task_test_runtime", {}) != config["external_data"].get("task_test_runtime", {}):
        raise ValueError("Repair test runtime differs from the fixed plan")
    output = Path(output)
    issue = task["instance_id"]
    receipt_path = output / "dependency_receipts" / (issue + ".json")
    if receipt_path.exists():
        raise ValueError("A selected task was already attempted; no implicit retry")
    started = time.monotonic()
    print(json.dumps({"stage": "repair_task_started", "instance_id": issue}), flush=True)
    try:
        receipt = prepare_one(
            task,
            config,
            output,
            output,
            [output],
            output / "unused_python_downloads",
            dict(os.environ),
            deadline,
        )
    except Exception as error:
        receipt = {
            "instance_id": issue,
            "ready": False,
            "offline_install_verified": False,
            "reason": str(error),
            "traceback": traceback.format_exc(),
        }
        if isinstance(error, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
            receipt.update(
                stdout=error.stdout.decode(errors="replace")
                if isinstance(error.stdout, bytes)
                else error.stdout,
                stderr=error.stderr.decode(errors="replace")
                if isinstance(error.stderr, bytes)
                else error.stderr,
            )
    original = json.loads((output / "original_receipts" / (issue + ".json")).read_text())
    receipt.update(
        elapsed_seconds=time.monotonic() - started,
        repair_plan_sha256=plan["plan_sha256"],
        preparation_source_sha256=config["external_data"][
            "dependency_preparation_next_source_sha256"
        ],
        original_installed=original.get("installed"),
        installed_changed=(
            receipt.get("installed") != original.get("installed") if receipt.get("ready") else None
        ),
    )
    save_json(receipt_path, receipt)
    print(
        json.dumps(
            {
                "stage": "repair_task_result",
                "instance_id": issue,
                "ready": receipt["ready"],
                "reason": receipt.get("reason"),
                "build_requirements": receipt.get("build_requirements"),
                "installed_changed": receipt["installed_changed"],
            }
        ),
        flush=True,
    )
    return receipt


def seal_repair_output(output, plan, receipts):
    output = Path(output)
    files = {
        str(p.relative_to(output)): file_sha(p)
        for p in sorted(output.rglob("*"))
        if p.is_file() and p.name not in {"input_manifest.json", "verification.json"}
    }
    manifest = {
        "plan_sha256": plan["plan_sha256"],
        "preparation_source_sha256": plan["next_preparation_source_sha256"],
        "source_manifest_sha256": plan["source_manifest_sha256"],
        "tasks": plan["task_ids"],
        "ready_tasks": [r["instance_id"] for r in receipts if r["ready"]],
        "failed_tasks": [r["instance_id"] for r in receipts if not r["ready"]],
        "files": files,
    }
    save_json(output / "input_manifest.json", manifest)
    for name, expected in files.items():
        checked_repair_file(output, name, expected)
    proof = {
        "manifest_sha256": file_sha(output / "input_manifest.json"),
        "all_files_verified": True,
        "verified_files": len(files),
    }
    save_json(output / "verification.json", proof)
    print(
        json.dumps(
            {
                "stage": "repair_preparation_saved",
                **proof,
                "ready_tasks": manifest["ready_tasks"],
                "failed_tasks": manifest["failed_tasks"],
            }
        ),
        flush=True,
    )
    return manifest


# %% [markdown]
# ## 4. Run one attempt per task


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


def prepare_test_inventory(task, settings, inputs, python, deadline):
    """Save a public documentation inventory on Kaggle for unchanged offline fixtures."""
    policy = task_test_runtime(task, settings)
    if not policy:
        return {}
    inventory = policy["inventory"]
    url = inventory["url"]
    if not url.startswith("https://docs.python.org/"):
        raise ValueError("test_inventory_source_not_allowed")
    timeout = settings["test_inventory_download_timeout_seconds"]
    if deadline is not None:
        timeout = min(timeout, deadline - time.monotonic())
    if timeout <= 0:
        raise DependencyWindowExpired("No time to prepare the public documentation inventory")
    with urllib.request.urlopen(url, timeout=timeout) as response:
        content = response.read(settings["test_inventory_max_download_bytes"] + 1)
    if len(content) > settings["test_inventory_max_download_bytes"]:
        raise ValueError("test_inventory_download_limit")
    root = Path(inputs).resolve()
    raw, converted = [root / inventory[key] for key in ("raw_file", "json_file")]
    if any(not path.resolve().is_relative_to(root) for path in (raw, converted)):
        raise ValueError("test_inventory_path_escapes")
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(content)
    program = (
        "import json,sys; from pathlib import Path; from sphobjinv import Inventory; "
        "inv=Inventory(fname_zlib=sys.argv[1]); data=inv.json_dict(); "
        "assert inv.project==sys.argv[3] and inv.count>0; "
        "assert Inventory(data).json_dict()==data; "
        "Path(sys.argv[2]).write_text(json.dumps(data))"
    )
    dependency_run(
        deadline,
        [str(python), "-c", program, str(raw), str(converted), inventory["project"]],
        check=True,
        capture_output=True,
        text=True,
        timeout=settings["install_timeout_seconds"],
    )
    return {str(path.relative_to(root)): file_sha(path) for path in (raw, converted)}


if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Dependency preparation must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    PLAN = CONFIG["external_data"]["environment_compatibility_repair"]
    if PLAN.get("unresolved_decisions"):
        raise RuntimeError("Compatibility plan awaits a user decision before execution")
    OUTPUT = Path("artifacts/environment_repair").resolve()
    SETTINGS = CONFIG["external_data"]
    DEADLINE = (
        time.monotonic()
        + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600
        - SETTINGS["dependency_deadline_margin_seconds"]
    )
    os.environ.update(
        PYTHONDONTWRITEBYTECODE="1",
        PIP_NO_CACHE_DIR="1",
        EXP005_DEPENDENCY_MIN_FREE_BYTES=str(SETTINGS["dependency_min_disk_free_bytes"]),
        EXP005_DEPENDENCY_DISK_PATH="/kaggle/working",
        EXP005_DEPENDENCY_CAPACITY_POLL_SECONDS=str(SETTINGS["dependency_capacity_poll_seconds"]),
    )
    print(
        json.dumps(
            {
                "stage": "repair_preparation_started",
                "plan_sha256": PLAN["plan_sha256"],
                "task_ids": PLAN["task_ids"],
                "internet_enabled": True,
            }
        ),
        flush=True,
    )
    stage_repair_sources(PLAN, "/kaggle/input", OUTPUT)
    RECEIPTS = []
    for TASK in repair_tasks(PLAN):
        if time.monotonic() >= DEADLINE:
            raise RuntimeError("Repair deadline reached; no implicit retry")
        if shutil.disk_usage(OUTPUT).free < SETTINGS["dependency_start_min_free_bytes"]:
            raise RuntimeError("Insufficient disk for the next task")
        RECEIPTS.append(prepare_repair_task(TASK, CONFIG, OUTPUT, DEADLINE, plan=PLAN))


# %% [markdown]
# ## 5. Verify and save all output files


# %%
if __name__ == "__main__":
    MANIFEST = seal_repair_output(OUTPUT, PLAN, RECEIPTS)
    print(
        json.dumps(
            {
                "stage": "repair_preparation_complete",
                "ready": len(MANIFEST["ready_tasks"]),
                "total": len(PLAN["task_ids"]),
            }
        ),
        flush=True,
    )
