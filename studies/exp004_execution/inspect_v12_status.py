"""Read exact-version output and final logs without restarting the Kaggle run."""

import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v12"
DEPLOY = EXP / "artifacts/deployment/full_generation_v7"
PREFIX = "artifacts/full_generation_v7/budget_control_local_edit/"


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    files = {}
    unavailable = {}
    log = (DEPLOY / "recheck_20261023.log").read_text()
    log_results = {}
    for line in log.splitlines():
        if line.startswith('{"instance_id":'):
            row = json.loads(line)
            if row["instance_id"] in log_results:
                assert row == log_results[row["instance_id"]]
            log_results[row["instance_id"]] = row
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel_version": 12,
        "worker_status": "CANCEL_ACKNOWLEDGED",
        "log_finished_tasks": len(log_results),
        "log_resolved_tasks": sum(row["resolved"] for row in log_results.values()),
        "log_pre_execution_errors": sum(
            sum(row["control_evidence"]["pre_execution_script_errors"].values())
            for row in log_results.values()
        ),
        "log_tasks_with_source_edit": sum(
            row["control_evidence"]["first_body_edit_operation"] is not None
            for row in log_results.values()
        ),
        "log_has_shared_server_failure": "Shared model server is unavailable" in log,
        "log_has_traceback": "Traceback (most recent call last)" in log,
        "log_sha256": hashlib.sha256(log.encode()).hexdigest(),
        "files_sha256": files,
        "unavailable_outputs": unavailable,
    }
    status = api.kernels_status("kentookumura/exp004-budget-control-local-edit-inference")
    report["worker_status"] = str(status.status).split(".")[-1]
    report["failure_message"] = status.failure_message
    with api.build_kaggle_client() as client:

        def fetch(name, digest=None):
            path = ROOT / name
            path.resolve().relative_to(ROOT.resolve())
            if path.exists():
                raw = path.read_bytes()
            else:
                request = ApiDownloadKernelOutputRequest()
                request.owner_slug = "kentookumura"
                request.kernel_slug = "exp004-budget-control-local-edit-inference"
                request.version_number = 12
                request.file_path = name
                try:
                    raw = client.kernels.kernels_api_client.download_kernel_output(request).content
                except requests.RequestException as error:
                    status = error.response.status_code if error.response is not None else None
                    unavailable[name] = {"http_status": status}
                    return None
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            actual = hashlib.sha256(raw).hexdigest()
            if digest:
                assert actual == digest, name
            files[name] = actual
            return json.loads(raw) if name.endswith(".json") else raw.decode(errors="replace")

        manifest = fetch(PREFIX + "manifest.json")
        if manifest:
            run = json.loads((DEPLOY / "launch.json").read_text())
            contract = manifest["contract"]
            assert contract["source_sha256"] == run["source_sha256"]
            assert contract["agent_file_sha256"] == run["agent_file_sha256"]
            assert len(contract["task_ids"]) == 129 and contract["diagnostic"] is None
            report["manifest_verified"] = True
            seal = fetch(PREFIX + "checkpoint_sha256.json")
            for name in ("summary.json", "task_results.json", "official_compile.json"):
                report[name.removesuffix(".json")] = fetch(PREFIX + name)
            results = report["task_results"]
            if results:
                report["result_states"] = dict(Counter(row["state"] for row in results))
                report["result_outcomes"] = dict(Counter(row.get("outcome") for row in results))
                finished = [row for row in results if row["state"] == "finished"]
                assert {row["instance_id"] for row in finished} == set(log_results)
                assert all(
                    row["resolved"] == log_results[row["instance_id"]]["resolved"]
                    for row in finished
                )
                report["logged_results_match_saved_results"] = True
                for row in results:
                    if row["state"] != "finished":
                        task_key = hashlib.sha256(row["instance_id"].encode()).hexdigest()[:24]
                        name = f"tasks/{task_key}/agent/attempt_001/started.json"
                        marker = fetch(PREFIX + name, (seal or {}).get(name))
                        if marker:
                            report.setdefault("started_without_result", []).append(marker)
                        break
            first = contract["task_ids"][0]
            key = hashlib.sha256(first.encode()).hexdigest()[:24]
            started_name = f"tasks/{key}/agent/attempt_001/started.json"
            started = fetch(PREFIX + started_name, (seal or {}).get(started_name))
            if started:
                session = started["session"]
                report["session"] = session
                session_prefix = PREFIX + "sessions/" + session + "/"
                for name in (
                    "runtime.json",
                    "finished.json",
                    "generation_error.json",
                    "server_failure.json",
                    "server_health.jsonl",
                    "raw_calls_sha256.json",
                ):
                    value = fetch(session_prefix + name)
                    if value is not None:
                        report[name.removesuffix(".json")] = value
    report.pop("task_results", None)
    health = report.pop("server_health.jsonl", None)
    if health:
        health_rows = [json.loads(line) for line in health.splitlines() if line]
        report["server_health_count"] = len(health_rows)
        report["last_server_health"] = health_rows[-1]
    report["quota_at_check"] = json.loads((DEPLOY / "quota_20261023.json").read_text())
    report["stop_reason_confirmed"] = bool(report["failure_message"])
    report["stop_reason_inference"] = "Notebook 12-hour limit consistent with observed timing"
    (ROOT / "status_readout.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in {"task_results", "files_sha256", "server_health.jsonl"}
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
