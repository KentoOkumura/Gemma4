# %% [markdown]
# # exp005_external_rebench_edit_sft: paired task resolution evaluation
# Parent generation and repaired grading; verified saved base and partitioned adapter evaluation.


# %% [markdown]
# ## Contents
# 1. Imports
# 2. Parent packaging and offline runtime
# 3. Parent task, checkpoint, grading and trace helpers
# 4. External environment and adapter helpers
# 5. Setup and contract checks
# 6. Start serving and verify adapter
# 7. Generate and grade every public and confirmation task
# 8. Paired readout and repeats


# %% [markdown]
# ## 1. Imports


# %%
from __future__ import annotations

import asyncio
import concurrent.futures
import copy
import dataclasses
import glob
import gzip
import hashlib
import importlib.metadata
import inspect
import json
import lzma
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import urllib.request
import venv
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from unittest.mock import patch

import yaml

# %% [markdown]
# ## 2. Parent packaging and offline runtime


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


# %% [markdown]
# ## 3. Parent task, checkpoint, grading and trace helpers
# These definitions are extracted unchanged from the pinned parent source.


# %%


def utc_now():
    return datetime.now(UTC).isoformat()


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

    evaluation = make_eval_config(config, models, adapters, agent_dir, directory)
    evaluator = make_recording_evaluator(evaluation, config, task)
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


def stop_server_preserving_log(server, directory):
    """The pinned server deletes its live log, even when it is an output file."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    live = Path(server.log_path)
    # The temporary directory also handles equal paths, symlinks and hardlinks.
    with tempfile.TemporaryDirectory(prefix="vllm-log-", dir=directory) as staging:
        saved = Path(staging) / "vllm.log"
        copied = False
        try:
            handle = getattr(server, "_log_file_handle", None)
            if handle is not None and not handle.closed:
                handle.flush()
            if live.is_file():
                shutil.copy2(live, saved)
                copied = True
        finally:
            try:
                server.stop()
            finally:
                if copied:
                    saved.replace(directory / "vllm.log")


# %% [markdown]
# ## 4. External environment and adapter helpers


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


class EvaluationWindowExpired(RuntimeError):
    pass


def check_evaluation_window(config, started, external=False):
    limit = min(
        config["runtime"]["notebook_time_limit_hours"] * 3600,
        config["runtime"].get("gpu_session_limit_seconds", float("inf")),
    )
    reserve = (
        config["agent"]["evaluation"]["max_time_minutes"] * 60
        + config["agent"]["evaluation"]["timeout_seconds"]
        + config["training"]["deadline_margin_minutes"] * 60
    )
    if external:
        reserve += config["external_data"]["install_timeout_seconds"]
        reserve += config["external_data"]["test_timeout_seconds"]
    if time.monotonic() - started >= limit - reserve:
        raise EvaluationWindowExpired("Save partial evaluation before the session deadline")


def comparison_files(root):
    root = Path(root)
    files = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or path.name in {"comparison_sha256.json", "vllm.log"}:
            continue
        if (
            "workspace" in relative.parts
            or "agent_base" in relative.parts
            or "agent_adapter" in relative.parts
        ):
            continue
        with path.open("rb") as stream:
            files[str(relative)] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def seal_comparison(root):
    target = Path(root) / "comparison_sha256.json"
    target.write_text(json.dumps(comparison_files(root), sort_keys=True))


def initialize_comparison(root, contract, resume_dir):
    root = Path(root)
    previous = Path(resume_dir) if resume_dir else root
    manifest = previous / "comparison_manifest.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != contract:
            raise ValueError("comparison_resume_contract_mismatch")
        receipt = previous / "comparison_sha256.json"
        if not receipt.exists() or json.loads(receipt.read_text()) != comparison_files(previous):
            raise ValueError("comparison_resume_content_mismatch")
        if previous.resolve() != root.resolve():
            if any(root.iterdir()):
                raise ValueError("comparison_resume_destination_not_empty")
            shutil.copytree(previous, root, dirs_exist_ok=True)
    elif resume_dir:
        raise ValueError("comparison_resume_manifest_missing")
    else:
        (root / "comparison_manifest.json").write_text(json.dumps(contract, sort_keys=True))


def package_variant(config, output, variant, base_packager):
    agent_dir, archive = base_packager(config, output)
    if variant == "base":
        return agent_dir, archive
    if variant != "adapter":
        raise ValueError("unknown_variant")
    source = Path(config["comparison"]["adapter_dir"])
    manifest = json.loads((source / "adapter_manifest.json").read_text())
    if not manifest["epoch_complete"] or not manifest["reload_verified"]:
        raise ValueError("incomplete_or_unverified_adapter")
    for name, expected in manifest["files"].items():
        if name not in {"adapter_config.json", "adapter_model.safetensors"}:
            raise ValueError("unexpected_adapter_file")
        path = source / name
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError("adapter_content_mismatch")
    adapter_config = json.loads((source / "adapter_config.json").read_text())
    if adapter_config["r"] != config["training"]["rank"]:
        raise ValueError("adapter_rank_mismatch")
    destination = agent_dir / "adapters" / config["comparison"]["adapter_name"]
    destination.mkdir(parents=True)
    for name in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copy2(source / name, destination / name)
    path = agent_dir / "agent.yaml"
    with path.open("a") as stream:
        stream.write("adapter: " + config["comparison"]["adapter_name"] + "\n")
    # The inference notebook evaluates this directory, not the base-only ZIP.
    archive.unlink()
    return agent_dir, None


def external_runner(environment):
    """Use the official agent runner unchanged, replacing environment setup only."""
    import swegemma.harness.agent_runner as official

    async def existing_start(manager):
        if manager is not environment.manager:
            raise ValueError("external_sandbox_manager_mismatch")
        return environment.sandbox_id

    async def keep_alive(*args, **kwargs):
        return None

    def already_prepared(*args, **kwargs):
        return None

    replacements = {"sandbox_start": existing_start, "sandbox_stop": keep_alive}
    for name in (
        "setup_container_wheels",
        "extract_snapshot",
        "install_editable_package",
        "install_test_dependencies",
        "setup_workspace_test_config",
        "setup_baseline_commit",
    ):
        replacements[name] = already_prepared
    code = inspect.getsource(official.run_agent_sandbox)

    async def run_prepared(*args, **kwargs):
        # Evaluation is sequential; only environment hooks are temporarily replaced.
        with patch.multiple(official, **replacements):
            return await official.run_agent_sandbox(*args, **kwargs)

    return run_prepared, hashlib.sha256(code.encode()).hexdigest()


def probability_check(base_url, base_name, adapter_name, tolerance):
    """Serving diagnostic only; generation in the actual comparison stays unchanged."""
    import urllib.request

    results = []
    for name in (base_name, adapter_name):
        payload = {
            "model": name,
            "messages": [
                {
                    "role": "user",
                    "content": "Fix this expression: value = items[0] if len(items) else None",
                }
            ],
            "max_tokens": 1,
            "temperature": 0,
            "logprobs": True,
            "top_logprobs": 20,
        }
        request = urllib.request.Request(
            base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.load(response)
        probabilities = result["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        results.append({item["token"]: item["logprob"] for item in probabilities})
    shared = set(results[0]) & set(results[1])
    if not shared or max(abs(results[0][key] - results[1][key]) for key in shared) <= tolerance:
        raise RuntimeError("Adapter did not change the fixed-input output probabilities")
    return {"base": results[0], "adapter": results[1], "verified": True}


def comparison_decision(public, external, repeat_index, config):
    if not public["execution_complete"] or not external["execution_complete"]:
        return {"action": "finish_missing_evaluations", "supported": None}
    first = public["improved"] - public["regressed"]
    second = external["improved"] - external["regressed"]
    ambiguous = abs(first) <= config["comparison"]["repeat_max_public_delta"] or (
        (first > 0) != (second > 0) or (first < 0) != (second < 0)
    )
    if ambiguous and repeat_index < config["comparison"]["maximum_repeats"]:
        return {"action": "repeat_both_conditions_all_tasks", "supported": None}
    return {
        "action": "present_evidence_for_user_judgment",
        "supported": first > 0 and second > 0,
        "repeat_variation_requires_review": ambiguous,
    }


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


def paired_readout(base, adapter, expected_ids):
    """A missing/error record stays in the denominator and blocks a success claim."""
    expected = set(expected_ids)
    if len(expected) != len(expected_ids):
        raise ValueError("duplicate_expected_id")
    for records in (base, adapter):
        if len({row["instance_id"] for row in records}) != len(records):
            raise ValueError("duplicate_result_id")
        if {row["instance_id"] for row in records} - expected:
            raise ValueError("unexpected_result_id")
    left, right = ({r["instance_id"]: r for r in records} for records in (base, adapter))
    changes, missing, errors = Counter(), [], []
    for task_id in expected_ids:
        if task_id not in left or task_id not in right:
            missing.append(task_id)
        a, b = left.get(task_id, {}), right.get(task_id, {})
        if any(row.get("state") in {"unattempted", "interrupted", "error"} for row in (a, b)):
            errors.append(task_id)
        changes[(bool(a.get("resolved")), bool(b.get("resolved")))] += 1
    return {
        "denominator": len(expected_ids),
        "base_resolved": sum(bool(row.get("resolved")) for row in base),
        "adapter_resolved": sum(bool(row.get("resolved")) for row in adapter),
        "improved": changes[False, True],
        "regressed": changes[True, False],
        "both_solved": changes[True, True],
        "both_failed": changes[False, False],
        "missing_ids": missing,
        "execution_error_ids": errors,
        "execution_complete": not missing and not errors,
    }


# %%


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


# %%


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


def attach_verified_repair_inputs(config):
    """Append verified repairs after old receipts without replacing immutable inputs."""
    settings = config["external_data"]
    roots, selected = [], set()
    for entry in settings.get("verified_environment_repairs", []):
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
            settings["dependency_metadata_transport"]["input_root"], entry["manifest_sha256"], plan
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
                    checked_repair_file(root, name, receipt["files"][name])
                    inventory_files.add(name)
        view = Path(settings["dependency_source_cache_dir"]) / (
            "verified_repairs/" + entry["manifest_sha256"]
        )
        if view.exists():
            raise ValueError("Repair input view must be fresh")
        view.mkdir(parents=True)
        for name in manifest["files"]:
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
                checked_repair_file(view, name, manifest["files"][name])
            else:
                place_dependency_input(root / name, view / name, name)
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


def verified_dependency_roots(config):
    roots = []
    for value in config["external_data"].get("dependency_dirs", []):
        root = dependency_part_root(config, value)
        manifest = json.loads((root / "input_manifest.json").read_text())
        if (
            manifest["revision"] != config["external_data"]["revision"]
            or manifest["preparation_source_sha256"]
            != config["external_data"]["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Dependency output was produced by a different contract")
        for name, expected in manifest["files"].items():
            if file_sha(root / name) != expected:
                raise ValueError("Dependency output hash mismatch: " + name)
        view = Path(config["external_data"]["dependency_source_cache_dir"]) / (
            "dependency_views/" + hashlib.sha256(str(root).encode()).hexdigest()
        )
        view.mkdir(parents=True, exist_ok=True)
        for name in manifest["files"]:
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("Unsafe dependency manifest path")
            place_dependency_input(root / name, view / name, name)
        save_json(view / "input_manifest.json", manifest)
        roots.append(view)
    config["external_data"]["dependency_dirs"] = [str(root) for root in roots]
    return roots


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


def pinned_comparison_input(policy, manifest_name, verification):
    roots = {
        Path(value).resolve()
        for value in policy["input_dirs"]
        if (Path(value) / manifest_name).is_file()
    }
    matched = [
        root
        for root in sorted(roots)
        if verification.sha(root / manifest_name) == policy["manifest_sha256"]
    ]
    if len(matched) != 1:
        raise ValueError("comparison_input_manifest_missing_or_ambiguous")
    root = matched[0]
    document = json.loads((root / manifest_name).read_text())
    verification.note(
        "comparison_input_manifest_verified",
        force=True,
        kernel=policy["kernel"],
        version=policy["version"],
        manifest_sha256=policy["manifest_sha256"],
    )
    return root, document


def resolve_comparison_inputs(config, verification):
    policy = config["comparison"]
    adapter, adapter_manifest = pinned_comparison_input(
        policy["adapter_input"], "adapter_manifest.json", verification
    )
    expected = policy["adapter_input"]
    if (
        adapter_manifest.get("epoch_complete") is not True
        or adapter_manifest.get("reload_verified") is not True
        or adapter_manifest["training"]["optimizer_steps"] != expected["optimizer_steps"]
        or adapter_manifest["training"]["epoch"] != 1.0
        or adapter_manifest["contract_sha256"] != expected["contract_sha256"]
        or set(adapter_manifest["files"]) != {"adapter_model.safetensors", "adapter_config.json"}
    ):
        raise ValueError("comparison_adapter_incomplete_or_wrong_contract")
    # Check before model serving or starting either condition. package_variant
    # also verifies the copied adapter when preparing the adapter agent.
    for name, sha in adapter_manifest["files"].items():
        verification.check(adapter / name, sha)
    corpus, corpus_manifest = pinned_comparison_input(
        policy["corpus_input"], "input_manifest.json", verification
    )
    expected_count = policy["corpus_input"]["expected_issues"]
    if (
        corpus_manifest.get("execution_finished") is not True
        or corpus_manifest["processed_issues"] != expected_count
        or corpus_manifest["expected_issues"] != expected_count
        or corpus_manifest["revision"] != config["external_data"]["revision"]
    ):
        raise ValueError("comparison_corpus_incomplete_or_wrong_revision")
    # The pinned corpus manifest already binds the independently verified
    # assembly. Only this metadata file is consumed by comparison.
    verification.check(
        corpus / "eligible_tasks.json", corpus_manifest["files"]["eligible_tasks.json"]
    )
    eligible = json.loads((corpus / "eligible_tasks.json").read_text())
    if len({row["instance_id"] for row in eligible}) != len(eligible):
        raise ValueError("comparison_duplicate_eligible_task")
    confirm = [row for row in eligible if row["split"] == "confirm"]
    if len(confirm) != policy["expected_confirmation_tasks"]:
        raise ValueError("comparison_confirmation_denominator_changed")
    confirm_repos = {row["repo"] for row in confirm}
    train_repos = {row["repo"] for row in eligible if row["split"] in {"train", "dev"}}
    if confirm_repos & train_repos:
        raise ValueError("comparison_confirmation_repository_overlap")
    verification.note(
        "comparison_inputs_verified",
        force=True,
        adapter_steps=expected["optimizer_steps"],
        confirmation_tasks=len(confirm),
    )
    return adapter, corpus, corpus_manifest, confirm


def comparison_model_files(root, verification):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("comparison_model_directory_missing")
    verification.note("comparison_model_verification_start", force=True, directory=str(root))
    result = {
        str(path.relative_to(root)): verification.sha(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }
    if not result:
        raise ValueError("comparison_model_directory_empty")
    verification.note("comparison_model_verification_complete", force=True, files=len(result))
    return result


def finalize_comparison(server, directory):
    """Seal new results even if stopping the serving process raises."""
    try:
        stop_server_preserving_log(server, directory)
    finally:
        seal_comparison(directory)


def comparison_readout(base, adapter, expected_ids):
    """Do not report unattempted tasks as model failures or paired regressions."""
    result = paired_readout(base, adapter, expected_ids)
    complete_states = {"completed", "finished"}
    records = {
        "base": {row["instance_id"]: row for row in base},
        "adapter": {row["instance_id"]: row for row in adapter},
    }
    result["completed_tasks"] = {
        variant: sum(row.get("state") in complete_states for row in rows.values())
        for variant, rows in records.items()
    }
    result["unattempted_ids_by_variant"] = {
        variant: [
            issue
            for issue in expected_ids
            if issue not in rows or rows[issue].get("state") == "unattempted"
        ]
        for variant, rows in records.items()
    }
    result["missing_ids"] = [
        issue
        for issue in expected_ids
        if any(issue in missing for missing in result["unattempted_ids_by_variant"].values())
    ]
    result["execution_error_ids"] = [
        issue
        for issue in expected_ids
        if any(
            rows.get(issue, {}).get("state") in {"error", "interrupted"}
            for rows in records.values()
        )
    ]
    result["execution_complete"] = all(
        rows.get(issue, {}).get("state") in complete_states
        for rows in records.values()
        for issue in expected_ids
    )
    for variant, count in result["completed_tasks"].items():
        if count == 0:
            result[variant + "_resolved"] = None
    if not result["execution_complete"]:
        for key in ("improved", "regressed", "both_solved", "both_failed"):
            result[key] = None
    return result


def comparison_safe_file(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("unsafe_comparison_path")
    path = Path(root) / relative
    if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("comparison_path_escape")
    return path


def comparison_file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def comparison_saved_records(root, contract):
    records = {}
    seen = set()
    for path in sorted(Path(root).glob("repeat_*/**/result.json")):
        relative = path.relative_to(root)
        parts = relative.parts
        if len(parts) != 7 or parts[0] != "repeat_01" or parts[4] not in {"agent", "external"}:
            raise ValueError("unexpected_comparison_result_path")
        if parts[1] not in {"base", "adapter"} or parts[5] != "attempt_001":
            raise ValueError("unexpected_comparison_attempt")
        value = json.loads(path.read_text())
        expected = contract["public_ids" if parts[4] == "agent" else "confirm_ids"]
        identity = (parts[1], parts[4], value["instance_id"])
        if identity in seen or value["instance_id"] not in expected:
            raise ValueError("unexpected_or_duplicate_comparison_result")
        if value["state"] not in {"finished", "completed"}:
            raise ValueError("unfinished_comparison_result")
        if not (path.parent / "started.json").is_file():
            raise ValueError("comparison_result_start_missing")
        seen.add(identity)
        group = parts[1] + "/" + ("public" if parts[4] == "agent" else "external")
        records.setdefault(group, []).append(value["instance_id"])
    starts = list(Path(root).glob("repeat_*/**/started.json"))
    if len(starts) != len(seen):
        raise ValueError("interrupted_comparison_attempt")
    return {key: sorted(value) for key, value in records.items()}


def comparison_contract_migration(previous, current, policy):
    if previous["source_sha256"] != policy["previous_source_sha256"]:
        raise ValueError("unexpected_previous_comparison_source")
    if current["source_sha256"] != policy["resumed_source_sha256"]:
        raise ValueError("unexpected_resumed_comparison_source")
    comparable = copy.deepcopy(current)
    comparable["source_sha256"] = previous["source_sha256"]
    comparable["config"]["comparison"].pop("resume_input", None)
    notebooks = comparable["config"]["experiment"]["notebooks"]
    old_notebooks = previous["config"]["experiment"]["notebooks"]
    if notebooks != old_notebooks:
        if notebooks != [*old_notebooks, policy["preservation_kind"]]:
            raise ValueError("unexpected_comparison_notebooks")
        comparable["config"]["experiment"]["notebooks"] = old_notebooks
    if comparable != previous:
        raise ValueError("comparison_scientific_contract_changed")


def initialize_preserved_comparison(output, current, policy, verification):
    candidates = {
        Path(name).resolve()
        for name in policy["input_dirs"]
        if (Path(name) / "verification.json").is_file()
    }
    matches = [
        root
        for root in sorted(candidates)
        if verification.sha(root / "verification.json") == policy["verification_sha256"]
    ]
    if len(matches) != 1:
        raise ValueError("comparison_preservation_missing_or_ambiguous")
    root = matches[0]
    receipt = json.loads((root / "verification.json").read_text())
    if not receipt["all_files_verified"] or receipt["source_version"] != policy["source_version"]:
        raise ValueError("comparison_preservation_not_verified")
    if receipt["source_kernel"] != policy["source_kernel"]:
        raise ValueError("comparison_preservation_wrong_source")
    verification.check(root / "preservation_manifest.json", receipt["manifest_sha256"])
    files = json.loads((root / "preservation_manifest.json").read_text())["files"]
    for index, (name, expected) in enumerate(sorted(files.items()), 1):
        path = comparison_safe_file(root, name)
        if not path.is_file() or path.stat().st_size != expected["bytes"]:
            raise ValueError("comparison_preservation_size_mismatch")
        verification.check(path, expected["sha256"])
        if index % 100 == 0 or index == len(files):
            verification.note(
                "comparison_resume_files_verified", force=True, files=index, total_files=len(files)
            )
    previous_root = root / "comparison"
    previous = json.loads((previous_root / "comparison_manifest.json").read_text())
    if (
        comparison_file_digest(previous_root / "comparison_manifest.json")
        != policy["previous_manifest_sha256"]
    ):
        raise ValueError("comparison_previous_manifest_mismatch")
    comparison_contract_migration(previous, current, policy)
    actual = comparison_files(previous_root)
    if actual != json.loads((previous_root / "comparison_sha256.json").read_text()):
        raise ValueError("comparison_preservation_inventory_mismatch")
    records = comparison_saved_records(previous_root, previous)
    if (
        records != receipt["records"]
        or {k: len(v) for k, v in records.items()} != policy["expected_records"]
    ):
        raise ValueError("comparison_preserved_record_count_mismatch")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("comparison_resume_destination_not_empty")
    for name, expected in actual.items():
        destination = comparison_safe_file(output, name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(previous_root / name, destination)
        if comparison_file_digest(destination) != expected:
            raise ValueError("comparison_resume_copy_mismatch")
    inherited = {
        name: digest
        for name, digest in actual.items()
        if name.startswith("repeat_") and name.endswith("/result.json")
    }
    (output / "comparison_manifest.json").write_text(json.dumps(current, sort_keys=True))
    (output / "resume_lineage.json").write_text(
        json.dumps(
            dict(
                previous_contract=previous,
                preservation=receipt,
                migration=policy,
                inherited_result_sha256=inherited,
            ),
            sort_keys=True,
        )
    )
    seal_comparison(output)
    verification.note(
        "comparison_resumed",
        force=True,
        inherited_results=len(inherited),
        expected_remaining=policy["remaining_tasks"],
        inherited_counts={k: len(v) for k, v in records.items()},
    )
    return records


# %%
def comparison_partitions(public_ids, confirm_ids, count):
    if not isinstance(count, int) or count < 1 or count > min(len(public_ids), len(confirm_ids)):
        raise ValueError("invalid_comparison_partition_count")
    if len(set(public_ids + confirm_ids)) != len(public_ids + confirm_ids):
        raise ValueError("duplicate_comparison_task")
    result = [dict(index=i, public_ids=[], confirm_ids=[]) for i in range(count)]
    for key, ids in (("public_ids", public_ids), ("confirm_ids", confirm_ids)):
        start = 0
        for i, row in enumerate(result):
            size = len(ids) // count + (i < len(ids) % count)
            row[key] = ids[start : start + size]
            start += size
    return result


def baseline_comparison_contract(contract):
    """Remove only declared training/adapter changes and operational input bindings."""
    cfg = copy.deepcopy(contract["config"])
    cfg.pop("training", None)
    cfg["experiment"].pop("notebooks", None)
    runtime = cfg["runtime"]
    for key in ("kaggle", "gpu_session_limit_seconds", "training_resume_input"):
        runtime.pop(key, None)
    runtime["resume_dir"] = None
    if runtime.get("official_wheel_preservation", {}).get("manifest_sha256"):
        runtime["official_override_wheels"] = {}
    for key in ("adapter_input", "corpus_input", "corpus_dir", "resume_input", "saved_base"):
        cfg["comparison"].pop(key, None)
    return dict(
        config=cfg,
        public_ids=contract["public_ids"],
        confirm_ids=contract["confirm_ids"],
        model_files=contract["model_files"],
        parent_source=contract["parent_source"],
        external_inputs=contract["external_inputs"],
        corpus_membership={
            key: contract["corpus"]["files"][key]
            for key in ("eligible_tasks.json", "split_manifest.json")
        },
    )


def load_saved_baseline(package, contract, verification):
    policy = contract["config"]["comparison"]["saved_base"]
    path = Path(package) / policy["bundle_path"]
    verification.check(path, policy["bundle_sha256"])
    with gzip.open(path, "rb") as stream:
        raw = stream.read(policy["maximum_uncompressed_bytes"] + 1)
    if len(raw) > policy["maximum_uncompressed_bytes"]:
        raise ValueError("baseline_bundle_too_large")
    bundle = json.loads(raw)
    for key in ("manifest", "checksums"):
        if hashlib.sha256(bundle[key].encode()).hexdigest() != policy[key + "_sha256"]:
            raise ValueError("baseline_manifest_mismatch")
    previous = json.loads(bundle["manifest"])
    checksums = json.loads(bundle["checksums"])
    if previous["source_sha256"] != policy["previous_source_sha256"]:
        raise ValueError("baseline_source_mismatch")
    if baseline_comparison_contract(previous) != baseline_comparison_contract(contract):
        raise ValueError("baseline_scientific_contract_changed")
    records = {"public": {}, "external": {}}
    for name, text in bundle["results"].items():
        parts = PurePosixPath(name).parts
        if (
            len(parts) != 7
            or parts[:3] != ("repeat_01", "base", "tasks")
            or parts[4] not in {"agent", "external"}
            or parts[5:] != ("attempt_001", "result.json")
            or ".." in parts
        ):
            raise ValueError("invalid_baseline_result_path")
        if hashlib.sha256(text.encode()).hexdigest() != checksums.get(name):
            raise ValueError("baseline_result_hash_mismatch")
        row = json.loads(text)
        group = "public" if parts[4] == "agent" else "external"
        expected = contract["public_ids" if group == "public" else "confirm_ids"]
        issue = row["instance_id"]
        expected_directory = hashlib.sha256(issue.encode()).hexdigest()[:24]
        if issue in records[group] or issue not in expected or parts[3] != expected_directory:
            raise ValueError("baseline_result_identity_mismatch")
        if row["state"] not in {"finished", "completed"} or type(row["resolved"]) is not bool:
            raise ValueError("unfinished_baseline_result")
        records[group][issue] = row
    if set(records["public"]) != set(contract["public_ids"]) or set(records["external"]) != set(
        contract["confirm_ids"]
    ):
        raise ValueError("baseline_task_coverage_mismatch")
    verification.note(
        "saved_baseline_verified",
        force=True,
        public=len(records["public"]),
        external=len(records["external"]),
        source_version=policy["source_version"],
        manifest_sha256=policy["manifest_sha256"],
    )
    return records, bundle


def select_adapter_partition(package, contract):
    policy = contract["config"]["comparison"]["saved_base"]
    selected = json.loads((Path(package) / policy["partition_file"]).read_text())
    partitions = comparison_partitions(
        contract["public_ids"], contract["confirm_ids"], policy["partition_count"]
    )
    index = selected.get("index")
    if type(index) is not int or index < 0 or index >= len(partitions):
        raise ValueError("invalid_comparison_partition_index")
    if selected != partitions[index]:
        raise ValueError("comparison_partition_membership_mismatch")
    return selected


def save_baseline_partition(output, selected, bundle, policy):
    output = Path(output)
    inherited = {}
    for name, text in bundle["results"].items():
        parts = PurePosixPath(name).parts
        ids = selected["public_ids" if parts[4] == "agent" else "confirm_ids"]
        if json.loads(text)["instance_id"] not in ids:
            continue
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text)
        inherited[name] = hashlib.sha256(destination.read_bytes()).hexdigest()
    proof = dict(
        source_kernel=policy["source_kernel"],
        source_version=policy["source_version"],
        manifest_sha256=policy["manifest_sha256"],
        checksums_sha256=policy["checksums_sha256"],
        inherited_result_sha256=inherited,
        partition=selected,
        verification_scope="All 167 baseline result JSONs; large traces remain in source output",
    )
    (output / "baseline_reuse.json").write_text(json.dumps(proof, sort_keys=True))
    return proof


def comparison_task_progress(variant, group, task, index, total, record=None, directory=None):
    event = dict(
        stage="comparison_task_finished" if record is not None else "comparison_task_started",
        variant=variant,
        group=group,
        instance_id=task.instance_id,
        index=index,
        total=total,
    )
    if record is not None:
        event.update(state=record["state"], resolved=record.get("resolved", False))
        if directory is not None and (Path(directory) / "result.json").is_file():
            event["result_sha256"] = hashlib.sha256(
                (Path(directory) / "result.json").read_bytes()
            ).hexdigest()
    print(json.dumps(event), flush=True)


# %% [markdown]
# ## 5. Setup and contract checks


# %%
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full paired evaluation must run on Kaggle")
    GPUS = check_gpus(CONFIG)
    EVALUATION_STARTED = time.monotonic()
    print(json.dumps({"stage": "comparison_runtime_setup", "gpus": GPUS}), flush=True)
    prepare_official_wheel_input(CONFIG)
    VERSIONS = install_offline_wheels(CONFIG)
    OUTPUT = PACKAGE_DIR / "artifacts" / "comparison"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    METRICS_PATH = PACKAGE_DIR / "metrics.json"
    TASKS = load_public_tasks(CONFIG)
    INPUT_VERIFICATION = InputVerification(CONFIG)
    ADAPTER, CORPUS, CORPUS_MANIFEST, CONFIRM = resolve_comparison_inputs(
        CONFIG, INPUT_VERIFICATION
    )
    CONFIG["comparison"]["adapter_dir"] = str(ADAPTER)
    CONFIG["comparison"]["corpus_dir"] = str(CORPUS)
    EXTERNAL_INPUT = external_input_view(CONFIG, INPUT_VERIFICATION)
    INPUT_MANIFEST = verify_input_manifest(
        EXTERNAL_INPUT, CONFIG["external_data"]["revision"], INPUT_VERIFICATION
    )
    TASK_INPUTS = TaskDependencyInputs(CONFIG, EXTERNAL_INPUT, INPUT_MANIFEST, INPUT_VERIFICATION)
    TASK_VIEWS = {}
    CONFIG_CONTRACT = copy.deepcopy(CONFIG)
    CONFIG_CONTRACT["runtime"].pop("kaggle", None)
    CONFIG_CONTRACT["runtime"].pop("gpu_session_limit_seconds", None)
    CONFIG_CONTRACT["runtime"]["resume_dir"] = None
    CONTRACT = {
        "config": CONFIG_CONTRACT,
        "corpus": CORPUS_MANIFEST,
        "external_inputs": INPUT_MANIFEST,
        "parent_source": CONFIG["parent_source"],
        "source_sha256": file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_inference.py"),
        "public_ids": [task.instance_id for task in TASKS],
        "confirm_ids": [row["instance_id"] for row in CONFIRM],
        "adapter_manifest": json.loads(
            (Path(CONFIG["comparison"]["adapter_dir"]) / "adapter_manifest.json").read_text()
        ),
        "model_files": comparison_model_files(CONFIG["runtime"]["model_dir"], INPUT_VERIFICATION),
    }
    ALL_PUBLIC_TASKS = TASKS
    BASELINE = None
    PARTITION = None
    if CONFIG["comparison"].get("saved_base"):
        BASELINE, BASELINE_BUNDLE = load_saved_baseline(PACKAGE_DIR, CONTRACT, INPUT_VERIFICATION)
        PARTITION = select_adapter_partition(PACKAGE_DIR, CONTRACT)
        CONTRACT["full_public_ids"] = CONTRACT["public_ids"]
        CONTRACT["full_confirm_ids"] = CONTRACT["confirm_ids"]
        CONTRACT["public_ids"] = PARTITION["public_ids"]
        CONTRACT["confirm_ids"] = PARTITION["confirm_ids"]
        CONTRACT["partition"] = PARTITION
        TASKS = [task for task in TASKS if task.instance_id in PARTITION["public_ids"]]
        CONFIRM = [row for row in CONFIRM if row["instance_id"] in PARTITION["confirm_ids"]]
    if CONFIG["comparison"].get("resume_input"):
        initialize_preserved_comparison(
            OUTPUT, CONTRACT, CONFIG["comparison"]["resume_input"], INPUT_VERIFICATION
        )
    else:
        initialize_comparison(OUTPUT, CONTRACT, CONFIG["runtime"]["resume_dir"])
    if BASELINE is not None:
        save_baseline_partition(
            OUTPUT, PARTITION, BASELINE_BUNDLE, CONFIG["comparison"]["saved_base"]
        )
        seal_comparison(OUTPUT)
        print(json.dumps({"stage": "adapter_partition_ready", **PARTITION}), flush=True)
    prepare_test_environment(CONFIG, OUTPUT)
    reuse_environment_audit(CONFIG, OUTPUT, ALL_PUBLIC_TASKS)
    SESSION = utc_now().replace(":", "-")
    print(
        json.dumps(
            {
                "public": len(TASKS),
                "external_confirmation": len(CONFIRM),
                "variants": CONFIG["comparison"]["variants"],
            }
        ),
        flush=True,
    )


# %% [markdown]
# ## 6. Start serving and verify adapter


# %%
if __name__ == "__main__":
    import litellm
    from adk_submission import VllmConfig, VllmServer, discover_adapters
    from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS

    litellm.drop_params = True
    AGENTS = {}
    for VARIANT in CONFIG["comparison"]["variants"]:
        AGENTS[VARIANT], _ = package_variant(
            CONFIG, OUTPUT / ("agent_" + VARIANT), VARIANT, package_agent
        )
    ADAPTERS = discover_adapters(
        str(AGENTS["adapter"]), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS
    )
    SERVER = VllmServer(
        VllmConfig(model=CONFIG["runtime"]["model_dir"], **CONFIG["runtime"]["vllm"]),
        adapter_manifest=ADAPTERS,
    )
    SERVER.log_path = str(OUTPUT / "vllm.log")
    SERVER.start()
    MODELS = SERVER.create_model_registry(
        aliases=[CONFIG["model"]["name"]], model_prefix="openai/", api_key="EMPTY"
    )
    try:
        EFFECT = probability_check(
            f"http://127.0.0.1:{CONFIG['runtime']['vllm']['port']}/v1",
            CONFIG["runtime"]["model_dir"],
            CONFIG["comparison"]["adapter_name"],
            CONFIG["comparison"]["probability_tolerance"],
        )
        save_json(OUTPUT / "adapter_probability_check.json", EFFECT)
        print(
            json.dumps({"stage": "comparison_serving_ready", "probability_check": EFFECT}),
            flush=True,
        )
    except BaseException:
        finalize_comparison(SERVER, OUTPUT)
        raise


# %% [markdown]
# ## 7. Generate and grade every public and confirmation task


# %%
if __name__ == "__main__":
    from swegemma.models import Task

    READOUTS = []
    try:
        for REPEAT in range(1, (1 if PARTITION else CONFIG["comparison"]["maximum_repeats"]) + 1):
            RECORDS = {}
            for VARIANT in CONFIG["comparison"]["variants"]:
                print(
                    json.dumps(
                        {
                            "stage": "comparison_baseline_reused"
                            if BASELINE is not None and VARIANT == "base"
                            else "comparison_variant_started",
                            "repeat": REPEAT,
                            "variant": VARIANT,
                        }
                    ),
                    flush=True,
                )
                RUN = OUTPUT / f"repeat_{REPEAT:02d}" / VARIANT
                RUN.mkdir(parents=True, exist_ok=True)
                RECORDS[VARIANT] = {"public": [], "confirm": []}
                for INDEX, TASK in enumerate(TASKS, 1):
                    check_evaluation_window(CONFIG, EVALUATION_STARTED)
                    SAVED = primary_record(RUN, TASK)
                    if SAVED["state"] == "unattempted":
                        if BASELINE is not None and VARIANT == "base":
                            raise ValueError("verified_baseline_result_missing")
                        comparison_task_progress(VARIANT, "public", TASK, INDEX, len(TASKS))
                        DIRECTORY = begin_attempt(RUN, TASK, session=SESSION)
                        seal_comparison(OUTPUT)
                        try:
                            evaluate_one(
                                CONFIG,
                                TASK,
                                MODELS,
                                ADAPTERS,
                                AGENTS[VARIANT],
                                DIRECTORY,
                                INDEX,
                                len(TASKS),
                            )
                        except Exception as error:
                            save_exception(DIRECTORY, TASK, error)
                        seal_comparison(OUTPUT)
                    RECORD = primary_record(RUN, TASK)
                    if VARIANT == "adapter":
                        comparison_task_progress(VARIANT, "public", TASK, INDEX, len(TASKS), RECORD)
                    RECORDS[VARIANT]["public"].append(
                        {
                            "instance_id": TASK.instance_id,
                            "resolved": RECORD.get("resolved", False),
                            "state": RECORD["state"],
                        }
                    )
                for INDEX, ROW in enumerate(CONFIRM, 1):
                    check_evaluation_window(CONFIG, EVALUATION_STARTED, external=True)
                    TASK = Task(
                        **{
                            key: value
                            for key, value in ROW.items()
                            if key in Task.__dataclass_fields__
                        }
                    )
                    SAVED = primary_record(RUN, TASK, mode="external")
                    if SAVED["state"] == "unattempted":
                        if BASELINE is not None and VARIANT == "base":
                            raise ValueError("verified_baseline_result_missing")
                        comparison_task_progress(VARIANT, "external", TASK, INDEX, len(CONFIRM))
                        DIRECTORY = begin_attempt(RUN, TASK, mode="external", session=SESSION)
                        seal_comparison(OUTPUT)
                        ENVIRONMENT = None
                        try:
                            if ROW["instance_id"] not in TASK_VIEWS:
                                TASK_VIEWS[ROW["instance_id"]] = TASK_INPUTS.stage(ROW)
                            TASK_INPUT, TASK_SETTINGS = TASK_VIEWS[ROW["instance_id"]]
                            ENVIRONMENT = ExternalEnvironment(
                                ROW, TASK_INPUT, DIRECTORY, TASK_SETTINGS
                            )
                            ENVIRONMENT.install()
                            RUNNER, RUNNER_SHA = external_runner(ENVIRONMENT)
                            EVAL_CONFIG = make_eval_config(
                                CONFIG, MODELS, ADAPTERS, AGENTS[VARIANT], DIRECTORY
                            )
                            PATCH, ERROR, TRACE = run_sync(
                                RUNNER,
                                ENVIRONMENT.manager,
                                EVAL_CONFIG,
                                inference_task(TASK),
                                ENVIRONMENT.snapshot,
                                task_index=INDEX,
                                total_tasks=len(CONFIRM),
                            )
                            (DIRECTORY / "agent.patch").write_text(PATCH)
                            from swegemma.harness.verification import save_trace_artifact

                            save_trace_artifact(TRACE, DIRECTORY, TASK.instance_id)
                            VERIFICATION = ENVIRONMENT.verify(PATCH, "model")
                            atomic_json(
                                DIRECTORY / "result.json",
                                {
                                    "instance_id": TASK.instance_id,
                                    "repo": TASK.repo,
                                    "resolved": bool(VERIFICATION["resolved"] and not ERROR),
                                    "state": "completed",
                                    "error": ERROR,
                                    "tests": VERIFICATION,
                                    "official_runner_sha256": RUNNER_SHA,
                                },
                            )
                        except Exception as error:
                            save_exception(DIRECTORY, TASK, error)
                        finally:
                            if ENVIRONMENT is not None:
                                ENVIRONMENT.close()
                        seal_comparison(OUTPUT)
                    RECORD = primary_record(RUN, TASK, mode="external")
                    if VARIANT == "adapter":
                        comparison_task_progress(
                            VARIANT, "external", TASK, INDEX, len(CONFIRM), RECORD
                        )
                    RECORDS[VARIANT]["confirm"].append(
                        {
                            "instance_id": TASK.instance_id,
                            "resolved": RECORD.get("resolved", False),
                            "state": RECORD["state"],
                        }
                    )
            PUBLIC_RESULT = comparison_readout(
                RECORDS["base"]["public"],
                RECORDS["adapter"]["public"],
                [task.instance_id for task in TASKS],
            )
            EXTERNAL_RESULT = comparison_readout(
                RECORDS["base"]["confirm"],
                RECORDS["adapter"]["confirm"],
                [row["instance_id"] for row in CONFIRM],
            )
            DECISION = (
                {"action": "await_all_partitions", "partition": PARTITION["index"]}
                if PARTITION
                else comparison_decision(PUBLIC_RESULT, EXTERNAL_RESULT, REPEAT, CONFIG)
            )
            READOUTS.append(
                {
                    "repeat": REPEAT,
                    "public": PUBLIC_RESULT,
                    "external": EXTERNAL_RESULT,
                    "decision": DECISION,
                }
            )
            save_json(OUTPUT / "paired_results.json", READOUTS)
            seal_comparison(OUTPUT)
            print(json.dumps(READOUTS[-1]), flush=True)
            if DECISION["action"] != "repeat_both_conditions_all_tasks":
                break
    except EvaluationWindowExpired as error:
        PARTIAL = {}
        for VARIANT in CONFIG["comparison"]["variants"]:
            RUN = OUTPUT / f"repeat_{REPEAT:02d}" / VARIANT
            PARTIAL[VARIANT] = {
                "public": [primary_record(RUN, task) for task in TASKS],
                "confirm": [],
            }
            for ROW in CONFIRM:
                TASK = Task(
                    **{key: value for key, value in ROW.items() if key in Task.__dataclass_fields__}
                )
                PARTIAL[VARIANT]["confirm"].append(primary_record(RUN, TASK, mode="external"))
        READOUTS.append(
            {
                "repeat": REPEAT,
                "partial": True,
                "reason": str(error),
                "public": comparison_readout(
                    PARTIAL["base"]["public"],
                    PARTIAL["adapter"]["public"],
                    [task.instance_id for task in TASKS],
                ),
                "external": comparison_readout(
                    PARTIAL["base"]["confirm"],
                    PARTIAL["adapter"]["confirm"],
                    [row["instance_id"] for row in CONFIRM],
                ),
            }
        )
        save_json(OUTPUT / "paired_results.json", READOUTS)
        print(json.dumps(READOUTS[-1]), flush=True)
    finally:
        finalize_comparison(SERVER, OUTPUT)


# %% [markdown]
# ## 8. Paired readout and repeats


# %%
if __name__ == "__main__":
    METRICS = json.loads(METRICS_PATH.read_text()) if METRICS_PATH.is_file() else {}
    METRICS.setdefault("evidence", {})["paired_evaluation"] = {
        "readouts": READOUTS,
        "corpus_manifest_sha256": file_sha(CORPUS / "input_manifest.json"),
        "source_sha256": CONTRACT["source_sha256"],
        "gpus": GPUS,
    }
    atomic_json(METRICS_PATH, METRICS)
    print(
        json.dumps({"evidence": str(OUTPUT / "paired_results.json"), "user_judgment": "pending"}),
        flush=True,
    )
