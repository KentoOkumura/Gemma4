"""Evaluate one frozen set of task IDs with the scored V9 archive on Kaggle."""

from __future__ import annotations

import gzip
import hashlib
import json
import time
import zipfile
from pathlib import Path

import baseline_harness as base
import yaml


def unpack_reference(archive, directory, reference):
    if base.file_sha(archive) != reference["archive_sha256"]:
        raise ValueError("scored V9 ZIP mismatch")
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or any(
            not (directory / n).resolve().is_relative_to(directory.resolve()) for n in names
        ):
            raise ValueError("invalid submission ZIP")
        z.extractall(directory)
    weights = directory / "adapters/main_lora/adapter_model.safetensors"
    if base.file_sha(weights) != reference["adapter_sha256"]:
        raise ValueError("V9 adapter mismatch")
    return yaml.safe_load((directory / "eval_config.yaml").read_text())["evaluation"]


def run():
    here = Path.cwd()
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("full evaluation requires Kaggle")
    config = yaml.safe_load((here / "config.yaml").read_text())
    policy = config["comparison"]
    reference = config["reference"]
    runtime_path = here / "assets/evaluation.json.gz"
    id_path = here / "assets/eligible_ids.json"
    if (
        base.file_sha(id_path) != policy["eligible_ids_sha256"]
        or base.file_sha(runtime_path) != policy["evaluation_sha256"]
        or base.file_sha(here / "baseline_harness.py") != policy["harness_sha256"]
    ):
        raise ValueError("unverified comparison inputs")
    ids = json.loads(id_path.read_text())
    evidence = json.loads(gzip.decompress(runtime_path.read_bytes()))
    if not ids or len(set(ids)) != len(ids) or not set(ids) <= set(evidence["confirm_ids"]):
        raise ValueError("invalid audited cohort")
    parent = evidence["config"]
    parent["runtime"]["kaggle"] = evidence["mount_settings"]
    output = Path("/kaggle/working/v9_results")
    output.mkdir(exist_ok=True)
    start = time.monotonic()
    gpus = base.check_gpus(parent)
    base.prepare_official_wheel_input(parent)
    versions = base.install_offline_wheels(parent)
    inputs = base.InputVerification(parent)
    source = base.external_input_view(parent, inputs)
    manifest = base.verify_input_manifest(source, parent["external_data"]["revision"], inputs)
    if manifest != evidence["external_inputs"]:
        raise ValueError("external test input manifest differs from baseline V2")
    corpus, receipt = base.pinned_comparison_input(
        parent["comparison"]["corpus_input"], "input_manifest.json", inputs
    )
    if receipt != evidence["corpus"]:
        raise ValueError("confirmation corpus differs from baseline V2")
    eligible = corpus / "eligible_tasks.json"
    inputs.check(eligible, receipt["files"]["eligible_tasks.json"])
    rows = [r for r in json.loads(eligible.read_text()) if r["split"] == "confirm"]
    if [r["instance_id"] for r in rows] != evidence["confirm_ids"]:
        raise ValueError("confirmation IDs changed")
    task_inputs = base.TaskDependencyInputs(parent, source, manifest, inputs)
    if (
        base.comparison_model_files(parent["runtime"]["model_dir"], inputs)
        != evidence["model_files"]
    ):
        raise ValueError("serving model differs from baseline V2")
    paths = list(Path("/kaggle/input").glob("datasets/*/exp007-scored-v9-reference/scored_v9.bin"))
    if not paths:
        paths = list(Path("/kaggle/input").glob("exp007-scored-v9-reference/scored_v9.bin"))
    if len(paths) != 1:
        raise ValueError("expected one scored V9 archive")
    agent = Path("/kaggle/tmp/exp007_v9")
    agent.mkdir(parents=True, exist_ok=True)
    parent["agent"]["evaluation"] = unpack_reference(paths[0], agent, reference)
    import litellm
    from adk_submission import VllmConfig, VllmServer, discover_adapters
    from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
    from swegemma.harness.verification import save_trace_artifact
    from swegemma.models import Task

    litellm.drop_params = True
    adapters = discover_adapters(str(agent), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    server = VllmServer(
        VllmConfig(model=parent["runtime"]["model_dir"], **parent["runtime"]["vllm"]),
        adapter_manifest=adapters,
    )
    server.log_path = str(output / "vllm.log")
    server.start()
    try:
        models = server.create_model_registry(
            aliases=[parent["model"]["name"]], model_prefix="openai/", api_key="EMPTY"
        )
        effect = base.probability_check(
            f"http://127.0.0.1:{parent['runtime']['vllm']['port']}/v1",
            parent["runtime"]["model_dir"],
            "main_lora",
            parent["comparison"]["probability_tolerance"],
        )
        binding = {
            "archive_sha256": reference["archive_sha256"],
            "eligible_ids_sha256": base.file_sha(id_path),
            "evaluation_sha256": base.file_sha(runtime_path),
            "harness_sha256": base.file_sha(here / "baseline_harness.py"),
        }
        base.atomic_json(
            output / "environment.json",
            dict(binding, gpus=gpus, versions=versions, adapter_check=effect),
        )
        pending = set(ids)
        resume = policy.get("resume")
        if resume:
            receipts = json.loads((here / resume["file"]).read_text())
            if (
                base.file_sha(here / resume["file"]) != resume["sha256"]
                or receipts["binding"] != binding
                or not set(receipts["completed"]) <= pending
            ):
                raise ValueError("resume receipts differ from current comparison")
            pending -= set(receipts["completed"])
        for index, row in enumerate((r for r in rows if r["instance_id"] in pending), 1):
            issue = row["instance_id"]
            try:
                base.check_evaluation_window(parent, start, external=True)
            except base.EvaluationWindowExpired:
                print("session limit; remaining IDs have not been started", flush=True)
                break
            directory = output / issue
            directory.mkdir()
            task = Task(**{k: v for k, v in row.items() if k in Task.__dataclass_fields__})
            environment = None
            try:
                source_root, settings = task_inputs.stage(row)
                environment = base.ExternalEnvironment(row, source_root, directory, settings)
                environment.install()
                runner, runner_sha = base.external_runner(environment)
                if runner_sha != evidence["official_runner_sha256"]:
                    raise ValueError("official generation runner differs from baseline")
                eval_config = base.make_eval_config(parent, models, adapters, agent, directory)
                base.atomic_json(directory / "started.json", binding)
                before = time.monotonic()
                patch, error, trace = base.run_sync(
                    runner,
                    environment.manager,
                    eval_config,
                    base.inference_task(task),
                    environment.snapshot,
                    task_index=index,
                    total_tasks=len(ids),
                )
                elapsed = time.monotonic() - before
                (directory / "agent.patch").write_text(patch)
                save_trace_artifact(trace, directory, issue)
                generation = {
                    "error": error,
                    "generation_seconds": elapsed,
                    "empty_patch": not patch.strip(),
                    "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
                }
                base.atomic_json(directory / "generation.json", generation)
                tests = environment.verify(patch, "model")
                result = dict(
                    binding,
                    instance_id=issue,
                    repo=row["repo"],
                    state="completed",
                    resolved=bool(tests["resolved"] and not error),
                    tests=tests,
                    **generation,
                )
                base.atomic_json(directory / "result.json", result)
                print(
                    json.dumps(
                        {
                            k: result[k]
                            for k in (
                                "instance_id",
                                "resolved",
                                "error",
                                "generation_seconds",
                                "empty_patch",
                            )
                        }
                    ),
                    flush=True,
                )
            except Exception as exc:
                base.atomic_json(
                    directory / "infrastructure_error.json",
                    {
                        "instance_id": issue,
                        "error": repr(exc),
                        "generation_started": (directory / "started.json").is_file(),
                    },
                )
                raise
            finally:
                if environment is not None:
                    environment.close()
    finally:
        base.stop_server_preserving_log(server, output)
