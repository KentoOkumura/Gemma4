# %% [markdown]
# # exp002_issue_reproduction_verification: Issue reproduction development evaluation
# Change only issue verification/submission instructions. Evaluate all public
# tasks, then check gold and empty patches in separate verification sandboxes.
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
# 9. Separate environment checks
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
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import traceback
import zipfile
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import yaml

# %% [markdown]
# ## 2. Configuration, content hashes, and agent packaging
# Parameters and the issue verification prompt come from config.yaml. All three
# non-prompt files retain the parent hashes; the changed prompt has its own hash.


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
    if actual != config["agent_files"]["file_sha256"]:
        raise ValueError(
            "Agent files differ from the approved configuration; contract change required"
        )
    for name, digest in config["reference"]["file_sha256"].items():
        if name != "prompts/system.md" and actual.get(name) != digest:
            raise ValueError(
                f"Non-prompt file differs from Budget-Fit: {name}; contract change required"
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


def resolve_wheelhouse(config, input_root=Path("/kaggle/input")):
    """Find the attached wheelhouse across Kaggle's input mount layouts."""
    required = list(config["runtime"]["official_wheels"])
    configured = Path(config["runtime"]["wheelhouse_dir"])
    if all((configured / name).is_file() for name in required):
        return configured
    candidates = {
        path.parent.resolve()
        for path in Path(input_root).rglob(required[0])
        if all((path.parent / name).is_file() for name in required)
    }
    if len(candidates) != 1:
        raise FileNotFoundError(
            f"Expected one attached official wheelhouse, found {sorted(map(str, candidates))}"
        )
    resolved = candidates.pop()
    print(json.dumps({"wheelhouse_path": str(resolved)}), flush=True)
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
    wheelhouse = resolve_wheelhouse(config)
    for name, digest in runtime["official_wheels"].items():
        if sha256_file(wheelhouse / name) != digest:
            raise ValueError(f"Official wheel content changed: {name}")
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
    for path in sorted(wheelhouse.glob("*.whl")):
        if "cutlass" in path.name.lower():
            continue
        name = (
            path.name.replace("cu128", "+cu128")
            if "cu128" in path.name and "+" not in path.name
            else path.name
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


def make_recording_evaluator(eval_config):
    from swegemma.evaluate import Evaluator
    from swegemma.sandbox import SubprocessManager as OfficialSubprocessManager

    class SubprocessManager(OfficialSubprocessManager):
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
        timeout_seconds=eval_config.harness.command_timeout_seconds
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
    evaluator = make_recording_evaluator(evaluation)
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
    evaluator = make_recording_evaluator(evaluation)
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
# ## 6. Setup and configuration
# Run this notebook on Kaggle. Local full evaluation is intentionally unavailable.
# Resume sources must contain the previous artifacts directory, without filtering
# out failed/interrupted attempts. A new kernel version is recorded as a session.

# %%
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full model evaluation must run on Kaggle")
    OUTPUT = PACKAGE_DIR / CONFIG["runtime"]["output_dir"]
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
                "model": CONFIG["model"]["name"],
                "sampling": CONFIG["agent"]["sampling"],
                "limits": CONFIG["agent"]["evaluation"],
                "instruction_change_scope": CONFIG["comparison"]["instruction_change_scope"],
            }
        ),
        flush=True,
    )

# %% [markdown]
# ## 7. Input checks, packaging, server startup, and official compile
# The server configuration matches the official starter. No sampling seed,
# top_k, extra agent, or tool deletion is introduced. Only verification and
# submission instructions differ from the parent; official execution is unchanged.

# %%
if __name__ == "__main__":
    SERVER = None
    try:
        GPUS = check_gpus(CONFIG)
        RUNTIME_METRICS = json.loads(METRICS_PATH.read_text())
        RUNTIME_METRICS.setdefault("evidence", {}).setdefault("kaggle", {}).update(
            gpus=GPUS, resource="NvidiaL4", python_version=platform.python_version()
        )
        atomic_json(METRICS_PATH, RUNTIME_METRICS)
        print(f"Python {platform.python_version()}; checking pinned offline runtime", flush=True)
        SESSION_LIMIT = CONFIG["runtime"]["notebook_time_limit_hours"]
        if SESSION_LIMIT is None or SESSION_LIMIT <= 0:
            raise RuntimeError("Record the verified Notebook session limit before model evaluation")
        VERSIONS = install_offline_wheels(CONFIG)
        TASKS = load_public_tasks(CONFIG)
        AGENT_DIR, ZIP_PATH = package_agent(CONFIG, OUTPUT)
        # Convenience copy for Kaggle's submission.zip output; task data are never included.
        shutil.copy2(ZIP_PATH, PACKAGE_DIR / "submission.zip")
        DATA_ROOT = Path(CONFIG["runtime"]["data_dir"])
        CONTRACT_CONFIG = copy.deepcopy(CONFIG)
        CONTRACT_CONFIG["runtime"]["resume_dir"] = None
        CONTRACT_CONFIG["runtime"].pop("kaggle", None)
        CONTRACT = {
            "config_sha256": content_sha(CONTRACT_CONFIG),
            "source_sha256": sha256_file(
                PACKAGE_DIR / "exp002_issue_reproduction_verification_inference.py"
            ),
            "tasks_sha256": sha256_file(DATA_ROOT / "tasks.jsonl"),
            "task_ids": [task.instance_id for task in TASKS],
            "agent_file_sha256": CONFIG["agent_files"]["file_sha256"],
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
            "wheelhouse": hash_tree(resolve_wheelhouse(CONFIG)),
            "model": hash_tree(CONFIG["runtime"]["model_dir"]),
        }
        initialize_checkpoint(OUTPUT, CONTRACT, CONFIG["runtime"]["resume_dir"])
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
        COMPILE_EVALUATOR = make_recording_evaluator(COMPILE_CONFIG)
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
                SUMMARY = aggregate_results(TASKS, OUTPUT)
                write_metrics(METRICS_PATH, CONFIG, OUTPUT, SUMMARY)
    except BaseException as exception:
        atomic_json(
            SESSION_DIR / "generation_error.json",
            {"error": str(exception), "traceback": traceback.format_exc()},
        )
        write_metrics(
            METRICS_PATH, CONFIG, OUTPUT, aggregate_results(TASKS, OUTPUT), error=str(exception)
        )
        stop_server_preserving_log(SERVER, SESSION_DIR)
        raise

# %% [markdown]
# ## 9. Separate environment checks
# Generation has finished before any gold patch is used. Each check uses a fresh
# sandbox through the official verifier. Failures remain in the 129-task summary.

# %%
if __name__ == "__main__":
    try:
        # No model inference is required for the environment verification phase.
        stop_server_preserving_log(SERVER, SESSION_DIR)
        for TASK in TASKS:
            for MODE in CONFIG["runtime"]["environment_checks"]:
                if primary_record(OUTPUT, TASK, MODE)["state"] != "unattempted":
                    continue
                DIRECTORY = begin_attempt(OUTPUT, TASK, MODE, session=SESSION)
                seal_checkpoint(OUTPUT)
                try:
                    RESULT = check_environment_one(
                        CONFIG, TASK, MODE, MODELS, ADAPTERS, AGENT_DIR, DIRECTORY
                    )
                    print(
                        f"{TASK.instance_id} {MODE}: resolved={RESULT['resolved']} "
                        f"outcome={RESULT['outcome']}",
                        flush=True,
                    )
                except Exception as exception:
                    save_exception(DIRECTORY, TASK, exception)
                except BaseException as exception:
                    save_exception(DIRECTORY, TASK, exception, state="interrupted")
                    raise
                finally:
                    seal_checkpoint(OUTPUT)
                    write_metrics(METRICS_PATH, CONFIG, OUTPUT, aggregate_results(TASKS, OUTPUT))
    except BaseException as exception:
        atomic_json(
            SESSION_DIR / "environment_error.json",
            {"error": str(exception), "traceback": traceback.format_exc()},
        )
        write_metrics(
            METRICS_PATH, CONFIG, OUTPUT, aggregate_results(TASKS, OUTPUT), error=str(exception)
        )
        raise

# %% [markdown]
# ## 10. Metrics and generated artifacts
# A successful execution does not set the user's adoption/completion status.
# Partial resolution_rate values keep all 129 tasks in the denominator. Inspect
# gold/empty results, JUnit, errors, traces, and missing tasks before deciding.

# %%
if __name__ == "__main__":
    import pandas as pd

    SUMMARY = aggregate_results(TASKS, OUTPUT)
    RECORDS = [primary_record(OUTPUT, TASK) for TASK in TASKS]
    PREDICTIONS = pd.DataFrame(
        [
            {"id": TASK.instance_id, "prediction": RECORD.get("agent_patch", "")}
            for TASK, RECORD in zip(TASKS, RECORDS, strict=True)
        ]
    )
    PREDICTIONS.to_parquet(OUTPUT / "development_predictions.parquet", index=False)
    METRICS = json.loads(METRICS_PATH.read_text())
    METRICS["evidence"]["kaggle"]["notebook_runtime_seconds"] = (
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
    atomic_json(SESSION_DIR / "finished.json", {"finished_at": utc_now(), "summary": SUMMARY})
    print(json.dumps(SUMMARY, indent=2), flush=True)
    print(
        f"Evidence: {OUTPUT}; agent ZIP: {ZIP_PATH}; adoption/completion awaits user review",
        flush=True,
    )
