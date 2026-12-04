"""Retain deployment and real-model evidence for the fixed-string and edit-option check."""

import argparse
import hashlib
import json
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ID = "requests_7505_call_repair_v1"
RUN = "inference_v7_diagnostic"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"
DEST = EXP / "artifacts/deployment/inference_v7"
DOWNLOAD = EXP / "artifacts/kaggle_inference_v7"
OUTPUT = DOWNLOAD / "artifacts/diagnostics" / ID
ANALYSIS = EXP / "artifacts/call_repair_diagnostic_v1_analysis.json"
parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["preflight", "launch", "progress", "finish"])
args = parser.parse_args()
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
now = datetime.now(UTC).isoformat()
config = yaml.safe_load((EXP / "config.yaml").read_text())
assert config["runtime"]["raw_call_diagnostic"]["id"] == ID
assert config["comparison"]["revision"] == "v6"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()


def save():
    path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")


if args.action == "preflight":
    quota = json.loads((EXP / "artifacts/quota_before_call_repair.json").read_text())
    proof = metrics["evidence"].setdefault("diagnostics", {}).setdefault(ID, {})
    proof.update(
        task_ids=["requests_7505"], performance_result=False,
        execution_run=RUN, generation_revision="v6",
        acceptance={
            "pre_execution_argument_errors": 0, "cli_parse_rejections": 0,
            "official_and_internal_count_match": True,
            "raw_http_trace_alignment": True,
            "edit_operation_reached": True,
        },
        quota=quota, quota_observed_at=now,
        quota_multiplier=2,
        quota_multiplier_source="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
    )
    save()
    print(json.dumps({"preflight": True, "task_ids": proof["task_ids"], "quota": quota}))
elif args.action == "launch":
    from kaggle import api

    package = EXP / "kaggle/inference"
    pulled = Path("/tmp/kaggle-pull/exp004-inference-v7")
    local = json.loads((package / "kernel-metadata.json").read_text())
    remote = json.loads((pulled / "kernel-metadata.json").read_text())
    cells = lambda path: [(c["cell_type"], "".join(c["source"])) for c in json.loads(path.read_text())["cells"]]
    assert cells(package / local["code_file"]) == cells(pulled / remote["code_file"])
    for key in ("id", "machine_shape", "enable_gpu", "enable_internet", "is_private", "competition_sources", "model_sources", "docker_image"):
        assert local[key] == remote[key], key
    assert remote["id_no"] == 138611789
    assert sha(package / "config.yaml") == sha(EXP / "config.yaml")
    DEST.mkdir(parents=True, exist_ok=True)
    for source in (pulled / remote["code_file"], pulled / "kernel-metadata.json", package / "config.yaml", package / "raw_call_capture.py"):
        (DEST / source.name).write_bytes(source.read_bytes())
    names = [
        "config.yaml", f"{EXP.name}_inference.py", "raw_call_capture.py",
        "prepare_notebooks.py", "skill/SKILL.md", "skill/scripts/control.py",
        "skill/assets/editor.py", "assets/parent_config.yaml",
    ]
    archive_path = EXP / "assets/execution_call_repair_diagnostic_v1_source.zip"
    if not archive_path.exists():
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in names:
                archive.write(EXP / name, name)
    with zipfile.ZipFile(archive_path) as archive:
        assert all(archive.read(name) == (EXP / name).read_bytes() for name in names)
    proof = {
        "kernel_id": KERNEL, "kernel_version": 7, "diagnostic_id": ID,
        "generation_revision": "v6", "task_ids": ["requests_7505"],
        "worker_status": str(api.kernels_status(KERNEL).status).split(".")[-1],
        "observed_at": now, "pulled_source_cells_match": True, "pulled_metadata_match": True,
        "resource": remote["machine_shape"], "internet_enabled": False,
        "source_sha256": sha(EXP / f"{EXP.name}_inference.py"),
        "config_sha256": sha(package / "config.yaml"),
        "capture_source_sha256": sha(EXP / "raw_call_capture.py"),
        "source_archive": str(archive_path.relative_to(EXP)), "source_archive_sha256": sha(archive_path),
        "package_notebook_sha256": sha(package / local["code_file"]),
        "deployment_evidence": str(DEST.relative_to(EXP)),
        "performance_result": False, "execution_finished_normally": False,
        "local_test_count": 85,
    }
    assert RUN not in metrics["evidence"]["execution_runs"], "Already recorded; do not regress this run"
    metrics["evidence"]["execution_runs"][RUN] = proof
    metrics["status"] = "running"
    save()
    (DEST / "launch.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps({key: proof[key] for key in ("kernel_version", "worker_status", "task_ids", "pulled_source_cells_match")}))
else:
    log = Path("/tmp/exp004-inference-v7-live.log").read_text()
    gpus = [json.loads(line)["gpus"] for line in log.splitlines() if line.startswith('{"gpus":')]
    started = list(dict.fromkeys(re.findall(r"\[\d+/1\] budget_control_local_edit: (\S+)", log)))
    assert not started or started == ["requests_7505"]
    observation = {
        "observed_at": now, "gpus": gpus[-1] if gpus else None,
        "capture_plugin_installed": "Raw capture plugin installed;" in log,
        "started_task_ids": started,
    }
    run = metrics["evidence"]["execution_runs"][RUN]
    run.update(observation)
    if gpus:
        assert len(gpus[-1]) == 4 and all(g["name"] == "NVIDIA L4" for g in gpus[-1])
        metrics["evidence"].setdefault("kaggle", {}).update(resource="NvidiaL4", gpus=gpus[-1])
    if args.action == "finish":
        analysis = json.loads(ANALYSIS.read_text())
        audit = json.loads((DOWNLOAD / "download_audit.json").read_text())
        remote_metrics = json.loads((OUTPUT / "metrics.json").read_text())
        proof = remote_metrics["evidence"]["diagnostics"][ID]
        assert proof["execution_finished"] and proof["all_first_attempts_finished"]
        result = analysis["task_result"]
        controls = result["control_evidence"]
        old_output = EXP / "artifacts/kaggle_inference_v6/artifacts/diagnostics/requests_7505_array_args_v1"
        old = json.loads((old_output / "manifest.json").read_text())["contract"]
        new = json.loads((OUTPUT / "manifest.json").read_text())["contract"]
        fixed = ["common_contract", "model", "inputs", "wheelhouse", "official_versions", "installed_versions", "python", "gpus"]
        for key in fixed:
            assert old[key] == new[key], key
        assert set(old["agent_file_sha256"]) == set(new["agent_file_sha256"])
        modified = [name for name in new["agent_file_sha256"] if old["agent_file_sha256"][name] != new["agent_file_sha256"][name]]
        assert set(modified) == {"prompts/system.md", "skills/budget-control/SKILL.md", "skills/budget-control/scripts/control.py"}
        script_calls = [c for c in analysis["calls"] if c["name"] == "run_skill_script"]
        array_calls = [c for c in script_calls if isinstance(c["arguments"].get("args"), list) and all(isinstance(v, str) for v in c["arguments"]["args"])]
        parse_errors = []
        operation_argument_errors = []
        operation_counts = {}
        rejected_operations = []
        successful_edit_operations = 0
        def dictionaries(value):
            if isinstance(value, dict):
                yield value
                for item in value.values():
                    yield from dictionaries(item)
            elif isinstance(value, list):
                for item in value:
                    yield from dictionaries(item)
        for call in script_calls:
            for obj in dictionaries(call["observation"]):
                if "budget_control" not in obj:
                    continue
                item = obj["budget_control"]
                if item.get("op") is None or item.get("status") == "fatal":
                    parse_errors.append({"trace_step": call["trace_step_id"], "response": item})
                if item.get("error", "").startswith((
                    "Missing/extra arguments;", "Expected one operation object",
                )):
                    operation_argument_errors.append({"trace_step": call["trace_step_id"], "response": item})
                if item.get("status") == "rejected":
                    rejected_operations.append({"trace_step": call["trace_step_id"], "op": item.get("op"), "error": item.get("error")})
                op = item.get("op")
                operation_counts[op] = operation_counts.get(op, 0) + 1
                if op == "edit" and item.get("status") == "ok":
                    successful_edit_operations += 1
        incomplete_requests = [r for r in analysis["requests"] if r["engine_events"] != 1 or r["response_events"] != 1 or r["error_events"]]
        incomplete_ids = {r["request_id"] for r in incomplete_requests}
        incomplete_responses = []
        for capture in (OUTPUT / "sessions" / audit["session"] / "raw_calls").glob("capture-*.jsonl"):
            for line in capture.read_text().splitlines():
                row = json.loads(line)
                if row["request_id"] in incomplete_ids and row["event"] == "response":
                    incomplete_responses.append({"request_id": row["request_id"], "response": row["response"]})
        accepted = (
            not analysis["pre_execution_errors"] and not parse_errors and not operation_argument_errors
            and bool(controls["internal_operations"]) and not controls["counting_differences"]
            and controls["control_established"] and not analysis["unparsed_native_calls"]
            and len(array_calls) == len(script_calls)
            and not incomplete_requests
            and operation_counts.get("edit", 0) > 0
        )
        metrics["evidence"]["diagnostics"][ID].update(
            proof, analysis=str(ANALYSIS.relative_to(EXP)),
            download_audit=str((DOWNLOAD / "download_audit.json").relative_to(EXP)),
            capture_records=analysis["capture_records"], model_requests=analysis["model_requests"],
            script_requests=len(script_calls), array_script_requests=len(array_calls),
            pre_execution_errors=analysis["pre_execution_errors"], cli_parse_errors=parse_errors,
            operation_argument_errors=operation_argument_errors, rejected_operations=rejected_operations,
            http_trace_calls_matched=analysis["http_trace_calls_matched"],
            parser_replay_count=len(analysis["parser_replays"]),
            operation_counts=operation_counts, unchanged_manifest_fields=fixed,
            modified_agent_files=modified, acceptance_passed=accepted,
            edit_operation_reached=operation_counts.get("edit", 0) > 0,
            successful_edit_operations=successful_edit_operations,
            patch_nonempty=bool(result.get("agent_patch", "").strip()),
            submit_requests=controls["submit_requests"],
            task_error_message=result.get("error_message"),
            task_resolved=result["resolved"],
            requests_with_engine_output_and_response=len(analysis["requests"]) - len(incomplete_requests),
            incomplete_requests=[{key: r[key] for key in ("request_id", "engine_events", "response_events", "error_events")} for r in incomplete_requests],
            incomplete_responses=incomplete_responses,
            additional_repetition_started=False,
        )
        metrics["evidence"]["call_interface_repair"]["latest_diagnostic"] = {
            "diagnostic_id": ID, "kernel_version": 7, "acceptance_passed": accepted,
            "details": "evidence.diagnostics." + ID,
        }
        run.update(
            worker_status="COMPLETE", execution_finished_normally=True,
            notebook_runtime_seconds=proof["notebook_runtime_seconds"],
            completed_task_ids=["requests_7505"], result_analysis=str(ANALYSIS.relative_to(EXP)),
            completion_evidence="Exact-version finished.json, task result and metric proof",
            session=audit["session"],
        )
        metrics["status"] = "debug_completed"
        observation.update(acceptance_passed=accepted, pre_execution_errors=analysis["pre_execution_errors"], cli_parse_errors=parse_errors, operation_counts=operation_counts, successful_edit_operations=successful_edit_operations, patch_nonempty=bool(result.get("agent_patch", "").strip()), submit_requests=controls["submit_requests"], internal_operations=controls["internal_operations"], counting_differences=controls["counting_differences"], resolved=result["resolved"], task_error_message=result.get("error_message"))
    save()
    (DEST / "startup_observations.json").write_text(json.dumps(observation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(observation, ensure_ascii=False))
