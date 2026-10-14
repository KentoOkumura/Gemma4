# %% [markdown]
# # exp003_v19_reference_reproduction: common 300-second CPU verification
# Preserve both original patch sets and record paired results separately.
#
# ## Contents
# 1. Imports
# 2. Configuration, original ZIP, and input checks
# 3. Audited test environments and checkpoint helpers
# 4. Official verification and independent environment checks
# 5. Paired input and summary helpers
# 6. CPU setup and all-task input validation
# 7. Gold and empty patches at the same 300-second command limit
# 8. Rescore both saved patch sets without model inference
# 9. Paired results, limits, and durable evidence

# %% [markdown]
# ## 1. Imports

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
import io
import json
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
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import yaml

# %% [markdown]
# ## 2. Configuration, original ZIP, and input checks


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


def load_reference_archive(config, base_dir=None):
    """Load fixed data, never execute the public notebook or its export cell."""
    reference = config["reference"]
    base = Path.cwd() if base_dir is None else Path(base_dir)
    relative = Path(reference["archive"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Unsafe reference archive path")
    path = base / relative
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != reference["archive_sha256"]:
        raise ValueError("Original v19 ZIP changed; contract change required")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != set(reference["file_sha256"]):
            raise ValueError("Reference ZIP members changed")
        if archive.testzip() is not None:
            raise ValueError("Reference ZIP CRC failure")
        files = {}
        for info in archive.infolist():
            name = info.filename
            part = Path(name)
            if part.is_absolute() or ".." in part.parts or "\\" in name or info.is_dir():
                raise ValueError("Unsafe reference ZIP member")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Reference ZIP symlink forbidden")
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != reference["file_sha256"][name]:
                raise ValueError(f"Reference file changed: {name}")
            files[name] = data.decode("utf-8")
    validate_reference_settings(config, files)
    return raw, files


def validate_reference_settings(config, files):
    class IncludeLoader(yaml.SafeLoader):
        pass

    IncludeLoader.add_constructor("!include", lambda loader, node: loader.construct_scalar(node))
    root = yaml.load(files["agent.yaml"], Loader=IncludeLoader)
    stage = yaml.load(files["sub_agents/workflow.yaml"], Loader=IncludeLoader)
    analyzer = yaml.load(files["sub_agents/code_analyzer.yaml"], Loader=IncludeLoader)
    agent = config["agent"]
    expected = {
        "root_name": agent["name"],
        "root_model": config["model"]["name"],
        "root_tools": agent["tools"],
        "skills": agent["skills"],
        "stage_name": agent["analysis"]["stage"],
        "stage_class": agent["analysis"]["agent_class"],
        "analyzer_name": agent["analysis"]["name"],
        "analyzer_model": config["model"]["name"],
        "analyzer_tools": agent["analysis"]["tools"],
        "output_key": agent["analysis"]["output_key"],
        "sampling": agent["sampling"],
        "analyzer_sampling": agent["analyzer_sampling"],
        "evaluation": agent["evaluation"],
    }
    actual = {
        "root_name": root["name"],
        "root_model": root["model"],
        "root_tools": root["tools"],
        "skills": root["skills"],
        "stage_name": stage["name"],
        "stage_class": stage["agent_class"],
        "analyzer_name": analyzer["name"],
        "analyzer_model": analyzer["model"],
        "analyzer_tools": analyzer["tools"],
        "output_key": analyzer["output_key"],
        "sampling": yaml.safe_load(files["configs/sampling.yaml"]),
        "analyzer_sampling": yaml.safe_load(files["configs/analyzer_sampling.yaml"]),
        "evaluation": yaml.safe_load(files["eval_config.yaml"])["evaluation"],
    }
    if actual != expected:
        raise ValueError("v19 configuration differs from the reference; contract change required")
    if root["sub_agents"] != [{"config_path": "sub_agents/workflow.yaml"}] or stage[
        "sub_agents"
    ] != [{"config_path": "sub_agents/code_analyzer.yaml"}]:
        raise ValueError("v19 shared-session agent graph changed")
    if (
        root["instruction"] != "prompts/system.md"
        or analyzer["instruction"] != "../prompts/analyzer.md"
    ):
        raise ValueError("v19 prompt references changed")


def render_agent_files(config, base_dir=None):
    return load_reference_archive(config, base_dir)[1]


def package_agent(config, output, base_dir=None):
    raw, files = load_reference_archive(config, base_dir)
    output = Path(output)
    agent_dir = output / "agent"
    if agent_dir.exists():
        shutil.rmtree(agent_dir)
    for name, text in files.items():
        path = agent_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    zip_path = output / "submission.zip"
    zip_path.write_bytes(raw)
    return agent_dir, zip_path


def session_has_capacity(config, started):
    runtime = config["runtime"]
    return (
        time.perf_counter() - started
        < runtime["notebook_time_limit_hours"] * 3600
        - runtime["checkpoint_shutdown_margin_seconds"]
    )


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
# ## 3. Audited test environments and checkpoint helpers


# %%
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
# ## 4. Official verification and independent environment checks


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


def run_environment_checks(config, tasks, output, agent_dir, session, started):
    """Gold and empty are evaluated only in independent verifier sandboxes."""
    for index, task in enumerate(tasks, 1):
        for mode in config["runtime"]["environment_checks"]:
            if primary_record(output, task, mode)["state"] != "unattempted":
                continue
            if not session_has_capacity(config, started):
                seal_checkpoint(output)
                return False
            directory = begin_attempt(output, task, mode, session=session)
            seal_checkpoint(output)
            try:
                result = check_environment_one(config, task, mode, {}, None, agent_dir, directory)
            except Exception as exception:
                save_exception(directory, task, exception)
                result = primary_record(output, task, mode)
            finally:
                seal_checkpoint(output)
            print(
                f"[{index}/{len(tasks)}] {task.instance_id} {mode}: {result['resolved']}",
                flush=True,
            )
    return True


def environment_summary(tasks, output):
    rows = [
        {
            "instance_id": task.instance_id,
            "repo": task.repo,
            **{mode: primary_record(output, task, mode) for mode in ("gold", "empty")},
        }
        for task in tasks
    ]
    summary = {
        "denominator": len(tasks),
        "gold_pass": sum(
            row["gold"]["state"] == "finished" and row["gold"]["resolved"] is True for row in rows
        ),
        "empty_pass": sum(
            row["empty"]["state"] == "finished" and row["empty"]["resolved"] is True for row in rows
        ),
        "gold_fail_ids": [
            row["instance_id"]
            for row in rows
            if row["gold"]["state"] != "finished" or not row["gold"]["resolved"]
        ],
        "discriminating_ids": [
            row["instance_id"]
            for row in rows
            if row["gold"]["resolved"]
            and row["empty"]["state"] == "finished"
            and not row["empty"]["resolved"]
        ],
        "execution_finished": all(
            row[mode]["state"] == "finished" for row in rows for mode in ("gold", "empty")
        ),
    }
    atomic_json(Path(output) / "environment_results.json", rows)
    atomic_json(Path(output) / "environment_summary.json", summary)
    return summary


def rescore_one(config, task, patch, agent_dir, directory):
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.harness.verification import verify_task

    evaluation = make_eval_config(config, {}, None, agent_dir, directory)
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
        agent_patch=patch,
        start_time=started,
    )
    return save_task_result(
        directory, task, result, {"verification_seconds": time.perf_counter() - started}
    )


# %% [markdown]
# ## 5. Paired input and summary helpers


# %%
def load_comparison_input(config, tasks, input_root=Path("/kaggle/input")):
    settings = config["comparison"]
    if not settings["input_dir"] or not settings["input_sha256"]:
        raise ValueError("Prepare and pin both first-attempt patch inputs before rescoring")
    directory = resolve_input_directory(
        settings["input_dir"], "comparison_patches.json", input_root
    )
    path = directory / "comparison_patches.json"
    if sha256_file(path) != settings["input_sha256"]:
        raise ValueError("Comparison input changed")
    payload = json.loads(path.read_text())
    if (
        set(payload) != {"schema_version", "tasks_sha256", "variants"}
        or payload["schema_version"] != settings["schema_version"]
        or payload["tasks_sha256"] != config["validation"]["tasks_sha256"]
    ):
        raise ValueError("Comparison input schema/tasks changed")
    if list(payload["variants"]) != settings["variants"]:
        raise ValueError("Comparison variants/order changed")
    fields = {
        "instance_id",
        "repo",
        "agent_patch",
        "agent_patch_sha256",
        "original_state",
        "original_result_sha256",
    }
    for variant in payload["variants"].values():
        if set(variant) != {"provenance", "records"} or not variant["provenance"]:
            raise ValueError("Missing generation provenance")
        records = variant["records"]
        if [r["instance_id"] for r in records] != [t.instance_id for t in tasks]:
            raise ValueError("Comparison must retain every task in original order")
        for row, task in zip(records, tasks, strict=True):
            if set(row) != fields or row["repo"] != task.repo:
                raise ValueError("Unexpected comparison record fields or identity")
            if hashlib.sha256(row["agent_patch"].encode()).hexdigest() != row["agent_patch_sha256"]:
                raise ValueError("Comparison patch bytes changed")
            if row["original_state"] not in {"finished", "error", "interrupted", "unattempted"}:
                raise ValueError("Unexpected original attempt state")
    return payload


def paired_summary(config, tasks, payload, output):
    names = config["comparison"]["variants"]
    summaries, passed = {}, {}
    for name in names:
        records = [primary_record(Path(output) / name, task) for task in tasks]
        source = payload["variants"][name]["records"]
        for old, row in zip(source, records, strict=True):
            if row.get("agent_patch", old["agent_patch"]) != old["agent_patch"]:
                raise ValueError("Rescoring changed an original patch")
        passed[name] = {
            row["instance_id"]
            for row in records
            if row["state"] == "finished" and row["resolved"] is True
        }
        by_repo = {}
        for row in records:
            group = by_repo.setdefault(row["repo"], {"denominator": 0, "resolved": 0})
            group["denominator"] += 1
            group["resolved"] += row["instance_id"] in passed[name]
        summaries[name] = {
            "denominator": len(tasks),
            "resolved": len(passed[name]),
            "resolution_rate": len(passed[name]) / len(tasks),
            "by_repo": by_repo,
            "states": dict(Counter(row["state"] for row in records)),
            "original_states": dict(Counter(row["original_state"] for row in source)),
        }
        atomic_json(Path(output) / name / "rescoring_task_results.json", records)
    baseline, candidate = names
    env = environment_summary(tasks, Path(output) / "environment")
    complete = all(
        primary_record(Path(output) / name, task)["state"] not in ("unattempted", "interrupted")
        for name in names
        for task in tasks
    )
    return {
        "evaluation_kind": "saved_first_attempt_patches_common_verification",
        "timeout_seconds": config["comparison"]["timeout_seconds"],
        "denominator": len(tasks),
        "variants": summaries,
        "gained_ids": [
            t.instance_id for t in tasks if t.instance_id in passed[candidate] - passed[baseline]
        ],
        "lost_ids": [
            t.instance_id for t in tasks if t.instance_id in passed[baseline] - passed[candidate]
        ],
        "resolved_delta": len(passed[candidate]) - len(passed[baseline]),
        "environment": env,
        "execution_finished": complete and env["execution_finished"],
        "comparison_valid": complete
        and env["execution_finished"]
        and env["gold_pass"] == len(tasks),
        "model_generation_run": False,
        "generation_conditions_equal": False,
    }


# %% [markdown]
# ## 6. CPU setup and all-task input validation
# This input contains only the two saved first-attempt patch sets and provenance.
# The original agent ZIP remains unchanged; only verifier commands are run.

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full comparison must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    if CONFIG["comparison"]["timeout_seconds"] != CONFIG["agent"]["evaluation"]["timeout_seconds"]:
        raise ValueError("Common verification timeout differs from the v19 contract")
    OUTPUT = Path(CONFIG["runtime"]["output_dir"]) / "common_rescore"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    STARTED = time.perf_counter()
    SESSION = utc_now()
    CONFIG = resolve_runtime_inputs(CONFIG, model_required=False)
    VERSIONS = install_offline_wheels(CONFIG)
    prepare_test_environment(CONFIG, OUTPUT)
    TASKS = load_public_tasks(CONFIG)
    PATCHES = load_comparison_input(CONFIG, TASKS)
    AGENT_DIR, ZIP_PATH = package_agent(CONFIG, OUTPUT)
    import swegemma.harness.verification as verification

    CONTRACT = {
        "tasks_sha256": CONFIG["validation"]["tasks_sha256"],
        "task_ids": [task.instance_id for task in TASKS],
        "patch_input_sha256": CONFIG["comparison"]["input_sha256"],
        "source_sha256": sha256_file("exp003_v19_reference_reproduction_rescore.py"),
        "config_sha256": content_sha({k: v for k, v in CONFIG.items() if k != "runtime"}),
        "environment": CONFIG["runtime"]["evaluation_environment"],
        "timeout_seconds": CONFIG["comparison"]["timeout_seconds"],
        "repair_source_sha256": evaluation_source_sha(),
        "verifier_sha256": sha256_file(inspect.getsourcefile(verification)),
        "original_wheel_sha256": CONFIG["runtime"]["original_wheel_sha256"],
        "python": platform.python_version(),
        "official_versions": VERSIONS,
        "snapshots": hash_tree(Path(CONFIG["runtime"]["data_dir"]) / "snapshots"),
        "provenance": {
            name: variant["provenance"] for name, variant in PATCHES["variants"].items()
        },
    }
    for NAME in ["environment", *CONFIG["comparison"]["variants"]]:
        RESUME = (
            Path(CONFIG["runtime"]["resume_dir"]) / NAME
            if CONFIG["runtime"]["resume_dir"]
            else None
        )
        initialize_checkpoint(OUTPUT / NAME, CONTRACT, RESUME)
    atomic_json(OUTPUT / "comparison_manifest.json", CONTRACT)

# %% [markdown]
# ## 7. Gold and empty patches at the same 300-second command limit
# Independently check the whole public set. Keep missing, failed, and empty
# attempts in the fixed denominator; a failed audit invalidates the comparison.

# %%
if __name__ == "__main__":
    run_environment_checks(CONFIG, TASKS, OUTPUT / "environment", AGENT_DIR, SESSION, STARTED)
    ENVIRONMENT = environment_summary(TASKS, OUTPUT / "environment")
    READY = ENVIRONMENT["execution_finished"] and ENVIRONMENT["gold_pass"] == len(TASKS)
    atomic_json(OUTPUT / "comparison_summary.json", paired_summary(CONFIG, TASKS, PATCHES, OUTPUT))

# %% [markdown]
# ## 8. Rescore both saved patch sets without model inference
# Use one configuration and fresh independent sandboxes for both variants.
# Save original bytes before verification, retain first attempts, and checkpoint
# at each task boundary. Nothing is written to the parent experiment.

# %%
if __name__ == "__main__":
    if READY:
        for NAME in CONFIG["comparison"]["variants"]:
            VARIANT_OUTPUT = OUTPUT / NAME
            for INDEX, (TASK, ORIGINAL) in enumerate(
                zip(TASKS, PATCHES["variants"][NAME]["records"], strict=True), 1
            ):
                if primary_record(VARIANT_OUTPUT, TASK)["state"] != "unattempted":
                    continue
                if not session_has_capacity(CONFIG, STARTED):
                    break
                DIRECTORY = begin_attempt(VARIANT_OUTPUT, TASK, session=SESSION)
                (DIRECTORY / "agent.patch").write_text(ORIGINAL["agent_patch"], encoding="utf-8")
                atomic_json(
                    DIRECTORY / "original_generation.json",
                    {k: v for k, v in ORIGINAL.items() if k != "agent_patch"},
                )
                seal_checkpoint(VARIANT_OUTPUT)
                try:
                    RESULT = rescore_one(
                        CONFIG, TASK, ORIGINAL["agent_patch"], AGENT_DIR, DIRECTORY
                    )
                except Exception as exception:
                    save_exception(DIRECTORY, TASK, exception)
                    RESULT = primary_record(VARIANT_OUTPUT, TASK)
                finally:
                    seal_checkpoint(VARIANT_OUTPUT)
                    atomic_json(
                        OUTPUT / "comparison_summary.json",
                        paired_summary(CONFIG, TASKS, PATCHES, OUTPUT),
                    )
                print(
                    f"[{NAME} {INDEX}/{len(TASKS)}] {TASK.instance_id}: {RESULT['resolved']}",
                    flush=True,
                )

# %% [markdown]
# ## 9. Paired results, limits, and durable evidence
# Report gains and losses only with the common environment audit. Generation
# settings and the original generation environments still differ between agents.

# %%
if __name__ == "__main__":
    SUMMARY = paired_summary(CONFIG, TASKS, PATCHES, OUTPUT)
    SUMMARY["notebook_runtime_seconds"] = time.perf_counter() - STARTED
    atomic_json(OUTPUT / "comparison_summary.json", SUMMARY)
    METRICS_PATH = Path("metrics.json")
    METRICS = json.loads(METRICS_PATH.read_text())
    METRICS.setdefault("evidence", {})["common_rescoring"] = {
        "summary": SUMMARY,
        "manifest_sha256": sha256_file(OUTPUT / "comparison_manifest.json"),
        "summary_sha256": sha256_file(OUTPUT / "comparison_summary.json"),
    }
    atomic_json(METRICS_PATH, METRICS)
    atomic_json(OUTPUT / "metrics.json", METRICS)
    print(json.dumps(SUMMARY, indent=2), flush=True)
