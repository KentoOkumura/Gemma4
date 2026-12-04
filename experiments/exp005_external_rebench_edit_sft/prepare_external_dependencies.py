"""Prepare portable task interpreters and dependency wheels on Kaggle CPU."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from email.parser import Parser
from functools import partial
from pathlib import Path

import yaml
from data_pipeline import file_sha, save_json, split_tasks
from dependency_inputs import dependency_contract, saved_dependency
from environment import (
    apply_dependency_constraints,
    install_task_offline,
    restore_snapshot,
    task_test_runtime,
    verify_dependency_constraints,
)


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


def prepare_archive_git(config, deadline=None):
    settings = config["external_data"]
    source = Path(settings["dependency_archive_git_dir"]) / "source"
    source.parent.mkdir(parents=True, exist_ok=True)
    if not (source / ".git").is_dir():
        dependency_checked(deadline, ["git", "init", "-q", str(source)])
        dependency_checked(
            deadline,
            [
                "git",
                "-C",
                str(source),
                "fetch",
                "--depth=1",
                "--no-tags",
                "https://github.com/git/git",
                settings["dependency_archive_git_revision"],
            ],
        )
        dependency_checked(
            deadline, ["git", "-C", str(source), "checkout", "--detach", "-q", "FETCH_HEAD"]
        )
    actual = dependency_checked(deadline, ["git", "-C", str(source), "rev-parse", "HEAD"]).strip()
    if actual != settings["dependency_archive_git_revision"]:
        raise ValueError("Archive Git source revision changed")
    binary = source / "git"
    if not binary.is_file():
        print(json.dumps({"archive_git_build_started": actual}), flush=True)
        dependency_run(
            deadline,
            [
                "make",
                "-C",
                str(source),
                "-j" + str(settings["dependency_archive_git_build_workers"]),
                *settings["dependency_archive_git_make_options"],
                "git",
            ],
            check=True,
        )
    version = dependency_checked(deadline, [str(binary), "--version"]).strip()
    if not version.startswith("git version " + settings["dependency_archive_git_version"]):
        raise ValueError("Archive Git version changed")
    print(
        json.dumps(
            {"archive_git_verified": version, "revision": actual, "binary_sha256": file_sha(binary)}
        ),
        flush=True,
    )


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


def clear_dependency_caches(config):
    settings = config["external_data"]
    for key in (
        "dependency_git_cache_dir",
        "dependency_command_cache_dir",
        "dependency_python_cache_dir",
    ):
        if settings.get(key):
            shutil.rmtree(settings[key], ignore_errors=True)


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


def partition_indices(total, partition):
    """Return disjoint indices after excluding verified, already processed ranges."""
    index, count = partition["index"], partition["count"]
    if not 0 <= index < count or total != partition["total_issues"]:
        raise ValueError("Dependency partition does not match the fixed task selection")
    excluded, previous_stop = set(), 0
    for start, stop in partition.get("completed_ranges", []):
        if not 0 <= previous_stop <= start < stop <= total:
            raise ValueError("Completed dependency ranges overlap or are invalid")
        excluded.update(range(start, stop))
        previous_stop = stop
    remaining = [position for position in range(total) if position not in excluded]
    start, stop = len(remaining) * index // count, len(remaining) * (index + 1) // count
    return remaining[start:stop], start, stop, len(remaining)


def partition_tasks(tasks, partition):
    """Partition execution only, after the original global leakage/split checks."""
    if partition is None:
        return tasks, None
    positions, start, stop, remaining = partition_indices(len(tasks), partition)
    identifiers = [task["instance_id"] for task in tasks]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Duplicate task identities in dependency selection")
    order = hashlib.sha256(json.dumps(identifiers, ensure_ascii=False).encode()).hexdigest()
    if partition.get("ordered_task_ids_sha256", order) != order:
        raise ValueError("Ordered dependency task identities changed")
    selected = [tasks[position] for position in positions]
    proof = {
        **partition,
        "start": start,
        "stop": stop,
        "ordered_task_ids_sha256": order,
    }
    if "completed_ranges" in partition:
        proof["remaining_issues"] = remaining
    return selected, proof


def materialize(config, inputs, *, source_inputs=None, resume_inputs=(), deadline=None):
    settings = config["external_data"]
    next_source = settings.get("dependency_preparation_next_source_sha256")
    if next_source and settings["dependency_preparation_source_sha256"] != next_source:
        raise ValueError(
            "dependency_repair_requires_new_contract: preserve existing outputs; "
            "prepare a separate repair plan before executing the changed installer"
        )
    inputs = Path(inputs).resolve()
    source_inputs = Path(source_inputs or inputs).resolve()
    inputs.mkdir(parents=True, exist_ok=True)
    manifest_path = inputs / "input_manifest.json"
    source_manifest = json.loads((source_inputs / "input_manifest.json").read_text())
    if source_manifest["revision"] != config["external_data"]["revision"]:
        raise ValueError("input_revision_mismatch")
    for name, expected in source_manifest["files"].items():
        if file_sha(source_inputs / name) != expected:
            raise ValueError("source_input_content_mismatch: " + name)
    rows = [json.loads(line) for line in (source_inputs / "tasks.jsonl").read_text().splitlines()]
    public = [
        json.loads(line) for line in (source_inputs / "public_tasks.jsonl").read_text().splitlines()
    ]
    selection = split_tasks(
        rows,
        public,
        json.loads((source_inputs / "ancestry.json").read_text()),
        config["external_data"],
    )
    tasks, partition = partition_tasks(
        selection["tasks"], config["external_data"].get("dependency_partition")
    )
    roots = [source_inputs, *map(Path, resume_inputs), inputs]
    downloads = Path(config["external_data"]["dependency_python_cache_dir"])
    downloads.mkdir(parents=True, exist_ok=True)
    cache = Path(config["external_data"]["dependency_command_cache_dir"])
    guard_environment = {
        "EXP005_DEPENDENCY_MIN_FREE_BYTES": str(
            config["external_data"]["dependency_min_disk_free_bytes"]
        ),
        "EXP005_DEPENDENCY_DISK_PATH": str(inputs),
        "EXP005_DEPENDENCY_CAPACITY_POLL_SECONDS": str(
            config["external_data"]["dependency_capacity_poll_seconds"]
        ),
        "PIP_CACHE_DIR": str(cache / "pip"),
        "PIP_NO_CACHE_DIR": "1",
        "UV_CACHE_DIR": str(cache / "uv"),
    }
    old_environment = {name: os.environ.get(name) for name in guard_environment}
    uv_env = dict(os.environ, **guard_environment, UV_PYTHON_INSTALL_DIR=str(downloads))
    results, files = [], {}
    metadata_archive = inputs / "source_metadata.tar.gz"
    if config["external_data"].get("dependency_bootstrap_dir"):
        with tarfile.open(metadata_archive, "w:gz", dereference=True) as archive:
            for name in (
                "tasks.jsonl",
                "ancestry.json",
                "public_tasks.jsonl",
                "input_manifest.json",
            ):
                archive.add(source_inputs / name, arcname=name)
        files[metadata_archive.name] = file_sha(metadata_archive)
    print(
        json.dumps(
            {
                "stage": "dependency_preparation_started",
                "total": len(tasks),
                "task_partition": partition,
                "source_manifest_sha256": file_sha(source_inputs / "input_manifest.json"),
            }
        ),
        flush=True,
    )
    finished, next_task, reason = False, None, None

    def checkpoint():
        for path in (inputs / "interpreters").rglob("*"):
            name = str(path.relative_to(inputs))
            if path.is_file() and name not in files:
                files[name] = file_sha(path)
        summary = inputs / "dependency_preparation.json"
        save_json(summary, results)
        files[summary.name] = file_sha(summary)
        manifest = {
            "revision": source_manifest["revision"],
            "preparation_source_sha256": config["external_data"][
                "dependency_preparation_source_sha256"
            ],
            "source_manifest_sha256": file_sha(source_inputs / "input_manifest.json"),
            "processed_issues": len(results),
            "total_issues": len(tasks),
            "task_partition": partition,
            "execution_finished": finished,
            "dependency_preparation_finished": finished,
            "next_task": next_task,
            "stop_reason": reason,
            "disk_free_bytes": shutil.disk_usage(inputs).free,
            "output_bytes": sum(
                path.stat().st_size for path in inputs.rglob("*") if path.is_file()
            ),
            "files": files,
        }
        save_json(manifest_path, manifest)
        print(
            json.dumps(
                {
                    "stage": "dependency_checkpoint",
                    "processed": len(results),
                    "total": len(tasks),
                    "execution_finished": finished,
                    "manifest_sha256": file_sha(manifest_path),
                }
            ),
            flush=True,
        )
        return manifest

    os.environ.update(guard_environment)
    try:
        for task in tasks:
            next_task = task["instance_id"]
            saved = saved_dependency(task, roots, config)
            if saved is not None:
                results.append(saved)
                continue
            if deadline is not None and time.monotonic() >= deadline:
                raise DependencyWindowExpired("Saved before starting the next task")
            output_bytes = sum(path.stat().st_size for path in inputs.rglob("*") if path.is_file())
            if output_bytes >= config["external_data"]["dependency_part_max_bytes"]:
                raise DependencyCapacityReached(
                    "Saved dependency output at the configured part size"
                )
            if (
                shutil.disk_usage(inputs).free
                < config["external_data"]["dependency_start_min_free_bytes"]
            ):
                raise DependencyCapacityReached(
                    "Saved before starting another task with insufficient free disk"
                )
            downloads.mkdir(parents=True, exist_ok=True)
            receipt = inputs / "dependency_receipts" / (task["instance_id"] + ".json")
            try:
                result = prepare_one(
                    task, config, source_inputs, inputs, roots, downloads, uv_env, deadline
                )
            except DependencyWindowExpired:
                shutil.rmtree(inputs / "wheels" / task["instance_id"], ignore_errors=True)
                raise
            except SnapshotContentMismatch:
                raise
            except Exception as error:
                if "No space left on device" in str(error) + str(getattr(error, "stderr", "")):
                    shutil.rmtree(inputs / "wheels" / task["instance_id"], ignore_errors=True)
                    raise DependencyCapacityReached(
                        "Task interrupted by disk pressure; not excluded"
                    ) from error
                result = {"instance_id": task["instance_id"], "ready": False, "reason": str(error)}
                if isinstance(error, subprocess.CalledProcessError):
                    result.update(
                        stdout=error.stdout, stderr=error.stderr, returncode=error.returncode
                    )
                shutil.rmtree(inputs / "wheels" / task["instance_id"], ignore_errors=True)
            finally:
                clear_dependency_caches(config)
            result["preparation_contract_sha256"] = dependency_contract(task, config)
            diagnostic_dir = inputs / "dependency_installation" / task["instance_id"]
            if diagnostic_dir.exists():
                result.setdefault("files", {}).update(
                    {
                        str(path.relative_to(inputs)): file_sha(path)
                        for path in diagnostic_dir.iterdir()
                        if path.is_file()
                    }
                )
            save_json(receipt, result)
            files[str(receipt.relative_to(inputs))] = file_sha(receipt)
            files.update(result.get("files", {}))
            snapshot_name = task.get("snapshot_file")
            if snapshot_name and (inputs / snapshot_name).is_file():
                files[snapshot_name] = file_sha(inputs / snapshot_name)
            results.append(result)
            print(
                json.dumps(
                    {
                        "stage": "task_dependencies",
                        "completed": len(results),
                        "total": len(tasks),
                        "instance_id": task["instance_id"],
                        "ready": result["ready"],
                    }
                ),
                flush=True,
            )
            checkpoint()
        finished, next_task = True, None
    except DependencyWindowExpired as error:
        reason = str(error)
        pending_snapshot = task.get("snapshot_file")
        if pending_snapshot and pending_snapshot not in files:
            (inputs / pending_snapshot).unlink(missing_ok=True)
    finally:
        try:
            manifest = checkpoint()
        finally:
            for name, previous in old_environment.items():
                if previous is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = previous
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--inputs", required=True)
    arguments = parser.parse_args()
    materialize(yaml.safe_load(Path(arguments.config).read_text()), arguments.inputs)
