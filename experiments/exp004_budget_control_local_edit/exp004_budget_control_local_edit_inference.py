# %% [markdown]
# # exp004_budget_control_local_edit: fixed-operation skill comparison
# Compare the unchanged four-file control and a fixed-operation skill agent.
# Run the official harness on all public
# tasks in the repaired environment, reusing the completed CPU environment audit.
# The ZIP is the agent configuration; task results are development evidence.
#
# ## Contents
# 1. Imports
# 2. Configuration, content hashes, and agent packaging
# 3. Offline runtime and input checks
# 4. Checkpoint and first-attempt aggregation helpers
# 5. Official harness, trace, JUnit, and timing helpers
# 6. Setup and configuration
# 7. Input checks, packaging, server startup, and official compile
# 8. Sequential patch generation and verification
# 9. Stop the model server and retain the CPU environment audit
# 10. Metrics and generated artifacts

# %% [markdown]
# ## 1. Imports
# Only standard libraries and YAML are needed to inspect/build the agent locally.
# Official GPU dependencies are installed from the pinned offline wheelhouse.

# %%
from __future__ import annotations

import asyncio
import concurrent.futures
import copy
import dataclasses
import glob
import hashlib
import importlib.metadata
import inspect
import json
import os
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import time
import traceback
import venv
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import yaml

# %% [markdown]
# ## 2. Configuration, content hashes, and agent packaging
# Numeric parameters and the original prompt come from config.yaml. Generated
# UTF-8 contents must match the archived FILES dictionary byte for byte.


# %%
def utc_now():
    return datetime.now(UTC).isoformat()


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def content_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def render_agent_files(config):
    agent = config["agent"]
    sampling = agent["sampling"]
    thinking = sampling["thinking_config"]
    evaluation = agent["evaluation"]
    files = {
        "agent.yaml": (
            f"name: {agent['name']}\nmodel: {config['model']['name']}\n"
            "instruction: !include prompts/system.md\ntools:\n"
            + "".join(f"  - {tool}\n" for tool in agent["tools"])
            + "generate_content_config: !include configs/sampling.yaml\n"
        ),
        "configs/sampling.yaml": (
            f"temperature: {sampling['temperature']}\ntop_p: {sampling['top_p']}\n"
            f"max_output_tokens: {sampling['max_output_tokens']}\nthinking_config:\n"
            f"  thinking_budget: {thinking['thinking_budget']}\n"
            f"  include_thoughts: {str(thinking['include_thoughts']).lower()}\n"
        ),
        "eval_config.yaml": "evaluation:\n"
        + "".join(
            f"  {key}: {evaluation[key]}\n"
            for key in ("timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns")
        ),
        "prompts/system.md": agent["instruction"],
    }
    actual = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()}
    if actual != config["reference"]["file_sha256"]:
        raise ValueError("Agent files differ from archived Budget-Fit; contract change required")
    return files


def package_agent(config, output, base_dir=None):
    files = render_variant_files(config, base_dir)
    output = Path(output)
    agent_dir = output / "agent"
    if agent_dir.exists():
        shutil.rmtree(agent_dir)
    for name, text in files.items():
        path = agent_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    zip_path = output / "submission.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            # Stable ZIP metadata; the content hashes remain the primary proof.
            info = zipfile.ZipInfo(name, date_time=(2026, 10, 9, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name].encode())
    with zipfile.ZipFile(zip_path) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != set(files):
            raise ValueError("Agent ZIP failed content/CRC validation")
    return agent_dir, zip_path


# %% [markdown]
# ## 3. Offline runtime and input checks
# Require four L4 GPUs before model startup. Verify wheel contents before
# installation and record installed package versions. The session limit must be
# observed separately from the competition's aggregate generation budget.


# %%
def check_gpus(config):
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        check=True,
    )
    gpus = []
    for line in result.stdout.splitlines():
        name, memory = line.rsplit(",", 1)
        gpus.append({"name": name.strip(), "memory_total_mib": int(memory.strip())})
    runtime = config["runtime"]
    if len(gpus) != runtime["required_gpu_count"] or any(
        runtime["required_gpu_name"] not in gpu["name"] for gpu in gpus
    ):
        raise RuntimeError(f"Expected L4 x4, observed {gpus}")
    print(json.dumps({"gpus": gpus}), flush=True)
    return gpus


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


def hash_tree(root):
    root = Path(root)
    files = {
        str(path.relative_to(root)): sha256_file(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }
    if not files:
        raise FileNotFoundError(f"Empty required input directory: {root}")
    return {"files": files, "content_sha256": content_sha(files)}


def load_public_tasks(config):
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.models import load_tasks

    root = Path(config["runtime"]["data_dir"])
    task_path = root / "tasks.jsonl"
    if sha256_file(task_path) != config["validation"]["tasks_sha256"]:
        raise ValueError("Public development task contents changed")
    tasks = load_tasks(task_path)
    ids = [task.instance_id for task in tasks]
    if len(ids) != config["validation"]["denominator"] or len(ids) != len(set(ids)):
        raise ValueError("Public task count/unique IDs do not match the contract")
    for name in ("snapshots", "graphs", "embeddings", "wheels"):
        if not (root / name).is_dir():
            raise FileNotFoundError(root / name)
    for task in tasks:
        paths = resolve_task_snapshot_paths(root / "snapshots", task.instance_id, task.repo)
        for path in paths:
            if path is not None and not path.is_file():
                raise FileNotFoundError(path)
        if not task.patch or not task.test_patch:
            raise ValueError(f"Missing gold/test specification for {task.instance_id}")
    return tasks


# %% [markdown]
# ## 4. Checkpoint and first-attempt aggregation helpers
# Persist started markers before running a task. On resume, a started attempt
# without a terminal result remains interrupted in the primary denominator.
# Later attempts never replace the first attempt. Manifest/content mismatches
# stop evaluation rather than combining incompatible runs.


# %%
def task_key(instance_id):
    return hashlib.sha256(instance_id.encode()).hexdigest()[:24]


def attempt_dir(output, instance_id, mode="agent", attempt=1):
    return Path(output) / "tasks" / task_key(instance_id) / mode / f"attempt_{attempt:03d}"


def begin_attempt(output, task, mode="agent", session=None):
    parent = attempt_dir(output, task.instance_id, mode).parent
    number = 1
    while (parent / f"attempt_{number:03d}").exists():
        number += 1
    directory = parent / f"attempt_{number:03d}"
    directory.mkdir(parents=True)
    atomic_json(
        directory / "started.json",
        {
            "instance_id": task.instance_id,
            "repo": task.repo,
            "mode": mode,
            "attempt": number,
            "started_at": utc_now(),
            "session": session,
        },
    )
    return directory


def primary_record(output, task, mode="agent"):
    directory = attempt_dir(output, task.instance_id, mode)
    result = directory / "result.json"
    if result.exists():
        value = json.loads(result.read_text())
        if value["instance_id"] != task.instance_id or value["repo"] != task.repo:
            raise ValueError("Checkpoint result identity mismatch")
        return value
    if (directory / "started.json").exists():
        return {
            "instance_id": task.instance_id,
            "repo": task.repo,
            "state": "interrupted",
            "resolved": False,
        }
    return {
        "instance_id": task.instance_id,
        "repo": task.repo,
        "state": "unattempted",
        "resolved": False,
    }


def aggregate_results(tasks, output):
    records = [primary_record(output, task) for task in tasks]
    if not records or len({row["instance_id"] for row in records}) != len(records):
        raise ValueError("Aggregate requires a nonempty unique task set")
    by_repo = defaultdict(list)
    for row in records:
        by_repo[row["repo"]].append(row)
    resolved = sum(row["resolved"] is True and row["state"] == "finished" for row in records)
    summary = {
        "denominator": len(tasks),
        "resolved": resolved,
        "resolution_rate": resolved / len(tasks),
        "primary_attempt": 1,
        "states": dict(Counter(row["state"] for row in records)),
        "outcomes": dict(Counter(row.get("outcome", row["state"]) for row in records)),
        "by_repo": {
            repo: {
                "denominator": len(rows),
                "resolved": sum(
                    row["resolved"] is True and row["state"] == "finished" for row in rows
                ),
                "states": dict(Counter(row["state"] for row in rows)),
            }
            for repo, rows in sorted(by_repo.items())
        },
        "environment_checks": {
            mode: dict(
                Counter(
                    primary_record(output, task, mode).get(
                        "outcome", primary_record(output, task, mode)["state"]
                    )
                    for task in tasks
                )
            )
            for mode in ("gold", "empty")
        },
    }
    atomic_json(Path(output) / "summary.json", summary)
    atomic_json(Path(output) / "task_results.json", records)
    return summary


def checkpoint_inventory(output):
    root = Path(output)
    inventory = {}
    for started in sorted((root / "tasks").rglob("started.json")):
        directory = started.parent
        paths = directory.rglob("*") if (directory / "result.json").exists() else [started]
        for path in paths:
            if path.is_file() and not path.name.endswith(".tmp"):
                inventory[str(path.relative_to(root))] = sha256_file(path)
    return inventory


def validate_checkpoint(output):
    root = Path(output)
    sealed = json.loads((root / "checkpoint_sha256.json").read_text())
    current = checkpoint_inventory(root)
    for name, digest in sealed.items():
        if current.get(name) != digest:
            raise ValueError(f"Checkpoint file content mismatch: {name}")
    # A hard kill can happen after result.json was written but before the next seal.
    # The previously sealed started marker anchors that task. Validate saved evidence.
    for path in (root / "tasks").rglob("result.json"):
        result = json.loads(path.read_text())
        for name, digest in result.get("evidence_sha256", {}).items():
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe checkpoint evidence path")
            if sha256_file(path.parent / relative) != digest:
                raise ValueError("Unsealed task evidence content mismatch")
    return current


def seal_checkpoint(output):
    atomic_json(Path(output) / "checkpoint_sha256.json", checkpoint_inventory(output))


def initialize_checkpoint(output, contract, resume_dir=None, resume_upgrade=None):
    output = Path(output)
    if resume_dir:
        previous = Path(resume_dir)
        if previous.resolve() != output.resolve():
            if (output / "tasks").exists():
                raise ValueError("Cannot overlay resume input onto existing task evidence")
            old = json.loads((previous / "manifest.json").read_text())
            changed = old["contract"] != contract
            if changed:
                upgrade = resume_upgrade or {}
                allowed = {"source_sha256", "config_sha256"}
                guard_upgrade = upgrade.get("parser_progress_guard")
                if guard_upgrade:
                    if (
                        old["contract"].get("parser_progress_guard") is not None
                        or contract.get("parser_progress_guard") != guard_upgrade
                    ):
                        raise ValueError("Resume parser progress guard transition differs")
                    allowed.add("parser_progress_guard")
                if (
                    sha256_file(previous / "manifest.json") != upgrade.get("manifest_sha256")
                    or any(
                        old["contract"].get(key) != upgrade.get(key)
                        for key in ("source_sha256", "config_sha256")
                    )
                    or {k: v for k, v in old["contract"].items() if k not in allowed}
                    != {k: v for k, v in contract.items() if k not in allowed}
                ):
                    raise ValueError(
                        "Resume task/config/source/package/model/runtime manifest mismatch"
                    )
            validate_checkpoint(previous)
            shutil.copytree(previous / "tasks", output / "tasks")
            if changed:
                atomic_json(
                    output / "manifest.json",
                    {
                        "contract": contract,
                        "created_at": old["created_at"],
                        "resume_history": [
                            {
                                "previous_manifest": old,
                                "previous_manifest_sha256": sha256_file(previous / "manifest.json"),
                                "checkpoint_sha256": sha256_file(
                                    previous / "checkpoint_sha256.json"
                                ),
                                "reason": resume_upgrade.get(
                                    "reason", "Authorized server-failure recording only"
                                ),
                            }
                        ],
                    },
                )
            else:
                shutil.copy2(previous / "manifest.json", output / "manifest.json")
            shutil.copy2(previous / "checkpoint_sha256.json", output / "checkpoint_sha256.json")
            audit = previous / "reused_environment_audit.json"
            if audit.is_file():
                shutil.copy2(audit, output / audit.name)
            if (previous / "sessions").is_dir():
                shutil.copytree(previous / "sessions", output / "sessions", dirs_exist_ok=True)
    path = output / "manifest.json"
    if path.exists():
        previous = json.loads(path.read_text())
        if previous["contract"] != contract:
            raise ValueError("Checkpoint manifest differs from current contract")
        if (output / "checkpoint_sha256.json").exists():
            validate_checkpoint(output)
    else:
        atomic_json(path, {"contract": contract, "created_at": utc_now()})


def restore_resume_archive(config, package_dir):
    runtime = config["runtime"]
    checkpoint = runtime.get("resume_checkpoint")
    if not checkpoint:
        return runtime.get("resume_dir")
    base = Path(package_dir).resolve()
    if not checkpoint.get("archive"):
        directory = resolve_input_directory(checkpoint["dataset_dir"], "checkpoint_sha256.json")
        inventory_path = base / checkpoint["file_inventory"]
        if sha256_file(inventory_path) != checkpoint["file_inventory_sha256"]:
            raise ValueError("Resume dataset inventory SHA mismatch")
        for name, digest in json.loads(inventory_path.read_text()).items():
            path = directory / name
            path.resolve().relative_to(directory.resolve())
            if not path.is_file() or sha256_file(path) != digest:
                raise ValueError(f"Resume dataset file SHA mismatch: {name}")
        if sha256_file(directory / "manifest.json") != checkpoint["manifest_sha256"]:
            raise ValueError("Resume manifest SHA mismatch")
        validate_checkpoint(directory)
        return str(directory)
    archive_path = base / checkpoint["archive"]
    target = (base / runtime["resume_dir"]).resolve()
    target.relative_to(base)
    if sha256_file(archive_path) != checkpoint["archive_sha256"]:
        raise ValueError("Resume archive SHA mismatch")
    if not target.exists():
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                path = Path(member.filename)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or (member.external_attr >> 16) & 0o170000 == 0o120000
                ):
                    raise ValueError("Unsafe resume archive member")
            archive.extractall(target)
    if sha256_file(target / "manifest.json") != checkpoint["manifest_sha256"]:
        raise ValueError("Resume manifest SHA mismatch")
    validate_checkpoint(target)
    return str(target)


def outcome_of(result):
    error = str(result.get("error_message") or "").lower()
    if result.get("resolved"):
        return "resolved"
    if "timeout" in error or "time budget" in error:
        return "timeout"
    if "tool call budget" in error or "turns budget" in error or "turn budget" in error:
        return "budget_exhausted"
    if "apply agent patch" in error:
        return "patch_application_error"
    if "edit_file" in error or "write_file" in error:
        return "editing_error"
    if "test_patch" in error or "evaluation error" in error or result.get("test_exit_code") == -1:
        return "environment_or_execution_error"
    if not result.get("agent_patch", "").strip():
        return "empty_patch"
    return "unresolved"


# %% [markdown]
# ## 5. Official harness, trace, JUnit, and timing helpers
# Use the official generation/editing/verification implementations. Copy JUnit
# files before sandbox cleanup; retain the official manager's class name because
# the pinned verifier checks it when deciding whether a missing XML is an error.
# Gold/test fields are removed before the agent runner and context receive a task.


# %%
def run_sync(function, *args, **kwargs):
    async def invoke():
        return await function(*args, **kwargs)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(invoke())
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(invoke())).result()


def inference_task(task):
    return dataclasses.replace(task, patch="", test_patch="", FAIL_TO_PASS=(), PASS_TO_PASS=())


def effective_evaluation(config):
    evaluation = dict(config["agent"]["evaluation"])
    if config["comparison"]["active_variant"] == "budget_control_local_edit":
        override = config["candidate"].get("evaluation", {})
        if set(override) - {"max_time_minutes"}:
            raise ValueError("Candidate may override only the per-task time limit")
        evaluation.update(override)
    return evaluation


def make_eval_config(config, models, adapters, agent_dir, directory):
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    from swegemma.config import EvalConfig, build_submission_limits

    root = Path(config["runtime"]["data_dir"])
    limits, constraints = build_submission_limits()
    return EvalConfig(
        tasks_path=root / "tasks.jsonl",
        snapshots_dir=root / "snapshots",
        results_dir=Path(directory),
        submission_dir=Path(agent_dir),
        models=models,
        sandbox="subprocess",
        wheels_dir=root / "wheels",
        graph_dir=str(root / "graphs"),
        embeddings_dir=str(root / "embeddings"),
        limits=limits,
        generation_constraints=constraints,
        adapter_manifest=adapters,
        context_cache_config=ContextCacheConfig(**config["runtime"]["context_cache"]),
        events_compaction_config=EventsCompactionConfig(**config["runtime"]["events_compaction"]),
        concurrency=1,
        display_mode="quiet",
        **config["agent"]["evaluation"],
    )


def make_variant_eval_config(config, models, adapters, agent_dir, directory):
    candidate_config = copy.deepcopy(config)
    candidate_config["agent"]["evaluation"] = effective_evaluation(config)
    return make_eval_config(candidate_config, models, adapters, agent_dir, directory)


def dependency_profile_settings(config):
    repair = config["runtime"]["evaluation_environment"]

    def package_name(requirement):
        return requirement.split("==")[0].split("[")[0].lower().replace("_", "-")

    profiles = {}
    for name, options in repair["dependency_profiles"].items():
        excluded = set(options.get("exclude_requirements", []))
        replacements = options.get("replace_requirements", {})
        requirements = [
            replacements.get(package_name(req), req)
            for req in repair["requirements"]
            if package_name(req) not in excluded
        ] + options.get("add_requirements", [])
        profiles[name] = {
            "requirements": requirements,
            "plugins": repair["plugins"] + options.get("add_plugins", []),
        }
    return profiles


def task_dependency_profile(config, task=None):
    repair = config["runtime"]["evaluation_environment"]
    if task is None:
        return "default"
    return repair["task_dependency_profiles"].get(
        task.instance_id, repair["repository_dependency_profiles"].get(task.repo, "default")
    )


def merge_pydantic_junit(reports, policy):
    """Keep actual passes from both environments, rejecting failures or unpaired skips."""
    if set(reports) != set(policy["profiles"]):
        raise ValueError("Both configured Pydantic environments are required")
    merged = ET.Element("testsuites")
    for profile in policy["profiles"]:
        root = ET.fromstring(reports[profile])
        suites = list(root.iter("testsuite"))
        if not suites:
            raise ValueError("Missing Pydantic test suite")
        cases = list(root.iter("testcase"))
        if not cases or not any(
            all(case.find(kind) is None for kind in ("failure", "error", "skipped"))
            for case in cases
        ):
            raise ValueError("No passing tests in a Pydantic environment")
        if any(
            case.find("failure") is not None or case.find("error") is not None for case in cases
        ):
            raise ValueError("A Pydantic environment has test failures or errors")
        for suite in suites:
            if int(suite.get("failures", "0")) or int(suite.get("errors", "0")):
                raise ValueError("A Pydantic suite reports failures or errors")
            retained = copy.deepcopy(suite)
            retained.set("environment", profile)
            merged.append(retained)
    passed = {
        (suite.get("environment"), case.get("classname"), case.get("name"))
        for suite in merged
        for case in suite.findall("testcase")
        if case.find("skipped") is None
    }
    for suite in merged:
        for case in list(suite.findall("testcase")):
            skip = case.find("skipped")
            if skip is None:
                continue
            node = case.get("classname", "").replace(".", "/") + ".py::" + case.get("name", "")
            if policy["conditional_skips"].get(node) != skip.get("message"):
                raise ValueError("Unexpected conditional skip in a Pydantic environment")
            if not any(
                profile != suite.get("environment")
                and classname == case.get("classname")
                and name == case.get("name")
                for profile, classname, name in passed
            ):
                raise ValueError(
                    "Skipped Pydantic test did not actually pass in the other environment"
                )
            suite.remove(case)
        for attribute, value in (
            ("tests", len(suite.findall("testcase"))),
            ("skipped", 0),
            ("failures", 0),
            ("errors", 0),
        ):
            suite.set(attribute, str(value))
    return ET.tostring(merged, encoding="unicode")


def repair_sandbox_certificate(config, task, workspace, directory):
    policy = config["runtime"]["evaluation_environment"]["certificate_repair"]
    if task is None or task.instance_id not in policy["task_ids"]:
        return
    target = Path(workspace) / policy["target"]
    if not target.exists():
        return
    original_sha = sha256_file(target)
    if original_sha == policy["replacement_sha256"]:
        return
    if original_sha != policy["original_sha256"]:
        raise ValueError("Public test client certificate differs from the pinned original")
    source = (
        Path(config["runtime"]["evaluation_environment"]["wheelhouse_dir"]) / policy["source_file"]
    )
    if sha256_file(source) != policy["replacement_sha256"]:
        raise ValueError("Replacement public client certificate changed")
    target.write_bytes(source.read_bytes())
    atomic_json(
        Path(directory) / "certificate_repair.json",
        {
            "target": policy["target"],
            "original_sha256": original_sha,
            "replacement_sha256": policy["replacement_sha256"],
        },
    )


def prepare_test_environment(config, output):
    """Install only audited test wheels in a separate, non-inheriting environment."""
    repair = config["runtime"]["evaluation_environment"]
    wheelhouse = Path(repair["wheelhouse_dir"])
    manifest_path = wheelhouse / "wheel_manifest.json"
    if sha256_file(manifest_path) != repair["wheel_manifest_sha256"]:
        raise ValueError("Evaluation wheel manifest changed")
    manifest = json.loads(manifest_path.read_text())
    if manifest["requirements"] != repair["requirements"]:
        raise ValueError("Evaluation requirements differ from the wheel manifest")
    for name, digest in manifest["sha256"].items():
        path = wheelhouse / name
        if sha256_file(path) != digest:
            raise ValueError(f"Evaluation wheel changed: {name}")
    # This path must be outside /tmp, whose paths the official manager translates.
    dependency_env = Path("/kaggle/working/budget_fit_test_dependencies")
    # The official image's interpreter has no working ensurepip. Host pip can
    # manage a pip-free target venv without inheriting the host's site-packages.
    global REPAIRED_SITES
    REPAIRED_SITES = {}
    proofs = {}
    plugin_proofs = {}
    for name, settings in dependency_profile_settings(config).items():
        if manifest["profiles"][name]["requirements"] != settings["requirements"]:
            raise ValueError(f"Dependency profile requirements changed: {name}")
        profile_env = dependency_env / name
        venv.create(profile_env, with_pip=False, system_site_packages=False, clear=True)
        interpreter = profile_env / "bin/python"
        wheels = [str(wheelhouse / file) for file in manifest["profiles"][name]["files"]]
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "--python",
                str(interpreter),
                "install",
                "--no-index",
                "--no-deps",
                *wheels,
            ],
            check=True,
        )
        REPAIRED_SITES[name] = next(profile_env.glob("lib/python*/site-packages"))
        proof = subprocess.run(
            [
                str(interpreter),
                "-c",
                "import json, importlib.metadata as m; "
                "print(json.dumps({d.metadata['Name']:d.version for d in m.distributions()}))",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        proofs[name] = json.loads(proof.stdout)
        plugins = [arg for plugin in settings["plugins"] for arg in ("-p", plugin)]
        check = subprocess.run(
            [str(interpreter), "-m", "pytest", "--version", *plugins],
            env=dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS=""),
            capture_output=True,
            text=True,
        )
        plugin_proofs[name] = {
            "exit_code": check.returncode,
            "stdout": check.stdout,
            "stderr": check.stderr,
        }
        if check.returncode:
            raise RuntimeError(f"Test plugin startup failed for {name}: {check.stderr[-3000:]}")
    atomic_json(
        Path(output) / "evaluation_environment.json",
        {
            "revision": repair["revision"],
            "wheel_manifest_sha256": repair["wheel_manifest_sha256"],
            "installed_versions": proofs,
            "system_site_packages": False,
            "source_search_order": ["workspace/src", "workspace", "isolated test dependencies"],
            "dependency_profiles": dependency_profile_settings(config),
            "conditional_skip": repair["conditional_skip"],
        },
    )
    atomic_json(
        Path(output) / "pytest_plugin_preflight.json",
        plugin_proofs,
    )
    install_conditional_skip_validation(config)


def conditional_skip_validation(
    original, xml_content, fail_to_pass, pass_to_pass, test_patch, policy
):
    """Permit one pinned, Python-inapplicable test while keeping other requirements strict."""
    strict = original(xml_content, fail_to_pass, pass_to_pass, test_patch)
    if strict[0] or hashlib.sha256(test_patch.encode()).hexdigest() != policy["test_patch_sha256"]:
        return strict
    minimum = tuple(int(part) for part in policy["minimum_python"].split("."))
    if sys.version_info[:2] < minimum:
        return strict
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError:
        return strict
    name = policy["node"].split("::")[-1]
    skipped = [tc for tc in root.findall(".//testcase") if tc.attrib.get("name") == name]
    if not skipped or any(
        tc.find("skipped") is None
        or tc.find("skipped").attrib.get("message") != policy["reason"]
        or tc.find("failure") is not None
        or tc.find("error") is not None
        for tc in skipped
    ):
        return strict
    from swegemma.harness.verification import _extract_test_functions_from_patch

    required = list(fail_to_pass) + list(pass_to_pass)
    if not required:
        required = _extract_test_functions_from_patch(test_patch)
    retained = tuple(req for req in required if req.split("::")[-1] != name)
    if len(retained) == len(required) or not retained:
        return strict
    # The official matcher accepts prefixes: the pinned skipped sibling would
    # otherwise also invalidate its passing test_traceback_finely_grained node.
    # Remove only the already validated inapplicable case from an in-memory copy.
    for suite in root.iter("testsuite"):
        removed = [tc for tc in list(suite) if tc in skipped]
        for tc in removed:
            suite.remove(tc)
        for attribute in ("tests", "skipped"):
            suite.set(attribute, str(int(suite.attrib.get(attribute, 0)) - len(removed)))
    return original(ET.tostring(root, encoding="unicode"), retained, (), "")


def install_conditional_skip_validation(config):
    import swegemma.harness.verification as verification

    original = getattr(
        verification._validate_junit_xml, "official_original", verification._validate_junit_xml
    )
    policy = config["runtime"]["evaluation_environment"]["conditional_skip"]

    def validate(xml_content, fail_to_pass=(), pass_to_pass=(), test_patch=""):
        return conditional_skip_validation(
            original, xml_content, fail_to_pass, pass_to_pass, test_patch, policy
        )

    validate.official_original = original
    verification._validate_junit_xml = validate


def evaluation_source_sha():
    return content_sha(
        {
            name: inspect.getsource(globals()[name])
            for name in (
                "install_offline_wheels",
                "dependency_profile_settings",
                "task_dependency_profile",
                "merge_pydantic_junit",
                "repair_sandbox_certificate",
                "prepare_test_environment",
                "conditional_skip_validation",
                "install_conditional_skip_validation",
                "make_eval_config",
                "make_recording_evaluator",
                "check_environment_one",
            )
        }
    )


def reuse_environment_audit(config, output, tasks):
    """Bind evaluation to the completed CPU audit; copy only answer-free outcomes."""
    repair = config["runtime"]["evaluation_environment"]
    if not repair["audit_dir"] or not repair["audit_sha256"]:
        raise RuntimeError("Complete and record the CPU environment audit before GPU generation")
    import swegemma.harness.verification as verification

    root = Path(repair["audit_dir"])
    cache_path = root / "audit_cache.json"
    if sha256_file(cache_path) != repair["audit_sha256"]:
        raise ValueError("CPU audit cache changed")
    cache = json.loads(cache_path.read_text())
    manifest = cache["manifest"]
    excluded = {"audit_dir", "audit_sha256"}
    audited_policy = {
        key: value for key, value in manifest["environment"].items() if key not in excluded
    }
    current_policy = {key: value for key, value in repair.items() if key not in excluded}
    if audited_policy != current_policy:
        raise ValueError("Evaluation environment differs from the CPU audit")
    ids = [task.instance_id for task in tasks]
    if (
        manifest["task_ids"] != ids
        or manifest["tasks_sha256"] != config["validation"]["tasks_sha256"]
    ):
        raise ValueError("CPU audit task set changed")
    if manifest["python"] != platform.python_version():
        raise ValueError("CPU audit Python version changed")
    repair_source = evaluation_source_sha()
    if manifest["repair_source_sha256"] != repair_source:
        raise ValueError("CPU audit repair implementation changed")
    if manifest["verification_source_sha256"] != sha256_file(inspect.getsourcefile(verification)):
        raise ValueError("Official verifier changed since CPU audit")
    if manifest["original_wheel_sha256"] != config["runtime"]["original_wheel_sha256"]:
        raise ValueError("Official wheel content changed since CPU audit")
    snapshots = hash_tree(Path(config["runtime"]["data_dir"]) / "snapshots")
    if snapshots != manifest["snapshots"]:
        raise ValueError("Task snapshots changed since CPU audit")
    if not cache["summary"]["execution_finished"] or len(cache["outcomes"]) != len(tasks):
        raise ValueError("CPU audit is incomplete")
    by_id = {row["instance_id"]: row for row in cache["outcomes"]}
    if set(by_id) != set(ids):
        raise ValueError("CPU audit contains missing or duplicate task outcomes")
    for task in tasks:
        for mode in ("gold", "empty"):
            result = by_id[task.instance_id][mode]
            if result["state"] != "finished":
                raise ValueError(f"CPU audit did not finish {task.instance_id} {mode}")
            if "agent_patch" in result or "test_output" in result:
                raise ValueError("Audit cache must not contain reference answers or scoring tests")
            directory = begin_attempt(output, task, mode, session="reused_cpu_audit")
            atomic_json(
                directory / "result.json",
                {
                    **result,
                    "instance_id": task.instance_id,
                    "repo": task.repo,
                    "reused_cpu_audit_sha256": repair["audit_sha256"],
                },
            )
    atomic_json(Path(output) / "reused_environment_audit.json", cache)
    return cache["summary"]


def make_recording_evaluator(eval_config, config=None, task=None):
    from swegemma.evaluate import Evaluator
    from swegemma.sandbox import SubprocessManager as OfficialSubprocessManager

    profile_name = task_dependency_profile(config, task) if config is not None else "default"

    class SubprocessManager(OfficialSubprocessManager):
        def environment_prefix(self, profile):
            settings = dependency_profile_settings(config)[profile]
            plugins = " ".join(f"-p {plugin}" for plugin in settings["plugins"])
            return (
                "export PYTHONPATH=/workspace/src:/workspace:"
                f"{shlex.quote(str(REPAIRED_SITES[profile]))}; "
                "export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1; "
                f"export PYTEST_ADDOPTS={shlex.quote(plugins)}; "
                "export PYTHONDONTWRITEBYTECODE=1; "
            )

        def record_imports(self, sandbox_id, profile, timeout):
            probe = (
                "import json, importlib, importlib.metadata as m, sys; "
                "from pathlib import Path; "
                "ws=Path.cwd(); packages=[n for n in ('requests','httpx','rich','fastapi') "
                "if (ws/n).is_dir() or (ws/'src'/n).is_dir()]; "
                "print(json.dumps({'python_executable':sys.executable, 'imports':"
                "{n:importlib.import_module(n).__spec__.origin for n in packages}, "
                "'dependencies':{d.metadata['Name']:d.version for d in m.distributions()}}))"
            )
            observed = super().exec(
                sandbox_id,
                self.environment_prefix(profile) + "python3 -c " + shlex.quote(probe),
                timeout=timeout,
            )
            evidence = {
                "exit_code": observed.exit_code,
                "dependency_profile": profile,
                "stdout": observed.stdout,
                "stderr": observed.stderr,
            }
            atomic_json(eval_config.results_dir / f"sandbox_imports_{profile}.json", evidence)
            if profile == profile_name:
                atomic_json(eval_config.results_dir / "sandbox_imports.json", evidence)

        def exec_pydantic_matrix(self, sandbox_id, command, policy, xml_name, timeout):
            reports, results = {}, []
            raw_dir = eval_config.results_dir / "junit_raw"
            raw_dir.mkdir(parents=True, exist_ok=True)
            xml_path = self._sandboxes[sandbox_id]["tmp"] / xml_name
            for profile in policy["profiles"]:
                xml_path.unlink(missing_ok=True)
                self.record_imports(sandbox_id, profile, timeout)
                result = super().exec(
                    sandbox_id, self.environment_prefix(profile) + command, timeout=timeout
                )
                results.append(result)
                if xml_path.exists():
                    reports[profile] = xml_path.read_text()
                    (raw_dir / f"{profile}_{xml_name}").write_bytes(xml_path.read_bytes())
            stdout = "\n".join(
                f"[{profile}]\n{result.stdout}"
                for profile, result in zip(policy["profiles"], results, strict=True)
            )
            stderr = "\n".join(result.stderr for result in results)
            failed = next((result for result in results if result.exit_code != 0), None)
            error = None
            if failed is None:
                try:
                    xml_path.write_text(merge_pydantic_junit(reports, policy))
                except (ValueError, ET.ParseError) as exception:
                    error = str(exception)
            atomic_json(
                eval_config.results_dir / "pydantic_matrix.json",
                {
                    "profiles": policy["profiles"],
                    "exit_codes": [result.exit_code for result in results],
                    "raw_junit_sha256": {p.name: sha256_file(p) for p in raw_dir.glob("*.xml")},
                    "merge_error": error,
                },
            )
            return dataclasses.replace(
                failed or results[0],
                status=failed.status if failed is not None else "error" if error else "ok",
                stdout=stdout,
                stderr=stderr + ("\n" + error if error else ""),
                exit_code=failed.exit_code if failed is not None else 1 if error else 0,
                duration_seconds=sum(result.duration_seconds for result in results),
            )

        def start(self):
            sandbox_id = super().start()
            if config is not None:
                paths = self._sandboxes[sandbox_id]
                interpreter = paths["venv"] / "bin/python3"
                # Agent commands often use the pytest executable. Avoid falling
                # back to a host shebang and reintroducing host packages/lexers.
                launcher = "#!/bin/sh\nexec " + shlex.quote(str(interpreter)) + ' -m pytest "$@"\n'
                for name in ("pytest", "py.test"):
                    path = paths["venv"] / "bin" / name
                    path.write_text(launcher)
                    path.chmod(0o755)
            return sandbox_id

        def exec(self, sandbox_id, command, *, timeout=None):
            if config is not None:
                if "REPAIRED_SITES" not in globals():
                    raise RuntimeError("Repaired test dependencies have not been prepared")
                repair_sandbox_certificate(
                    config, task, self._sandboxes[sandbox_id]["workspace"], eval_config.results_dir
                )
                # Applies to both agent tools and the fresh grading sandbox. The
                # original verifier also embeds no:anyio in generated pytest.ini.
                command = command.replace("-p no:anyio", "")
                policy = (
                    config["runtime"]["evaluation_environment"]
                    .get("pydantic_matrix_tasks", {})
                    .get(task.instance_id if task is not None else "")
                )
                xml_options = (
                    [
                        item.removeprefix("--junitxml=/tmp/")
                        for item in shlex.split(command)
                        if item.startswith("--junitxml=/tmp/_swegemma_junit_")
                        and item.endswith(".xml")
                    ]
                    if policy
                    and "-m pytest" in command
                    and "--junitxml=/tmp/_swegemma_junit_" in command
                    else []
                )
                if policy and "-m pytest" in command and len(xml_options) == 1:
                    if Path(xml_options[0]).name != xml_options[0]:
                        raise ValueError("Invalid Pydantic JUnit report path")
                    if (
                        hashlib.sha256(task.test_patch.encode()).hexdigest()
                        != policy["test_patch_sha256"]
                    ):
                        raise ValueError("Pydantic test specification changed")
                    return self.exec_pydantic_matrix(
                        sandbox_id, command, policy, xml_options[0], timeout
                    )
                if "-m pytest" in command and not getattr(self, "recorded_imports", False):
                    self.recorded_imports = True
                    self.record_imports(sandbox_id, profile_name, timeout)
                command = self.environment_prefix(profile_name) + command
            return super().exec(sandbox_id, command, timeout=timeout)

        def stop(self, sandbox_id):
            paths = self._sandboxes.get(sandbox_id)
            if paths:
                target = eval_config.results_dir / "junit"
                target.mkdir(parents=True, exist_ok=True)
                for path in paths["tmp"].glob("_swegemma_junit_*.xml"):
                    shutil.copy2(path, target / path.name)
            return super().stop(sandbox_id)

    class RecordingEvaluator(Evaluator):
        async def _run_agent_sandbox(self, task, *args, **kwargs):
            self.generation_started = time.perf_counter()
            try:
                from swegemma.harness.verification import save_trace_artifact

                generated = await super()._run_agent_sandbox(inference_task(task), *args, **kwargs)
                patch, error, trace = generated
                (eval_config.results_dir / "agent.patch").write_text(patch, encoding="utf-8")
                save_trace_artifact(trace, eval_config.results_dir, task.instance_id)
                atomic_json(
                    eval_config.results_dir / "generation.json",
                    {"agent_patch": patch, "error_message": error, "finished_at": utc_now()},
                )
                return generated
            finally:
                self.generation_finished = time.perf_counter()

    evaluator = RecordingEvaluator(eval_config)
    evaluator.sandbox = SubprocessManager(
        timeout_seconds=eval_config.harness.command_timeout_seconds,
        **({"system_site_packages": False} if config is not None else {}),
    )
    evaluator.docker = evaluator.sandbox
    return evaluator


def new_context(evaluator, task):
    from swegemma.context import SwegemmaContext

    safe_task = inference_task(task)
    return SwegemmaContext(
        docker_manager=evaluator.docker,
        container_id="",
        problem_statement=safe_task.problem_statement,
        hints_text=safe_task.hints_text,
        task=safe_task,
        repo=safe_task.repo,
        graph_dir=evaluator.config.graph_dir,
        embeddings_dir=evaluator.config.embeddings_dir,
        budget=evaluator.config.budget,
        harness=evaluator.config.harness,
    )


def save_task_result(directory, task, result, timing):
    directory = Path(directory)
    value = result.model_dump(mode="json", exclude={"trace"})
    value.update(
        instance_id=task.instance_id,
        repo=task.repo,
        state="finished",
        finished_at=utc_now(),
        timing=timing,
    )
    value["control_evidence"] = inspect_control_trace(directory, value.get("tool_calls"))
    atomic_json(directory / "control_evidence.json", value["control_evidence"])
    value["outcome"] = outcome_of(value)
    (directory / "agent.patch").write_text(value.get("agent_patch", ""), encoding="utf-8")
    (directory / "test_output.txt").write_text(value.get("test_output", ""), encoding="utf-8")
    value["agent_patch_sha256"] = sha256_file(directory / "agent.patch")
    value["junit_files"] = {
        path.name: sha256_file(path) for path in sorted((directory / "junit").glob("*.xml"))
    }
    value["evidence_sha256"] = {
        str(path.relative_to(directory)): sha256_file(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file() and path.name != "result.json"
    }
    atomic_json(directory / "result.json", value)
    return value


def save_exception(directory, task, exception, state="error"):
    (Path(directory) / "exception.txt").write_text(traceback.format_exc(), encoding="utf-8")
    partial = Path(directory) / "agent.patch"
    atomic_json(
        Path(directory) / "result.json",
        {
            "instance_id": task.instance_id,
            "repo": task.repo,
            "state": state,
            "resolved": False,
            "error_message": str(exception),
            "finished_at": utc_now(),
            "outcome": "environment_or_execution_error",
            "agent_patch": partial.read_text(encoding="utf-8") if partial.exists() else "",
        },
    )


def evaluate_one(config, task, models, adapters, agent_dir, directory, index, total):
    from swegemma.harness.container_setup import ContainerSetupError

    evaluation = make_variant_eval_config(config, models, adapters, agent_dir, directory)
    evaluator = make_comparison_evaluator(evaluation, config, task)
    context = new_context(evaluator, task)
    started = time.perf_counter()
    try:
        result = run_sync(
            evaluator.evaluate_task, task, task_index=index, total_tasks=total, context=context
        )
        finished = time.perf_counter()
        generation_start = getattr(evaluator, "generation_started", None)
        generation_end = getattr(evaluator, "generation_finished", None)
        setup_seconds = (
            context.agent_start_time - generation_start
            if context.agent_start_time is not None and generation_start is not None
            else None
        )
        return save_task_result(
            directory,
            task,
            result,
            {
                "task_total_seconds": finished - started,
                "model_inference_started": context.agent_start_time is not None,
                "sandbox_setup_seconds": setup_seconds,
                "agent_seconds": context.agent_elapsed_seconds,
                "generation_pipeline_seconds": generation_end - generation_start
                if generation_end is not None and generation_start is not None
                else None,
                "verification_seconds": finished - generation_end
                if generation_end is not None
                else None,
            },
        )
    except (ContainerSetupError, FileNotFoundError):
        # Preserve task-specific setup failures; the caller checks shared infrastructure.
        raise


def check_environment_one(config, task, mode, models, adapters, agent_dir, directory):
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.harness.verification import verify_task

    if mode not in config["runtime"]["environment_checks"]:
        raise ValueError(f"Unexpected environment check: {mode}")
    evaluation = make_eval_config(config, models, adapters, agent_dir, directory)
    evaluator = make_recording_evaluator(evaluation, config, task)
    snapshot, base, delta = resolve_task_snapshot_paths(
        evaluation.snapshots_dir, task.instance_id, task.repo
    )
    started = time.perf_counter()
    result = run_sync(
        verify_task,
        evaluator.docker,
        evaluation,
        task,
        snapshot,
        base_snapshot_path=base,
        patch_path=delta,
        agent_patch=task.patch if mode == "gold" else "",
        start_time=started,
    )
    return save_task_result(
        directory, task, result, {"verification_seconds": time.perf_counter() - started}
    )


def write_metrics(metrics_path, config, output, summary=None, error=None):
    path = Path(metrics_path)
    metrics = json.loads(path.read_text()) if path.exists() else {}
    # Preserve all user decisions and historical evidence/submissions.
    if metrics.get("status") not in {"usable", "completed", "deprecated", "discarded", "leak-risk"}:
        metrics["status"] = "failed" if error else "running"
    metrics["experiment"] = config["experiment"]["name"]
    metrics["metric"] = "resolution_rate"
    evidence = metrics.setdefault("evidence", {})
    development = evidence.setdefault("development_evaluation", {})
    development.update(
        {
            "evaluation_kind": "public_development_tasks",
            "updated_at": utc_now(),
            "manifest": "artifacts/manifest.json",
            "task_results": "artifacts/task_results.json",
            "error": error,
        }
    )
    if summary is not None:
        development["summary"] = summary
        development["primary_attempt"] = 1
        metrics["cv"] = summary["resolution_rate"]
    atomic_json(path, metrics)
    atomic_json(Path(output) / "metrics.json", metrics)


def stop_server_preserving_log(server, directory):
    # The pinned VllmServer.stop removes its live log. Keep an independent copy.
    live = Path(server.log_path)
    if live.is_file():
        shutil.copy2(live, Path(directory) / "vllm.log")
    server.stop()


# %% [markdown]
# ## 6. Fixed-operation skill packaging and comparison evidence
# Keep the control's four UTF-8 files unchanged. The candidate receives only
# submit_patch and the declared skill. Policy numbers are rendered from config.


# %%
def render_variant_files(config, base_dir=None):
    files = render_agent_files(config)
    if config["comparison"]["active_variant"] == "budget_fit":
        return files
    if config["comparison"]["active_variant"] != "budget_control_local_edit":
        raise ValueError("Unknown comparison variant")
    base = Path.cwd() if base_dir is None else Path(base_dir)
    candidate = config["candidate"]
    if candidate["tools"] != ["submit_patch"] or candidate["skills"] != ["skills/budget-control"]:
        raise ValueError("Candidate must expose only the fixed skill and submit_patch")
    files["agent.yaml"] = (
        f"name: {candidate['name']}\nmodel: {config['model']['name']}\n"
        "instruction: !include prompts/system.md\ntools:\n  - submit_patch\n"
        "skills:\n  - skills/budget-control\n"
        "generate_content_config: !include configs/sampling.yaml\n"
    )
    files["prompts/system.md"] = candidate["instruction"]
    evaluation = effective_evaluation(config)
    files["eval_config.yaml"] = "evaluation:\n" + "".join(
        f"  {key}: {evaluation[key]}\n"
        for key in ("timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns")
    )
    mapping = {
        "skill/SKILL.md": "skills/budget-control/SKILL.md",
        "skill/scripts/control.py": "skills/budget-control/scripts/control.py",
        "skill/assets/editor.py": "skills/budget-control/assets/editor.py",
    }
    for source, destination in mapping.items():
        path = base / source
        if sha256_file(path) != config["implementation_file_sha256"][source]:
            raise ValueError(f"Pinned skill source changed: {source}")
        files[destination] = path.read_text()
    files["skills/budget-control/assets/policy.json"] = (
        json.dumps(config["control"], sort_keys=True) + "\n"
    )
    return files


def common_contract(config):
    return {
        "tasks_sha256": config["validation"]["tasks_sha256"],
        "denominator": config["validation"]["denominator"],
        "model": config["model"],
        "sampling": config["agent"]["sampling"],
        "generation_limits": effective_evaluation(config),
        "verification_timeout_seconds": config["comparison"]["verification_timeout_seconds"],
        "evaluation_environment": config["runtime"]["evaluation_environment"],
        "repair_source_sha256": evaluation_source_sha(),
        "official_wheels": config["runtime"]["original_wheel_sha256"],
        "vllm": config["runtime"]["vllm"],
        "context_cache": config["runtime"]["context_cache"],
        "events_compaction": config["runtime"]["events_compaction"],
    }


def resolve_input_directory(configured, marker, input_root=Path("/kaggle/input")):
    root = Path(configured)
    if (root / marker).is_file():
        return root
    candidates = sorted({path.parent for path in Path(input_root).rglob(marker) if path.is_file()})
    if len(candidates) != 1:
        raise ValueError(f"Missing or ambiguous Kaggle input: {configured} ({marker})")
    return candidates[0]


def resolve_runtime_inputs(config, model_required=True, input_root=Path("/kaggle/input")):
    """Resolve deployment mount names; content SHA checks still run before use."""
    resolved = copy.deepcopy(config)
    runtime = resolved["runtime"]
    runtime["data_dir"] = str(
        resolve_input_directory(runtime["data_dir"], "tasks.jsonl", input_root)
    )
    marker = next(iter(runtime["official_wheels"]))
    runtime["wheelhouse_dir"] = str(
        resolve_input_directory(runtime["wheelhouse_dir"], marker, input_root)
    )
    repair = runtime["evaluation_environment"]
    repair["wheelhouse_dir"] = str(
        resolve_input_directory(repair["wheelhouse_dir"], "wheel_manifest.json", input_root)
    )
    if model_required:
        runtime["model_dir"] = str(
            resolve_input_directory(runtime["model_dir"], "config.json", input_root)
        )
    return resolved


def session_task_start_deadline(config):
    runtime = config["runtime"]
    quota_cap = runtime.get("session_budget_seconds")
    if quota_cap is None:
        return None
    if quota_cap <= 0:
        raise ValueError("Session quota cap must be positive")
    limit = min(runtime["notebook_time_limit_hours"] * 3600, quota_cap)
    deadline = limit - runtime["session_stop_margin_seconds"]
    if deadline <= 0:
        raise ValueError("Session cap cannot cover the output preservation margin")
    return deadline


def make_comparison_evaluator(eval_config, config, task):
    """Official generation at 240s; switch only phase-two verification to 300s."""
    evaluator = make_recording_evaluator(eval_config, config, task)
    generation_runner = evaluator._run_agent_sandbox

    async def generate(*args, **kwargs):
        generated = await generation_runner(*args, **kwargs)
        scoring_config = copy.deepcopy(config)
        scoring_config["agent"]["evaluation"]["timeout_seconds"] = config["comparison"][
            "verification_timeout_seconds"
        ]
        evaluator.config = make_variant_eval_config(
            scoring_config,
            eval_config.models,
            eval_config.adapter_manifest,
            eval_config.submission_dir,
            eval_config.results_dir,
        )
        return generated

    evaluator._run_agent_sandbox = generate
    return evaluator


def inspect_control_trace(directory, official_budgeted_calls=None):
    """Trace responses, all requests, and official budget debits are separate."""
    paths = sorted((Path(directory) / "traces").glob("trace_*.json"))
    events, calls, issues = {}, [], []
    pre_execution_errors = []
    budget_rejected_edits = 0

    def script_errors(value):
        if isinstance(value, str):
            try:
                return script_errors(json.loads(value))
            except (ValueError, TypeError):
                return []
        if isinstance(value, list):
            return [code for item in value for code in script_errors(item)]
        if isinstance(value, dict):
            code = value.get("error_code")
            if code in {
                "SKILL_NOT_FOUND",
                "SCRIPT_NOT_FOUND",
                "INVALID_ARGUMENTS",
                "UNSUPPORTED_SCRIPT_TYPE",
                "NO_CODE_EXECUTOR",
            }:
                return [code]
            return [code for item in value.values() for code in script_errors(item)]
        return []

    def budget_rejection(value):
        if isinstance(value, str):
            try:
                return budget_rejection(json.loads(value))
            except (ValueError, TypeError):
                return False
        if isinstance(value, list):
            return any(budget_rejection(item) for item in value)
        if isinstance(value, dict):
            if value.get("error_type") in {"BudgetExceeded", "TimeoutExceeded"}:
                return True
            if value.get("status") == "rejected" and value.get("error") == (
                "Reserve the final official operation for submit_patch"
            ):
                return True
            return any(budget_rejection(item) for item in value.values())
        return False

    def collect(value):
        if isinstance(value, str):
            try:
                collect(json.loads(value))
            except (ValueError, TypeError):
                pass
        elif isinstance(value, list):
            for item in value:
                collect(item)
        elif isinstance(value, dict):
            if isinstance(value.get("budget_control"), dict):
                response = value["budget_control"]
                number = response.get("operation")
                if isinstance(number, int):
                    if number in events and events[number] != response:
                        issues.append("Conflicting response for operation " + str(number))
                    events[number] = response
                elif response.get("status") == "fatal":
                    issues.append("Fatal controller response: " + str(response.get("error")))
            for key, item in value.items():
                if key != "budget_control":
                    collect(item)

    for path in paths:
        trace = json.loads(path.read_text())
        for step in trace.get("steps", []):
            step_calls = step.get("tool_calls", [])
            calls.extend(step_calls)
            observation = step.get("observation", {})
            if any(call.get("function_name") == "run_skill_script" for call in step_calls):
                pre_execution_errors.extend(script_errors(observation))
            if len(step_calls) == 1:
                call = step_calls[0]
                is_edit = call.get("function_name") in {"edit_file", "write_file"}
                arguments = call.get("arguments", {}).get("args", {})
                if isinstance(arguments, dict) and isinstance(arguments.get("request"), dict):
                    is_edit = arguments["request"].get("op") == "edit"
                elif isinstance(arguments, dict) and isinstance(arguments.get("request"), str):
                    try:
                        is_edit = json.loads(arguments["request"]).get("op") == "edit"
                    except (ValueError, AttributeError):
                        pass
                budget_rejected_edits += bool(is_edit and budget_rejection(observation))
            collect(observation)
    ordered = [events[k] for k in sorted(events)]
    script_requests = sum(call.get("function_name") == "run_skill_script" for call in calls)
    submit_requests = sum(call.get("function_name") == "submit_patch" for call in calls)
    internal = max(events, default=0)
    if sorted(events) != list(range(1, internal + 1)):
        issues.append("Missing internal operation responses")
    if official_budgeted_calls is not None and internal != official_budgeted_calls:
        issues.append("Internal operations differ from official budget count")
    if script_requests != internal + len(pre_execution_errors):
        issues.append("Script requests differ from controller operations plus pre-execution errors")
    final = ordered[-1].get("state", {}) if ordered else {}
    patch_path = Path(directory) / "agent.patch"
    patch_lines = patch_path.read_text().splitlines() if patch_path.exists() else []
    bypass_lines = [
        line
        for line in patch_lines
        if line.startswith("+")
        and not line.startswith("+++")
        and any(
            marker in line
            for marker in ("budget-control-state", "scripts/control.py", "_budget_editor")
        )
    ]
    return {
        "trace_sha256": {str(p.relative_to(directory)): sha256_file(p) for p in paths},
        "all_tool_requests": len(calls),
        "script_requests": script_requests,
        "submit_requests": submit_requests,
        "submit_is_officially_budgeted": False,
        "pre_execution_script_errors": dict(Counter(pre_execution_errors)),
        "official_budgeted_calls": official_budgeted_calls,
        "internal_operations": internal,
        "counting_differences": issues,
        "responses": ordered,
        "first_body_edit_operation": final.get("first_body_edit_operation"),
        "body_changed_at_last_operation": final.get("body_changed"),
        "rejected_edits": sum(
            event.get("status") == "rejected" and event.get("op") == "edit" for event in ordered
        ),
        "rejected_operations": sum(event.get("status") == "rejected" for event in ordered),
        "budget_rejected_edits": budget_rejected_edits,
        "potential_control_bypass_lines": bypass_lines,
        "control_established": bool(ordered) and not issues and not bypass_lines,
    }


def write_variant_metrics(metrics_path, config, output, summary=None, error=None):
    path = Path(metrics_path)
    metrics = json.loads(path.read_text()) if path.exists() else {}
    if metrics.get("status") not in {"usable", "completed", "deprecated", "discarded", "leak-risk"}:
        metrics["status"] = "failed" if error else "running"
    metrics["experiment"] = config["experiment"]["name"]
    metrics["metric"] = "resolution_rate"
    proof = evaluation_proof(metrics, config)
    relative = str(Path(output).relative_to(path.parent))
    proof.update(
        manifest=f"{relative}/manifest.json",
        task_results=f"{relative}/task_results.json",
        error=error,
        primary_attempt=1,
    )
    if summary is not None:
        proof["summary"] = summary
    atomic_json(path, metrics)
    atomic_json(Path(output) / "metrics.json", metrics)


def evaluation_proof(metrics, config):
    diagnostic = config["runtime"].get("raw_call_diagnostic", {})
    if diagnostic.get("enabled"):
        proof = (
            metrics.setdefault("evidence", {})
            .setdefault("diagnostics", {})
            .setdefault(diagnostic["id"], {})
        )
        proof.update(performance_result=False, task_ids=diagnostic["task_ids"])
        return proof
    evidence = metrics.setdefault("evidence", {})
    revision = config["comparison"].get("evidence_revision")
    if revision:
        evidence = evidence.setdefault("generation_revisions", {}).setdefault(revision, {})
    return (
        evidence.setdefault("development_evaluation", {})
        .setdefault("variants", {})
        .setdefault(config["comparison"]["active_variant"], {})
    )


def select_generation_tasks(config, tasks):
    diagnostic = config["runtime"].get("raw_call_diagnostic", {})
    if not diagnostic.get("enabled"):
        return tasks
    ids = diagnostic.get("task_ids")
    if (
        not isinstance(ids, list)
        or not ids
        or any(not isinstance(name, str) or not name for name in ids)
        or len(set(ids)) != len(ids)
        or config["runtime"]["resume_dir"] is not None
        or diagnostic.get("performance_result") is not False
    ):
        raise ValueError(
            "Diagnostic requires unique task IDs, fresh attempts and no performance claim"
        )
    selected = [task for task in tasks if task.instance_id in ids]
    if [task.instance_id for task in selected] != ids:
        raise ValueError("Diagnostic task is missing or duplicated")
    return selected


def configure_raw_capture(config, package_dir, session_dir):
    options = copy.deepcopy(config["runtime"]["vllm"])
    diagnostic = config["runtime"].get("raw_call_diagnostic", {})
    failure = config["runtime"].get("server_failure_capture", {})
    guard = failure.get("parser_progress_guard", {})
    if guard.get("enabled"):
        if not failure.get("enabled"):
            raise ValueError("Parser progress guard requires server failure capture")
        guard_path = Path(package_dir) / "parser_progress_guard.py"
        if not guard_path.is_file() or sha256_file(guard_path) != guard["source_sha256"]:
            raise ValueError("Parser progress guard source differs from configured SHA")
    if not diagnostic.get("enabled") and not failure.get("enabled"):
        return options
    plugin = Path(package_dir) / "raw_call_capture.py"
    if sha256_file(plugin) != diagnostic["capture_source_sha256"]:
        raise ValueError("Raw capture source differs from configured SHA")
    directory = Path(session_dir) / "raw_calls"
    directory.mkdir(parents=True, exist_ok=True)
    os.environ["EXP004_RAW_CAPTURE_DIR"] = str(directory.resolve())
    os.environ["EXP004_RAW_CAPTURE_SOURCE_SHA256"] = json.dumps(diagnostic["vllm_source_sha256"])
    if failure.get("enabled"):
        plugin = Path(package_dir) / "server_failure_capture.py"
        if sha256_file(plugin) != failure["plugin_sha256"]:
            raise ValueError("Server failure capture source differs from configured SHA")
        os.environ["EXP004_SERVER_CAPTURE_CONFIG"] = json.dumps(failure)
    else:
        os.environ.pop("EXP004_SERVER_CAPTURE_CONFIG", None)
    options.setdefault("extra_args", []).extend(["--tool-parser-plugin", str(plugin.resolve())])
    atomic_json(
        directory / "capture_config.json",
        {"raw_call_diagnostic": diagnostic, "server_failure_capture": failure},
    )
    return options


def verify_raw_capture_started(config, session_dir):
    diagnostic = config["runtime"].get("raw_call_diagnostic", {})
    failure = config["runtime"].get("server_failure_capture", {})
    if not diagnostic.get("enabled") and not failure.get("enabled"):
        return
    records = [
        json.loads(line)
        for path in (Path(session_dir) / "raw_calls").glob("capture-*.jsonl")
        for line in path.read_text().splitlines()
    ]
    if not any(
        row["event"] == "capture_installed"
        and row["capture_source_sha256"] == diagnostic["capture_source_sha256"]
        for row in records
    ):
        # vLLM logs plugin import exceptions instead of propagating them.
        raise RuntimeError("Raw capture plugin did not install; do not generate diagnostic")
    if failure.get("enabled") and not list(
        (Path(session_dir) / "raw_calls").glob("server-capture-*.json")
    ):
        raise RuntimeError("Server stack capture did not install")
    guard = failure.get("parser_progress_guard", {})
    if guard.get("enabled") and not any(
        row["event"] == "parser_progress_guard_installed"
        and row["guard_source_sha256"] == guard["source_sha256"]
        and row["parser_source_sha256"] == diagnostic["vllm_source_sha256"]["parser"]
        for row in records
    ):
        raise RuntimeError("Parser progress guard did not install")
    print("Raw capture plugin installed; engine/parser/response recording enabled", flush=True)
    if guard.get("enabled"):
        print("Parser progress guard installed; non-advancing arrays raise ValueError", flush=True)


def process_is_descendant(pid, root_pid):
    visited = set()
    while pid > 0 and pid not in visited:
        if pid == root_pid:
            return True
        visited.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
    return False


def capture_server_failure(server, settings, session_dir):
    directory = Path(session_dir)
    observations = []
    for path in (directory / "raw_calls").glob("server-capture-*.json"):
        marker = json.loads(path.read_text())
        pid = marker["pid"]
        row = {"pid": pid, "stack_requested": False}
        try:
            ticks = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[19]
            if ticks != marker["start_ticks"] or not process_is_descendant(pid, server.process.pid):
                raise ValueError("Recording PID no longer belongs to this model server")
            row["process_status"] = Path(f"/proc/{pid}/status").read_text()
            row["wait_channel"] = Path(f"/proc/{pid}/wchan").read_text()
            if marker["signal"] != settings["stack_signal"]:
                raise ValueError("Stack signal differs from registered handler")
            os.kill(pid, getattr(signal, marker["signal"]))
            row["stack_requested"] = True
        except (OSError, ValueError, IndexError) as error:
            row["capture_error"] = str(error)
        observations.append(row)
    if any(row["stack_requested"] for row in observations):
        time.sleep(settings["stack_flush_seconds"])
    try:
        gpu = subprocess.run(
            ["nvidia-smi"],
            capture_output=True,
            text=True,
            timeout=settings["gpu_snapshot_timeout_seconds"],
            check=False,
        )
        gpu_record = {"returncode": gpu.returncode, "stdout": gpu.stdout, "stderr": gpu.stderr}
    except (OSError, subprocess.TimeoutExpired) as error:
        gpu_record = {"error": str(error)}
    atomic_json(
        directory / "server_failure.json",
        {
            "observed_at": utc_now(),
            "process_returncode": server.process.poll(),
            "processes": observations,
            "gpu": gpu_record,
        },
    )


def recorded_server_health(server, config, session_dir):
    settings = config["runtime"].get("server_failure_capture", {})
    if not settings.get("enabled"):
        return server.is_healthy()
    import requests

    start = time.monotonic()
    observation = {"observed_at": utc_now(), "process_returncode": server.process.poll()}
    try:
        response = requests.get(server.health_url, timeout=settings["health_timeout_seconds"])
        observation["http_status"] = response.status_code
        healthy = response.status_code == 200
    except Exception as error:
        healthy = False
        observation.update(error_type=type(error).__name__, error=str(error))
    observation.update(healthy=healthy, elapsed_seconds=time.monotonic() - start)
    with (Path(session_dir) / "server_health.jsonl").open("a") as handle:
        handle.write(json.dumps(observation) + "\n")
    if not healthy:
        capture_server_failure(server, settings, session_dir)
    return healthy


def seal_server_capture(session_dir):
    directory = Path(session_dir) / "raw_calls"
    if directory.is_dir():
        atomic_json(
            Path(session_dir) / "raw_calls_sha256.json",
            {
                path.name: sha256_file(path)
                for path in sorted(directory.iterdir())
                if path.is_file()
            },
        )


def compiled_variant_evidence(root, config):
    if getattr(root, "sub_agents", []):
        raise ValueError("Additional agents are forbidden")
    tools = getattr(root, "tools", [])
    names = [
        getattr(tool, "name", getattr(tool, "__name__", type(tool).__name__)) for tool in tools
    ]
    if config["comparison"]["active_variant"] == "budget_control_local_edit":
        skillsets = [tool for tool in tools if "SkillToolset" in type(tool).__name__]
        if len(skillsets) != 1 or any(
            name not in {"submit_patch", "SkillToolset"} for name in names
        ):
            raise ValueError("Compiled candidate tools differ from fixed-operation contract")
    return {
        "name": root.name,
        "tools": names,
        "sampling": root.generate_content_config.model_dump(mode="json", exclude_none=True),
        "variant": config["comparison"]["active_variant"],
    }


# %% [markdown]
# ## 7. Setup and configuration
# The control notebook changes only NOTEBOOK_VARIANT. Each run retains all 129
# tasks in its summary; failed and interrupted first attempts are never replaced.

# %%
NOTEBOOK_VARIANT = "budget_control_local_edit"
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = resolve_runtime_inputs(yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text()))
    CONFIG["comparison"]["active_variant"] = NOTEBOOK_VARIANT
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full evaluation must run on Kaggle")
    CONFIG["runtime"]["resume_dir"] = restore_resume_archive(CONFIG, PACKAGE_DIR)
    DIAGNOSTIC = CONFIG["runtime"].get("raw_call_diagnostic", {})
    OUTPUT = PACKAGE_DIR / CONFIG["runtime"]["output_dir"] / NOTEBOOK_VARIANT
    if DIAGNOSTIC.get("enabled"):
        OUTPUT = PACKAGE_DIR / DIAGNOSTIC["output_dir"]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    METRICS_PATH = PACKAGE_DIR / "metrics.json"
    NOTEBOOK_STARTED = time.perf_counter()
    SESSION = utc_now().replace(":", "-")
    SESSION_DIR = OUTPUT / "sessions" / SESSION
    SESSION_DIR.mkdir(parents=True)
    print(
        json.dumps(
            {
                "experiment": CONFIG["experiment"]["name"],
                "lineage": CONFIG["lineage"],
                "variant": NOTEBOOK_VARIANT,
                "sampling": CONFIG["agent"]["sampling"],
                "generation_limits": effective_evaluation(CONFIG),
                "verification_timeout_seconds": CONFIG["comparison"][
                    "verification_timeout_seconds"
                ],
                "control_policy": CONFIG["control"],
            }
        ),
        flush=True,
    )

# %% [markdown]
# ## 8. Input checks, packaging, model server, and official compile
# The existing CPU audit proves the generation environment at its original limit;
# grading both variants uses the common repaired environment with a 300s command
# limit. Do not claim this changes the official hidden grading environment.

# %%
if __name__ == "__main__":
    SERVER = None
    try:
        GPUS = check_gpus(CONFIG)
        SESSION_LIMIT = CONFIG["runtime"]["notebook_time_limit_hours"]
        if not SESSION_LIMIT or SESSION_LIMIT <= 0:
            raise RuntimeError("Record verified Notebook time limit before generation")
        TASK_START_DEADLINE = session_task_start_deadline(CONFIG)
        VERSIONS = install_offline_wheels(CONFIG)
        prepare_test_environment(CONFIG, OUTPUT)
        ALL_TASKS = load_public_tasks(CONFIG)
        TASKS = select_generation_tasks(CONFIG, ALL_TASKS)
        AGENT_DIR, ZIP_PATH = package_agent(CONFIG, OUTPUT)
        DATA_ROOT = Path(CONFIG["runtime"]["data_dir"])
        CONTRACT_CONFIG = copy.deepcopy(CONFIG)
        CONTRACT_CONFIG["runtime"]["resume_dir"] = None
        CONTRACT_CONFIG["runtime"].pop("kaggle", None)
        CONTRACT_CONFIG["runtime"].pop("session_budget_seconds", None)
        CONTRACT = {
            "variant": NOTEBOOK_VARIANT,
            "common_contract": common_contract(CONFIG),
            "config_sha256": content_sha(CONTRACT_CONFIG),
            "source_sha256": sha256_file(
                PACKAGE_DIR
                / (
                    CONFIG["experiment"]["name"]
                    + ("_control.py" if NOTEBOOK_VARIANT == "budget_fit" else "_inference.py")
                )
            ),
            "tasks_sha256": sha256_file(DATA_ROOT / "tasks.jsonl"),
            "task_ids": [task.instance_id for task in TASKS],
            "diagnostic": DIAGNOSTIC if DIAGNOSTIC.get("enabled") else None,
            "parser_progress_guard": CONFIG["runtime"]
            .get("server_failure_capture", {})
            .get("parser_progress_guard"),
            "agent_file_sha256": {
                name: hashlib.sha256(text.encode()).hexdigest()
                for name, text in render_variant_files(CONFIG).items()
            },
            "gpus": GPUS,
            "python": platform.python_version(),
            "official_versions": VERSIONS,
            "installed_versions": {
                d.metadata["Name"]: d.version
                for d in importlib.metadata.distributions()
                if d.metadata["Name"]
            },
            "inputs": {
                name: hash_tree(DATA_ROOT / name)
                for name in ("snapshots", "graphs", "embeddings", "wheels")
            },
            "wheelhouse": hash_tree(CONFIG["runtime"]["wheelhouse_dir"]),
            "model": hash_tree(CONFIG["runtime"]["model_dir"]),
        }
        initialize_checkpoint(
            OUTPUT,
            CONTRACT,
            CONFIG["runtime"]["resume_dir"],
            CONFIG["runtime"].get("resume_checkpoint"),
        )
        if (
            CONFIG["runtime"]["resume_dir"] is None
            and not (OUTPUT / "reused_environment_audit.json").exists()
        ):
            reuse_environment_audit(CONFIG, OUTPUT, ALL_TASKS)
        seal_checkpoint(OUTPUT)
        atomic_json(
            SESSION_DIR / "runtime.json",
            {
                "started_at": utc_now(),
                "gpus": GPUS,
                "platform_notebook_limit_hours": SESSION_LIMIT,
                "session_budget_seconds": CONFIG["runtime"].get("session_budget_seconds"),
                "new_task_start_deadline_seconds": TASK_START_DEADLINE,
            },
        )
        import litellm
        from adk_submission import VllmConfig, VllmServer, compile_submission, discover_adapters
        from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
        from swegemma.models.discovery import validate_single_declared_model
        from swegemma.sandbox import AdkSandboxCodeExecutor

        litellm.drop_params = True
        DECLARED_MODEL = validate_single_declared_model(AGENT_DIR)
        ADAPTERS = discover_adapters(str(AGENT_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
        SERVER = VllmServer(
            VllmConfig(
                model=CONFIG["runtime"]["model_dir"],
                **configure_raw_capture(CONFIG, PACKAGE_DIR, SESSION_DIR),
            ),
            adapter_manifest=ADAPTERS,
        )
        SERVER.log_path = str(SESSION_DIR / "vllm-live.log")
        SERVER.start()
        verify_raw_capture_started(CONFIG, SESSION_DIR)
        MODELS = SERVER.create_model_registry(
            aliases=[DECLARED_MODEL, CONFIG["model"]["name"]],
            model_prefix="openai/",
            api_key="EMPTY",
        )
        COMPILE_CONFIG = make_variant_eval_config(
            CONFIG, MODELS, ADAPTERS, AGENT_DIR, OUTPUT / "compile"
        )
        COMPILE_EVALUATOR = make_recording_evaluator(COMPILE_CONFIG, CONFIG)
        COMPILE_CONTEXT = new_context(COMPILE_EVALUATOR, TASKS[0])
        COMPILED_AGENT = compile_submission(
            submission_dir=AGENT_DIR,
            tool_registry=COMPILE_CONTEXT.create_tools(),
            model_registry=MODELS,
            code_executor=AdkSandboxCodeExecutor(
                sandbox=COMPILE_EVALUATOR.sandbox,
                timeout_seconds=CONFIG["agent"]["evaluation"]["timeout_seconds"],
                budget_check_fn=COMPILE_CONTEXT.check_budget,
            ),
            script_timeout=CONFIG["agent"]["evaluation"]["timeout_seconds"],
            limits=COMPILE_CONFIG.limits,
            generation_constraints=COMPILE_CONFIG.generation_constraints,
            adapter_manifest=ADAPTERS,
        )
        atomic_json(
            OUTPUT / "official_compile.json",
            {
                "passed": True,
                "official_versions": VERSIONS,
                "compiled": compiled_variant_evidence(COMPILED_AGENT, CONFIG),
            },
        )
        write_variant_metrics(METRICS_PATH, CONFIG, OUTPUT)
    except BaseException as error:
        atomic_json(
            SESSION_DIR / "setup_error.json",
            {"error": str(error), "traceback": traceback.format_exc()},
        )
        write_variant_metrics(METRICS_PATH, CONFIG, OUTPUT, error=str(error))
        if SERVER is not None:
            stop_server_preserving_log(SERVER, SESSION_DIR)
        seal_server_capture(SESSION_DIR)
        raise

# %% [markdown]
# ## 9. Sequential generation, common verification, and checkpoint export
# A null session budget disables time-based early stopping in this notebook.
# Resume only from a manifest-checked variant directory.

# %%
if __name__ == "__main__":
    try:
        for INDEX, TASK in enumerate(TASKS, 1):
            EXISTING = primary_record(OUTPUT, TASK)
            if EXISTING["state"] != "unattempted":
                print(f"{TASK.instance_id}: retain first attempt {EXISTING['state']}", flush=True)
                continue
            if (
                TASK_START_DEADLINE is not None
                and time.perf_counter() - NOTEBOOK_STARTED >= TASK_START_DEADLINE
            ):
                atomic_json(
                    SESSION_DIR / "session_bound_stop.json",
                    {
                        "next_task": TASK.instance_id,
                        "reason": "No new task near the verified session bound",
                    },
                )
                break
            if not recorded_server_health(SERVER, CONFIG, SESSION_DIR):
                raise RuntimeError("Shared model server is unavailable")
            DIRECTORY = begin_attempt(OUTPUT, TASK, session=SESSION)
            seal_checkpoint(OUTPUT)
            print(f"[{INDEX}/{len(TASKS)}] {NOTEBOOK_VARIANT}: {TASK.instance_id}", flush=True)
            try:
                RESULT = evaluate_one(
                    CONFIG, TASK, MODELS, ADAPTERS, AGENT_DIR, DIRECTORY, INDEX, len(TASKS)
                )
                print(
                    json.dumps(
                        {
                            "instance_id": TASK.instance_id,
                            "resolved": RESULT["resolved"],
                            "timing": RESULT["timing"],
                            "control_evidence": {
                                key: value
                                for key, value in RESULT["control_evidence"].items()
                                if key != "responses"
                            },
                        }
                    ),
                    flush=True,
                )
            except Exception as error:
                save_exception(DIRECTORY, TASK, error)
                if any(
                    word in type(error).__name__.lower()
                    for word in ("submission", "model", "connection", "authentication")
                ):
                    raise
            except BaseException as error:
                save_exception(DIRECTORY, TASK, error, state="interrupted")
                raise
            finally:
                seal_checkpoint(OUTPUT)
                SUMMARY = aggregate_results(TASKS, OUTPUT)
                write_variant_metrics(METRICS_PATH, CONFIG, OUTPUT, SUMMARY)
    except BaseException as error:
        atomic_json(
            SESSION_DIR / "generation_error.json",
            {"error": str(error), "traceback": traceback.format_exc()},
        )
        write_variant_metrics(
            METRICS_PATH, CONFIG, OUTPUT, aggregate_results(TASKS, OUTPUT), error=str(error)
        )
        raise
    finally:
        stop_server_preserving_log(SERVER, SESSION_DIR)
        seal_server_capture(SESSION_DIR)

# %% [markdown]
# ## 10. Metrics, timing, and generated artifacts
# Comparison requires both complete first-attempt sets and matching manifests.
# The ZIPs are recorded per variant; no representative CV/LB or user decision is
# inferred from one partial run. This notebook performs no Kaggle submission.

# %%
if __name__ == "__main__":
    SUMMARY = aggregate_results(TASKS, OUTPUT)
    METRICS = json.loads(METRICS_PATH.read_text())
    PROOF = evaluation_proof(METRICS, CONFIG)
    PROOF.update(
        execution_finished=True,
        all_first_attempts_finished=SUMMARY["states"].get("finished", 0) == len(TASKS),
        notebook_runtime_seconds=time.perf_counter() - NOTEBOOK_STARTED,
        submission_sha=sha256_file(ZIP_PATH),
    )
    atomic_json(METRICS_PATH, METRICS)
    write_variant_metrics(METRICS_PATH, CONFIG, OUTPUT, SUMMARY)
    seal_checkpoint(OUTPUT)
    atomic_json(SESSION_DIR / "finished.json", {"finished_at": utc_now(), "summary": SUMMARY})
    if DIAGNOSTIC.get("enabled"):
        atomic_json(
            SESSION_DIR / "raw_calls_sha256.json",
            {
                path.name: sha256_file(path)
                for path in sorted((SESSION_DIR / "raw_calls").glob("*"))
                if path.is_file()
            },
        )
    print(json.dumps(SUMMARY, indent=2), flush=True)
