# %% [markdown]
# # exp006_budget_aware_official_tools: Budget-Aware V10 development evaluation
# Preserve the archived four-file agent. Run the official harness on all public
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
import math
import os
import platform
import shlex
import shutil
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

NOTEBOOK_STARTED = time.perf_counter()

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
        raise ValueError(
            "Agent files differ from archived Budget-Aware V10; contract change required"
        )
    return files


def package_agent(config, output):
    files = render_agent_files(config)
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
    directory = attempt_dir(output, task.instance_id, mode)
    directory.mkdir(parents=True, exist_ok=False)
    atomic_json(
        directory / "started.json",
        {
            "instance_id": task.instance_id,
            "repo": task.repo,
            "mode": mode,
            "attempt": 1,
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
    if directory.exists():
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
        paths = directory.rglob("*")
        for path in paths:
            if path.is_file() and not path.name.endswith(".tmp"):
                inventory[str(path.relative_to(root))] = sha256_file(path)
    for session in sorted((root / "sessions").glob("*")):
        for name in ("started.json", "finished.json"):
            path = session / name
            if path.is_file():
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
    for started in (root / "tasks").rglob("started.json"):
        row = json.loads(started.read_text())
        expected = attempt_dir(root, row["instance_id"], row["mode"])
        if started.parent != expected or row["attempt"] != 1:
            raise ValueError("Unexpected task identity or repeated attempt")
        generation = started.parent / "generation.json"
        if generation.exists():
            saved = json.loads(generation.read_text())
            patch = started.parent / "agent.patch"
            if patch.read_text() != saved["agent_patch"]:
                raise ValueError("Interrupted generation patch mismatch")
    return current


def seal_checkpoint(output):
    atomic_json(Path(output) / "checkpoint_sha256.json", checkpoint_inventory(output))


def initialize_checkpoint(output, contract, resume_dir=None):
    output = Path(output)
    if resume_dir:
        previous = Path(resume_dir)
        if previous.resolve() != output.resolve():
            if (output / "tasks").exists():
                raise ValueError("Cannot overlay resume input onto existing task evidence")
            old = json.loads((previous / "manifest.json").read_text())
            if old["contract"] != contract:
                raise ValueError(
                    "Resume task/config/source/package/model/runtime manifest mismatch"
                )
            validate_checkpoint(previous)
            shutil.copytree(previous / "tasks", output / "tasks")
            shutil.copy2(previous / "manifest.json", output / "manifest.json")
            shutil.copy2(
                previous / "reused_environment_audit.json", output / "reused_environment_audit.json"
            )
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
    timing_path = Path(directory) / "timing.json"
    timing = (
        json.loads(timing_path.read_text())
        if timing_path.exists()
        else read_generation_timing(directory)
    )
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
            "agent_patch_sha256": sha256_file(partial) if partial.exists() else None,
            "timing": timing,
            "tool_calls": timing.get("tool_calls"),
            "total_llm_calls": timing.get("total_llm_calls"),
            "evidence_sha256": {
                str(path.relative_to(directory)): sha256_file(path)
                for path in sorted(Path(directory).rglob("*"))
                if path.is_file() and path.name != "result.json" and not path.name.endswith(".tmp")
            },
        },
    )


def evaluate_one(config, task, models, adapters, agent_dir, directory, index, total):
    evaluation = make_eval_config(config, models, adapters, agent_dir, directory)
    evaluator = make_candidate_evaluator(evaluation, config, task)
    context = new_context(evaluator, task)
    started = time.perf_counter()
    try:
        result = run_sync(
            evaluator.evaluate_task, task, task_index=index, total_tasks=total, context=context
        )
        timing = read_generation_timing(directory)
        return save_task_result(directory, task, result, timing)
    finally:
        finished = time.perf_counter()
        timing = read_generation_timing(directory)
        end = getattr(evaluator, "generation_finished", None)
        timing.update(
            task_total_seconds=finished - started,
            verification_seconds=finished - end if end is not None else None,
            sandbox_setup_seconds=(
                context.agent_start_time - evaluator.generation_started
                if context.agent_start_time is not None and hasattr(evaluator, "generation_started")
                else None
            ),
            agent_seconds=context.agent_elapsed_seconds,
        )
        atomic_json(Path(directory) / "timing.json", timing)
        result_path = Path(directory) / "result.json"
        if result_path.exists():
            record = json.loads(result_path.read_text())
            record["timing"] = timing
            record.setdefault("evidence_sha256", {})["timing.json"] = sha256_file(
                Path(directory) / "timing.json"
            )
            atomic_json(result_path, record)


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
# ## Fixed reference, historical comparison, and aggregate generation time
# The audit functions above are unchanged from exp001. These wrappers record
# first-attempt evidence and change only the post-generation grading timeout.
# Historical outcomes never enter the agent's task or conversation.


# %%
def validate_fixed_inputs(config, package_dir):
    for name, digest in config["fixed_input_sha256"].items():
        if sha256_file(Path(package_dir) / name) != digest:
            raise ValueError(f"Fixed input changed: {name}")
    files = render_agent_files(config)
    for name, body in files.items():
        if (Path(package_dir) / "assets/reference" / name).read_bytes() != body.encode():
            raise ValueError(f"Archived reference differs from generated content: {name}")


def resolve_input_directory(configured, marker, input_root):
    root = Path(configured)
    if (root / marker).is_file():
        return root
    candidates = sorted({p.parent for p in Path(input_root).rglob(marker) if p.is_file()})
    if len(candidates) != 1:
        raise ValueError(f"Missing or ambiguous input: {configured} ({marker})")
    return candidates[0]


def resolve_runtime_inputs(config, input_root=Path("/kaggle/input")):
    resolved = copy.deepcopy(config)
    runtime = resolved["runtime"]
    for key, marker in (
        ("data_dir", "tasks.jsonl"),
        ("wheelhouse_dir", next(iter(runtime["official_wheels"]))),
        ("model_dir", "config.json"),
    ):
        runtime[key] = str(resolve_input_directory(runtime[key], marker, input_root))
    repair = runtime["evaluation_environment"]
    for key, marker in (
        ("wheelhouse_dir", "wheel_manifest.json"),
        ("audit_dir", "audit_cache.json"),
    ):
        repair[key] = str(resolve_input_directory(repair[key], marker, input_root))
    return resolved


def grading_config(config, evaluation):
    scoring = copy.deepcopy(config)
    scoring["agent"]["evaluation"]["timeout_seconds"] = config["comparison"][
        "verification_timeout_seconds"
    ]
    return make_eval_config(
        scoring,
        evaluation.models,
        evaluation.adapter_manifest,
        evaluation.submission_dir,
        evaluation.results_dir,
    )


def make_candidate_evaluator(eval_config, config, task):
    evaluator = make_recording_evaluator(eval_config, config, task)
    generate = evaluator._run_agent_sandbox

    async def recorded_generation(*args, **kwargs):
        returned = False
        try:
            generated = await generate(*args, **kwargs)
            returned = True
            return generated
        finally:
            start = getattr(evaluator, "generation_started", None)
            end = getattr(evaluator, "generation_finished", None)
            context = kwargs.get("context")
            atomic_json(
                eval_config.results_dir / "generation_timing.json",
                {
                    "generation_pipeline_seconds": end - start
                    if start is not None and end is not None
                    else None,
                    "generation_returned": returned,
                    "tool_calls": getattr(context, "tool_calls_used", None),
                    "total_llm_calls": getattr(context, "llm_calls_used", None),
                    "recorded_at": utc_now(),
                },
            )
            # The context and sandbox used by the official tools retain 240s.
            # Evaluator.evaluate_task reads self.config for its fresh grading sandbox.
            evaluator.config = grading_config(config, eval_config)

    evaluator._run_agent_sandbox = recorded_generation
    return evaluator


def read_generation_timing(directory):
    path = Path(directory) / "generation_timing.json"
    return (
        json.loads(path.read_text())
        if path.exists()
        else {
            "generation_pipeline_seconds": None,
            "generation_returned": False,
        }
    )


def validate_resumed_tasks(output, tasks):
    allowed = {task_key(task.instance_id): task for task in tasks}
    for directory in (Path(output) / "tasks").glob("*"):
        if directory.name not in allowed:
            raise ValueError("Checkpoint contains an unknown task")
        for mode in directory.iterdir():
            if mode.name not in {"agent", "gold", "empty"}:
                raise ValueError("Checkpoint contains an unknown execution mode")
            if {p.name for p in mode.iterdir()} - {"attempt_001"}:
                raise ValueError("Checkpoint contains repeated attempts")
            started = mode / "attempt_001/started.json"
            if not started.exists():
                raise ValueError("Checkpoint is missing its first-attempt start marker")
            row = json.loads(started.read_text())
            task = allowed[directory.name]
            if (
                row["instance_id"] != task.instance_id
                or row["repo"] != task.repo
                or row["mode"] != mode.name
            ):
                raise ValueError("Checkpoint start identity mismatch")


def can_recover_scoring(output, task):
    directory = attempt_dir(output, task.instance_id)
    record = primary_record(output, task)
    return record["state"] != "finished" and (directory / "generation.json").is_file()


def recover_scoring(config, task, models, adapters, agent_dir, output, session):
    """Grade an already saved first patch; never invoke generation on resume."""
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.harness.verification import verify_task

    directory = attempt_dir(output, task.instance_id)
    saved = json.loads((directory / "generation.json").read_text())
    patch = (directory / "agent.patch").read_text()
    if patch != saved["agent_patch"]:
        raise ValueError("Saved generation and patch differ")
    history = directory / "before_scoring_recovery.json"
    if not history.exists():
        atomic_json(history, primary_record(output, task))
    evaluation = grading_config(
        config, make_eval_config(config, models, adapters, agent_dir, directory)
    )
    evaluator = make_recording_evaluator(evaluation, config, task)
    snapshot, base, delta = resolve_task_snapshot_paths(
        evaluation.snapshots_dir, task.instance_id, task.repo
    )
    started = time.perf_counter()
    try:
        result = run_sync(
            verify_task,
            evaluator.docker,
            evaluation,
            task,
            snapshot,
            base_snapshot_path=base,
            patch_path=delta,
            agent_patch=patch,
            agent_error=saved.get("error_message"),
            start_time=started,
        )
        timing = read_generation_timing(directory)
        record = save_task_result(directory, task, result, timing)
        record["scoring_recovered_without_generation"] = True
        record["tool_calls"] = timing.get("tool_calls")
        record["total_llm_calls"] = timing.get("total_llm_calls")
        record["total_tokens"] = None  # Recovery has no new model response.
        atomic_json(directory / "result.json", record)
    finally:
        # Separate from original timing: charge repeated grading only to grading.
        recovery_dir = Path(output) / "sessions" / session / "rescoring"
        atomic_json(
            recovery_dir / f"{task_key(task.instance_id)}.json",
            {
                "instance_id": task.instance_id,
                "verification_seconds": time.perf_counter() - started,
                "agent_patch_sha256": sha256_file(directory / "agent.patch"),
            },
        )


def finite_seconds(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def save_session_timing(output, session, started, setup_seconds, closed=False):
    root = Path(output)
    generation = verification = 0.0
    missing = []
    for marker in (root / "tasks").glob("*/agent/attempt_001/started.json"):
        row = json.loads(marker.read_text())
        if row["session"] != session:
            continue
        timing_path = marker.parent / "timing.json"
        timing = (
            json.loads(timing_path.read_text())
            if timing_path.exists()
            else read_generation_timing(marker.parent)
        )
        for name in ("generation_pipeline_seconds", "verification_seconds"):
            if not finite_seconds(timing.get(name)):
                missing.append(f"{row['instance_id']}:{name}")
        if finite_seconds(timing.get("generation_pipeline_seconds")):
            generation += timing["generation_pipeline_seconds"]
        if finite_seconds(timing.get("verification_seconds")):
            verification += timing["verification_seconds"]
    for path in (root / "sessions" / session / "rescoring").glob("*.json"):
        seconds = json.loads(path.read_text())["verification_seconds"]
        if not finite_seconds(seconds):
            raise ValueError("Invalid recovery grading time")
        verification += seconds
    elapsed = time.perf_counter() - started
    if not finite_seconds(setup_seconds):
        missing.append("common_setup_seconds")
    overhead = max(0.0, elapsed - generation - verification)
    value = {
        "session": session,
        "observed_at": utc_now(),
        "closed": closed,
        "observed_notebook_seconds": elapsed,
        "common_setup_seconds": setup_seconds,
        "other_overhead_seconds": max(0.0, overhead - (setup_seconds or 0.0)),
        "generation_pipeline_seconds": generation,
        "verification_seconds": verification,
        "conservative_generation_seconds_observed": max(generation, elapsed - verification),
        "missing_timing": missing,
    }
    atomic_json(
        root / "sessions" / session / ("finished.json" if closed else "progress.json"), value
    )
    return value


def generation_time_summary(output, tasks, budget_seconds):
    missing, sessions, total = [], [], 0.0
    for directory in sorted((Path(output) / "sessions").glob("*")):
        if not directory.is_dir():
            continue
        path = directory / "finished.json"
        if not path.exists():
            missing.append(f"{directory.name}:session_not_closed")
            path = directory / "progress.json"
        if not path.exists():
            missing.append(f"{directory.name}:session_timing_missing")
            continue
        record = json.loads(path.read_text())
        seconds = record["conservative_generation_seconds_observed"]
        if not finite_seconds(seconds):
            raise ValueError("Invalid session generation time")
        total += seconds
        missing.extend(f"{directory.name}:{name}" for name in record["missing_timing"])
        sessions.append(record)
    session_names = {row["session"] for row in sessions}
    for task in tasks:
        directory = attempt_dir(output, task.instance_id)
        marker = directory / "started.json"
        if not marker.exists():
            missing.append(f"{task.instance_id}:unattempted")
            continue
        row = json.loads(marker.read_text())
        if row["session"] not in session_names:
            missing.append(f"{task.instance_id}:session_missing")
        if not finite_seconds(read_generation_timing(directory).get("generation_pipeline_seconds")):
            missing.append(f"{task.instance_id}:generation_timing_missing")
    if not sessions:
        missing.append("no_sessions")
    return {
        "sessions": sessions,
        "missing_timing": sorted(set(missing)),
        "observed_generation_seconds_lower_bound": total,
        "conservative_generation_seconds": total if not missing else None,
        "budget_seconds": budget_seconds,
        "within_budget": False if total > budget_seconds else None if missing else True,
    }


def validate_baseline_contract(config, package_dir, current=None):
    reference = json.loads((Path(package_dir) / config["comparison"]["paired_results"]).read_text())
    baseline = json.loads((Path(package_dir) / config["comparison"]["baseline"]).read_text())
    contract = baseline["contract"]
    rows = baseline["patches"]
    ids = [row["instance_id"] for row in rows]
    if (
        ids != contract["task_ids"]
        or len(ids) != config["validation"]["denominator"]
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("Historical task identities/order differ")
    if ids != [row["instance_id"] for row in reference["pairs"]]:
        raise ValueError("Historical comparison task order differs")
    for row, pair in zip(rows, reference["pairs"], strict=True):
        if (
            row["repo"] != pair["repo"]
            or row["resolved"] != pair["exp001_resolved"]
            or row["state"] != "finished"
        ):
            raise ValueError("Historical comparison outcome mismatch")
    if sum(row["resolved"] is True for row in rows) != config["comparison"]["baseline_resolved"]:
        raise ValueError("Historical baseline score changed; do not change the threshold silently")
    excluded = {"audit_dir", "audit_sha256", "wheelhouse_dir"}

    def policy(value):
        return {key: item for key, item in value.items() if key not in excluded}

    if policy(contract["environment"]) != policy(config["runtime"]["evaluation_environment"]):
        raise ValueError("Historical grading environment differs")
    if (
        contract["timeout_seconds"] != config["comparison"]["verification_timeout_seconds"]
        or contract["tasks_sha256"] != config["validation"]["tasks_sha256"]
    ):
        raise ValueError("Historical grading timeout or task SHA differs")
    if (
        contract["repair_source_sha256"] != evaluation_source_sha()
        or contract["original_wheel_sha256"] != config["runtime"]["original_wheel_sha256"]
    ):
        raise ValueError("Historical grading source or wheels differ")
    if current is not None:
        import swegemma.harness.verification as verification

        for key in ("task_ids", "tasks_sha256", "python", "official_versions"):
            if contract[key] != current[key]:
                raise ValueError(f"Historical grading contract mismatch: {key}")
        if contract["snapshots"] != current["inputs"]["snapshots"]:
            raise ValueError("Historical snapshots differ")
        if contract["verifier_sha256"] != sha256_file(inspect.getsourcefile(verification)):
            raise ValueError("Historical official verifier differs")
    return reference


def trace_diagnostics(directory):
    paths = sorted((Path(directory) / "traces").glob("trace_*.json"))
    if not paths:
        return {
            "trace_available": False,
            "first_edit_request": None,
            "argument_errors": None,
            "response_tokens": None,
        }
    calls, errors, completion_tokens = [], 0, []
    for path in paths:
        for step in json.loads(path.read_text()).get("steps", []):
            calls.extend(step.get("tool_calls", []))
            tokens = step.get("metrics", {}).get("completion_tokens")
            if isinstance(tokens, int) and tokens >= 0:
                completion_tokens.append(tokens)
            observation = json.dumps(step.get("observation", {})).lower()
            errors += any(
                word in observation
                for word in ("invalid argument", "validationerror", "jsondecodeerror")
            )
    edits = [
        i
        for i, call in enumerate(calls, 1)
        if call.get("function_name") in {"edit_file", "write_file"}
    ]
    return {
        "trace_available": True,
        "first_edit_request": edits[0] if edits else None,
        "argument_errors": errors,
        "trace_tool_requests": len(calls),
        "response_tokens": sum(completion_tokens) if completion_tokens else None,
    }


def development_summary(config, tasks, output, package_dir):
    summary = aggregate_results(tasks, output)
    reference = json.loads((Path(package_dir) / config["comparison"]["paired_results"]).read_text())
    if [task.instance_id for task in tasks] != [row["instance_id"] for row in reference["pairs"]]:
        raise ValueError("Candidate and historical task order differ")
    pairs = []
    for task, baseline in zip(tasks, reference["pairs"], strict=True):
        row = primary_record(output, task)
        if task.repo != baseline["repo"]:
            raise ValueError("Candidate and historical repository differ")
        pairs.append(
            {
                **baseline,
                "candidate_resolved": row["state"] == "finished" and row["resolved"] is True,
                "candidate_state": row["state"],
                "empty_patch": not row.get("agent_patch", "").strip(),
                "tool_calls": row.get("tool_calls"),
                "total_tokens": row.get("total_tokens"),
                "outcome": row.get("outcome", row["state"]),
                **trace_diagnostics(attempt_dir(output, task.instance_id)),
            }
        )

    def compare(rows, key):
        return {
            "denominator": len(rows),
            "baseline_resolved": sum(row[key] is True for row in rows),
            "candidate_resolved": sum(row["candidate_resolved"] for row in rows),
            "gained_ids": [
                row["instance_id"] for row in rows if row["candidate_resolved"] and not row[key]
            ],
            "lost_ids": [
                row["instance_id"] for row in rows if row[key] and not row["candidate_resolved"]
            ],
            "both_resolved": sum(row[key] and row["candidate_resolved"] for row in rows),
        }

    timing = generation_time_summary(
        output, tasks, config["comparison"]["generation_budget_seconds"]
    )
    complete = all(row["candidate_state"] != "unattempted" for row in pairs)
    infrastructure = any(
        row["candidate_state"] != "finished" or row["outcome"] == "environment_or_execution_error"
        for row in pairs
    )
    # Timing and execution failures are not evidence against prompt accuracy.
    eligible = complete and not infrastructure and not timing["missing_timing"]
    comparison = {
        "comparison_kind": "historical_generation_common_grading",
        "causal_improvement_claim_allowed": False,
        "generation_environment_difference": (
            "exp001 generated before repaired_v3; this candidate uses repaired_v3"
        ),
        "primary": compare(pairs, "exp001_resolved"),
        "auxiliary_exp004": compare(pairs, "exp004_resolved"),
        "by_repo": {
            repo: compare([row for row in pairs if row["repo"] == repo], "exp001_resolved")
            for repo in sorted({task.repo for task in tasks})
        },
        "pairs": pairs,
        "all_tasks_started": complete,
        "infrastructure_or_incomplete_scoring": infrastructure,
        "generation_time": timing,
        "initial_success_condition_met": (
            summary["resolved"] >= config["comparison"]["minimum_resolved"]
            and timing["within_budget"]
        )
        if eligible
        else None,
        "user_adoption_or_completion_decided": False,
    }
    atomic_json(Path(output) / "comparison.json", comparison)
    summary["comparison"] = {key: value for key, value in comparison.items() if key != "pairs"}
    atomic_json(Path(output) / "summary.json", summary)
    return summary


# %% [markdown]
# ## 6. Setup and configuration
# Run this notebook on Kaggle. Local full evaluation is intentionally unavailable.
# Resume sources must contain the previous artifacts directory, without filtering
# out failed/interrupted attempts. A new kernel version is recorded as a session.

# %%
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    validate_fixed_inputs(CONFIG, PACKAGE_DIR)
    CONFIG = resolve_runtime_inputs(CONFIG)
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full model evaluation must run on Kaggle")
    OUTPUT = PACKAGE_DIR / CONFIG["runtime"]["output_dir"]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    METRICS_PATH = PACKAGE_DIR / "metrics.json"
    SESSION = utc_now().replace(":", "-")
    SESSION_DIR = OUTPUT / "sessions" / SESSION
    SESSION_DIR.mkdir(parents=True)
    atomic_json(SESSION_DIR / "started.json", {"started_at": utc_now(), "session": SESSION})
    SETUP_SECONDS = None
    print(
        json.dumps(
            {
                "experiment": CONFIG["experiment"]["name"],
                "lineage": CONFIG["lineage"],
                "model": CONFIG["model"]["name"],
                "sampling": CONFIG["agent"]["sampling"],
                "limits": CONFIG["agent"]["evaluation"],
            }
        ),
        flush=True,
    )

# %% [markdown]
# ## 7. Input checks, packaging, server startup, and official compile
# The server configuration matches the official starter. No sampling seed,
# top_k, prompt changes, extra agent, or tool deletion is introduced.

# %%
if __name__ == "__main__":
    SERVER = None
    try:
        GPUS = check_gpus(CONFIG)
        RUNTIME_METRICS = json.loads(METRICS_PATH.read_text())
        # The package may contain historical kernel metadata. A new execution
        # must not inherit the previous version's worker status or run timings.
        KAGGLE_EVIDENCE = RUNTIME_METRICS.setdefault("evidence", {}).setdefault("kaggle", {})
        for FIELD in ("kernel_version", "worker_status", "notebook_runtime_seconds", "checked_at"):
            KAGGLE_EVIDENCE.pop(FIELD, None)
        RUNTIME_METRICS["evidence"]["development_evaluation"] = {
            "evaluation_environment_revision": CONFIG["runtime"]["evaluation_environment"][
                "revision"
            ],
            "source_sha256": sha256_file(
                PACKAGE_DIR / "exp006_budget_aware_official_tools_inference.py"
            ),
            "execution_finished": False,
        }
        RUNTIME_METRICS.setdefault("evidence", {}).setdefault("kaggle", {}).update(
            gpus=GPUS, resource="NvidiaL4", python_version=platform.python_version()
        )
        atomic_json(METRICS_PATH, RUNTIME_METRICS)
        print(f"Python {platform.python_version()}; checking pinned offline runtime", flush=True)
        SESSION_LIMIT = CONFIG["runtime"]["notebook_time_limit_hours"]
        if SESSION_LIMIT is None or SESSION_LIMIT <= 0:
            raise RuntimeError("Record the verified Notebook session limit before model evaluation")
        VERSIONS = install_offline_wheels(CONFIG)
        prepare_test_environment(CONFIG, OUTPUT)
        TASKS = load_public_tasks(CONFIG)
        AGENT_DIR, ZIP_PATH = package_agent(CONFIG, OUTPUT)
        # Convenience copy for Kaggle's submission.zip output; task data are never included.
        shutil.copy2(ZIP_PATH, PACKAGE_DIR / "submission.zip")
        DATA_ROOT = Path(CONFIG["runtime"]["data_dir"])
        CONTRACT_CONFIG = copy.deepcopy(CONFIG)
        CONTRACT_CONFIG["runtime"]["resume_dir"] = None
        CONTRACT_CONFIG["runtime"].pop("kaggle", None)
        CONTRACT = {
            "docker_image": CONFIG["runtime"]["kaggle"]["inference"]["docker_image"],
            "model_sources": CONFIG["runtime"]["kaggle"]["inference"]["model_sources"],
            "official_wheelhouse_version": CONFIG["runtime"]["official_wheelhouse_version"],
            "config_sha256": content_sha(CONTRACT_CONFIG),
            "source_sha256": sha256_file(
                PACKAGE_DIR / "exp006_budget_aware_official_tools_inference.py"
            ),
            "tasks_sha256": sha256_file(DATA_ROOT / "tasks.jsonl"),
            "task_ids": [task.instance_id for task in TASKS],
            "agent_file_sha256": CONFIG["reference"]["file_sha256"],
            "gpus": GPUS,
            "python": platform.python_version(),
            "official_versions": VERSIONS,
            "installed_versions": {
                distribution.metadata["Name"]: distribution.version
                for distribution in importlib.metadata.distributions()
                if distribution.metadata["Name"]
            },
            "inputs": {
                name: hash_tree(DATA_ROOT / name)
                for name in ("snapshots", "graphs", "embeddings", "wheels")
            },
            "wheelhouse": hash_tree(CONFIG["runtime"]["wheelhouse_dir"]),
            "model": hash_tree(CONFIG["runtime"]["model_dir"]),
        }
        validate_baseline_contract(CONFIG, PACKAGE_DIR, CONTRACT)
        initialize_checkpoint(OUTPUT, CONTRACT, CONFIG["runtime"]["resume_dir"])
        validate_resumed_tasks(OUTPUT, TASKS)
        if not (OUTPUT / "reused_environment_audit.json").exists():
            AUDIT_SUMMARY = reuse_environment_audit(CONFIG, OUTPUT, TASKS)
        seal_checkpoint(OUTPUT)
        atomic_json(
            SESSION_DIR / "runtime.json",
            {
                "started_at": utc_now(),
                "gpus": GPUS,
                "session_limit_hours": SESSION_LIMIT,
                "kernel_environment": {
                    name: os.environ.get(name)
                    for name in ("KAGGLE_KERNEL_RUN_TYPE", "KAGGLE_KERNEL_VERSION")
                },
            },
        )
        import litellm
        from adk_submission import VllmConfig, VllmServer, compile_submission, discover_adapters
        from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
        from swegemma.models.discovery import validate_single_declared_model

        litellm.drop_params = True
        DECLARED_MODEL = validate_single_declared_model(AGENT_DIR)
        ADAPTERS = discover_adapters(str(AGENT_DIR), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
        SERVER = VllmServer(
            VllmConfig(model=CONFIG["runtime"]["model_dir"], **CONFIG["runtime"]["vllm"]),
            adapter_manifest=ADAPTERS,
        )
        SERVER.log_path = str(SESSION_DIR / "vllm-live.log")
        SERVER.start()
        MODELS = SERVER.create_model_registry(
            aliases=[DECLARED_MODEL, CONFIG["model"]["name"]],
            model_prefix="openai/",
            api_key="EMPTY",
        )
        COMPILE_CONFIG = make_eval_config(CONFIG, MODELS, ADAPTERS, AGENT_DIR, OUTPUT / "compile")
        COMPILE_EVALUATOR = make_recording_evaluator(COMPILE_CONFIG, CONFIG)
        COMPILE_CONTEXT = new_context(COMPILE_EVALUATOR, TASKS[0])
        COMPILED_AGENT = compile_submission(
            submission_dir=AGENT_DIR,
            tool_registry=COMPILE_CONTEXT.create_tools(),
            model_registry=MODELS,
            limits=COMPILE_CONFIG.limits,
            generation_constraints=COMPILE_CONFIG.generation_constraints,
            adapter_manifest=ADAPTERS,
        )
        atomic_json(
            OUTPUT / "official_compile.json",
            {
                "passed": True,
                "checked_at": utc_now(),
                "official_versions": VERSIONS,
                "declared_model": DECLARED_MODEL,
                "generate_content_config": COMPILED_AGENT.generate_content_config.model_dump(
                    mode="json", exclude_none=True
                ),
                "reference_sampling": CONFIG["agent"]["sampling"],
                "thinking_support": (
                    "Declaration compiled; effective backend support "
                    "requires server/trace inspection"
                ),
            },
        )
        METRICS = json.loads(METRICS_PATH.read_text())
        METRICS.setdefault("evidence", {}).setdefault("kaggle", {}).update(
            gpus=GPUS, resource="NvidiaL4", internet_enabled=False
        )
        METRICS["evidence"].setdefault("artifacts", {}).update(
            submission_sha=sha256_file(ZIP_PATH),
            input_file_sha=CONTRACT["tasks_sha256"],
            model_shas=CONTRACT["model"]["files"],
        )
        atomic_json(METRICS_PATH, METRICS)
        write_metrics(METRICS_PATH, CONFIG, OUTPUT)
        SETUP_SECONDS = time.perf_counter() - NOTEBOOK_STARTED
        save_session_timing(OUTPUT, SESSION, NOTEBOOK_STARTED, SETUP_SECONDS)
        print("Official compile passed; starting full public development evaluation", flush=True)
    except BaseException as exception:
        atomic_json(
            SESSION_DIR / "setup_error.json",
            {"error": str(exception), "traceback": traceback.format_exc()},
        )
        write_metrics(METRICS_PATH, CONFIG, OUTPUT, error=str(exception))
        if SERVER is not None:
            stop_server_preserving_log(SERVER, SESSION_DIR)
        raise

# %% [markdown]
# ## 8. Sequential patch generation and verification
# Primary results always use attempt_001, including exceptions and interruptions.
# Each task's official log, session trace, patch, test output, and JUnit XML survive
# cleanup. Global setup failures stop the run; task-specific errors stay visible.

# %%
if __name__ == "__main__":
    try:
        for INDEX, TASK in enumerate(TASKS, start=1):
            EXISTING = primary_record(OUTPUT, TASK)
            if EXISTING["state"] != "unattempted":
                if can_recover_scoring(OUTPUT, TASK):
                    recover_scoring(CONFIG, TASK, MODELS, ADAPTERS, AGENT_DIR, OUTPUT, SESSION)
                    seal_checkpoint(OUTPUT)
                print(
                    f"[{INDEX}/{len(TASKS)}] {TASK.instance_id}: "
                    f"retain first attempt ({EXISTING['state']})",
                    flush=True,
                )
                continue
            if not SERVER.is_healthy():
                raise RuntimeError("Shared inference server is unavailable; stop generation")
            DIRECTORY = begin_attempt(OUTPUT, TASK, session=SESSION)
            seal_checkpoint(OUTPUT)
            print(f"[{INDEX}/{len(TASKS)}] {TASK.instance_id} ({TASK.repo})", flush=True)
            try:
                RESULT = evaluate_one(
                    CONFIG, TASK, MODELS, ADAPTERS, AGENT_DIR, DIRECTORY, INDEX, len(TASKS)
                )
                print(
                    json.dumps(
                        {
                            "instance_id": TASK.instance_id,
                            "resolved": RESULT["resolved"],
                            "outcome": RESULT["outcome"],
                            "tool_calls": RESULT.get("tool_calls"),
                            "timing": RESULT["timing"],
                        }
                    ),
                    flush=True,
                )
            except Exception as exception:
                save_exception(DIRECTORY, TASK, exception)
                # Compile and model infrastructure failures invalidate the shared run.
                if any(
                    word in type(exception).__name__.lower()
                    for word in ("submission", "model", "connection", "authentication")
                ):
                    raise
            except BaseException as exception:
                save_exception(DIRECTORY, TASK, exception, state="interrupted")
                raise
            finally:
                seal_checkpoint(OUTPUT)
                save_session_timing(OUTPUT, SESSION, NOTEBOOK_STARTED, SETUP_SECONDS)
                SUMMARY = development_summary(CONFIG, TASKS, OUTPUT, PACKAGE_DIR)
                write_metrics(METRICS_PATH, CONFIG, OUTPUT, SUMMARY)
    except BaseException as exception:
        atomic_json(
            SESSION_DIR / "generation_error.json",
            {"error": str(exception), "traceback": traceback.format_exc()},
        )
        save_session_timing(OUTPUT, SESSION, NOTEBOOK_STARTED, SETUP_SECONDS)
        write_metrics(
            METRICS_PATH,
            CONFIG,
            OUTPUT,
            development_summary(CONFIG, TASKS, OUTPUT, PACKAGE_DIR),
            error=str(exception),
        )
        stop_server_preserving_log(SERVER, SESSION_DIR)
        raise

# %% [markdown]
# ## 9. Stop the model server and retain the CPU environment audit
# Gold and empty patches were evaluated on CPU before generation. Their validated
# outcomes were copied at setup; no reference patch is evaluated on this GPU run.

# %%
if __name__ == "__main__":
    stop_server_preserving_log(SERVER, SESSION_DIR)

# %% [markdown]
# ## 10. Metrics and generated artifacts
# A successful execution does not set the user's adoption/completion status.
# Partial resolution_rate values keep all 129 tasks in the denominator. Inspect
# gold/empty results, JUnit, errors, traces, and missing tasks before deciding.

# %%
if __name__ == "__main__":
    import pandas as pd

    RECORDS = [primary_record(OUTPUT, TASK) for TASK in TASKS]
    PREDICTIONS = pd.DataFrame(
        [
            {"id": TASK.instance_id, "prediction": RECORD.get("agent_patch", "")}
            for TASK, RECORD in zip(TASKS, RECORDS, strict=True)
        ]
    )
    PREDICTIONS.to_parquet(OUTPUT / "development_predictions.parquet", index=False)
    save_session_timing(OUTPUT, SESSION, NOTEBOOK_STARTED, SETUP_SECONDS, closed=True)
    SUMMARY = development_summary(CONFIG, TASKS, OUTPUT, PACKAGE_DIR)
    METRICS = json.loads(METRICS_PATH.read_text())
    METRICS["evidence"]["development_evaluation"]["observed_notebook_seconds"] = (
        time.perf_counter() - NOTEBOOK_STARTED
    )
    METRICS["evidence"]["development_evaluation"]["execution_finished"] = True
    METRICS["evidence"]["development_evaluation"]["all_first_attempts_finished"] = SUMMARY[
        "states"
    ].get("finished", 0) == len(TASKS)
    METRICS["evidence"]["artifacts"]["test_prediction_content_sha"] = content_sha(
        PREDICTIONS.to_dict(orient="records")
    )
    atomic_json(METRICS_PATH, METRICS)
    write_metrics(METRICS_PATH, CONFIG, OUTPUT, SUMMARY)
    seal_checkpoint(OUTPUT)
    print(json.dumps(SUMMARY, indent=2), flush=True)
    print(
        f"Evidence: {OUTPUT}; agent ZIP: {ZIP_PATH}; adoption/completion awaits user review",
        flush=True,
    )
