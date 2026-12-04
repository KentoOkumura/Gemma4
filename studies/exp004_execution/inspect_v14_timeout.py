"""Inspect pinned v14 outputs after cancellation without restarting generation."""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v14"
DEPLOY = EXP / "artifacts/deployment/full_generation_v8"
PREFIX = "artifacts/full_generation_v8/budget_control_local_edit/"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    log = (DEPLOY / "timeout_20261031.log").read_text()
    logged = {}
    for line in log.splitlines():
        if line.startswith('{"instance_id":'):
            row = json.loads(line)
            assert row["instance_id"] not in logged or logged[row["instance_id"]] == row
            logged[row["instance_id"]] = row
    started_ids = list(
        dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", log))
    )
    status = api.kernels_status(KERNEL)
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel_version": 14,
        "worker_status": str(status.status).split(".")[-1],
        "failure_message": status.failure_message,
        "user_reported_timeout": True,
        "log_finished_tasks": len(logged),
        "log_started_tasks": len(started_ids),
        "log_resolved_tasks": sum(row["resolved"] for row in logged.values()),
        "log_has_shared_server_failure": "Shared model server is unavailable" in log,
        "log_has_traceback": "Traceback (most recent call last)" in log,
        "log_sha256": sha(log.encode()),
        "files_sha256": {},
        "unavailable_outputs": {},
    }
    with api.build_kaggle_client() as client:

        def fetch(name, digest=None):
            path = ROOT / PREFIX / name
            path.resolve().relative_to((ROOT / PREFIX).resolve())
            if path.exists():
                raw = path.read_bytes()
            else:
                request = ApiDownloadKernelOutputRequest()
                request.owner_slug, request.kernel_slug = KERNEL.split("/")
                request.version_number = 14
                request.file_path = PREFIX + name
                try:
                    raw = client.kernels.kernels_api_client.download_kernel_output(request).content
                except requests.RequestException as error:
                    report["unavailable_outputs"][name] = {
                        "http_status": error.response.status_code
                        if error.response is not None
                        else None
                    }
                    return None
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            actual = sha(raw)
            if digest:
                assert actual == digest, name
            report["files_sha256"][name] = actual
            return json.loads(raw) if name.endswith(".json") else raw.decode(errors="replace")

        manifest = fetch("manifest.json")
        assert manifest is not None, "Exact v14 manifest unavailable"
        launch = json.loads((DEPLOY / "launch.json").read_text())
        contract = manifest["contract"]
        for key in ("source_sha256", "agent_file_sha256"):
            assert contract[key] == launch[key], key
        assert contract["common_contract"]["generation_limits"] == launch["generation_limits"]
        assert len(contract["task_ids"]) == 129 and contract["diagnostic"] is None
        report["manifest_verified"] = True
        report["generation_limits"] = contract["common_contract"]["generation_limits"]
        seal = fetch("checkpoint_sha256.json")
        rows = fetch("task_results.json", seal.get("task_results.json"))
        report["summary"] = fetch("summary.json", seal.get("summary.json"))
        report["official_compile"] = fetch(
            "official_compile.json", seal.get("official_compile.json")
        )
        for name in ("evaluation_environment.json", "reused_environment_audit.json"):
            fetch(name, seal.get(name))
        finished = [row for row in rows if row["state"] == "finished"]
        assert {row["instance_id"] for row in finished} == set(logged)
        assert all(row["resolved"] == logged[row["instance_id"]]["resolved"] for row in finished)
        report["logged_results_match_saved_results"] = True
        report["result_states"] = dict(Counter(row["state"] for row in rows))
        report["result_outcomes"] = dict(Counter(row.get("outcome") for row in rows))
        report["started_without_result"] = [task for task in started_ids if task not in logged]
        report["unstarted_task_ids"] = [
            task for task in contract["task_ids"] if task not in started_ids
        ]
        report["finished_task_timing_sum_seconds"] = {
            key: sum(row["timing"][key] for row in finished)
            for key in (
                "task_total_seconds",
                "sandbox_setup_seconds",
                "agent_seconds",
                "generation_pipeline_seconds",
                "verification_seconds",
            )
        }
        report["task_session_timeout_count"] = sum(
            "session timeout" in (row.get("error_message") or "").lower() for row in finished
        )
        report["max_agent_seconds"] = max(row["timing"]["agent_seconds"] for row in finished)
        markers = {}
        for task in dict.fromkeys([started_ids[0], started_ids[-1]]):
            name = f"tasks/{sha(task.encode())[:24]}/agent/attempt_001/started.json"
            markers[task] = fetch(name, seal.get(name))
        report["start_markers"] = markers
        session = markers[started_ids[0]]["session"]
        report["session"] = session
        session_start = datetime.fromisoformat(session[:10] + "T" + session[11:].replace("-", ":"))
        first_start = datetime.fromisoformat(markers[started_ids[0]]["started_at"])
        last_start = datetime.fromisoformat(markers[started_ids[-1]]["started_at"])
        report["session_initialized_at"] = session_start.isoformat()
        report["session_setup_to_first_task_seconds"] = (
            first_start - session_start
        ).total_seconds()
        report["session_start_to_last_task_start_seconds"] = (
            last_start - session_start
        ).total_seconds()
        report["between_task_overhead_seconds"] = (
            last_start - first_start
        ).total_seconds() - report["finished_task_timing_sum_seconds"]["task_total_seconds"]
        for name in (
            "runtime.json",
            "finished.json",
            "generation_error.json",
            "server_failure.json",
        ):
            value = fetch(f"sessions/{session}/{name}")
            if value is not None:
                report[name.removesuffix(".json")] = value
        health = fetch(f"sessions/{session}/server_health.jsonl")
        if health:
            health_rows = [json.loads(line) for line in health.splitlines() if line]
            report["server_health_count"] = len(health_rows)
            report["first_server_health"] = health_rows[0]
            report["last_server_health"] = health_rows[-1]
        server_log = fetch(f"sessions/{session}/vllm-live.log")
        if server_log:
            report["server_log_tail"] = server_log.splitlines()[-20:]
        raw_seal = fetch(f"sessions/{session}/raw_calls_sha256.json")
        if raw_seal:
            report["raw_call_files"] = len(raw_seal)
        # A cancellation may leave the final task absent from the completed-row snapshot.
        report["all_tasks_finished"] = len(finished) == 129
        report["independent_session_cap_enabled"] = False
        report["api_stop_reason_confirmed"] = bool(status.failure_message)
        report["stop_reason_assessment"] = (
            "User-reported timeout and last task starting 11h59m32s after session initialization "
            "are consistent with the Notebook 12-hour limit. API failure_message is empty; "
            "exact platform stop cause and timestamp are unavailable."
        )
    quota_text = (DEPLOY / "quota_20261031.log").read_text()
    report["quota_at_check"] = json.loads(quota_text[quota_text.index("[") :])
    policy_path = ROOT / "official_runtime_pages.json"
    if not policy_path.exists():
        pages = api.competition_list_pages("gemma-4-developer-agent")
        selected = [
            {"name": page.name, "content": page.content}
            for page in pages
            if "12" in page.content and "verif" in page.content.lower()
        ]
        policy_path.write_text(
            json.dumps(
                {"observed_at": report["observed_at"], "pages": selected},
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
    report["official_runtime_policy_lines"] = [
        line
        for page in json.loads(policy_path.read_text())["pages"]
        for line in page["content"].splitlines()
        if "12" in line and any(word in line.lower() for word in ("hour", "runtime", "budget"))
    ]
    (ROOT / "status_readout.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                key: value
                for key, value in report.items()
                if key not in {"files_sha256", "official_compile", "runtime"}
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
