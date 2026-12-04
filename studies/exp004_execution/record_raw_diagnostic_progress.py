"""Record observed v4 startup and completion, without inferring unobserved stages."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from kaggle import api

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"
log = Path("/tmp/exp004-inference-v4-live.log").read_text()
gpus = [json.loads(line)["gpus"] for line in log.splitlines() if line.startswith('{"gpus":')]
started = list(dict.fromkeys(re.findall(r"\[\d+/1\] budget_control_local_edit: (\S+)", log)))
assert not started or started == ["requests_7505"]
observation = {
    "observed_at": datetime.now(UTC).isoformat(),
    "worker_status": str(api.kernels_status(KERNEL).status).split(".")[-1],
    "gpus": gpus[-1] if gpus else None,
    "capture_plugin_installed": "Raw capture plugin installed;" in log,
    "started_task_ids": started,
}
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
run = metrics["evidence"]["execution_runs"]["inference_v4_diagnostic"]
run.update(observation)
if gpus:
    assert len(gpus[-1]) == 4 and all(gpu["name"] == "NVIDIA L4" for gpu in gpus[-1])
if observation["worker_status"] == "COMPLETE":
    download = EXP / "artifacts/kaggle_inference_v4"
    root = download / "artifacts/diagnostics/requests_7505_raw_v1"
    analysis_path = EXP / "artifacts/raw_diagnostic_v1_analysis.json"
    if analysis_path.is_file():
        analysis = json.loads(analysis_path.read_text())
        remote_metrics = json.loads((root / "metrics.json").read_text())
        proof = remote_metrics["evidence"]["diagnostics"]["requests_7505_raw_v1"]
        assert proof["execution_finished"] and proof["all_first_attempts_finished"]
        metrics["evidence"]["diagnostics"]["requests_7505_raw_v1"].update(
            proof,
            analysis=str(analysis_path.relative_to(EXP)),
            download_audit=str((download / "download_audit.json").relative_to(EXP)),
            model_requests=analysis["model_requests"],
            script_requests=analysis["script_requests"],
            pre_execution_errors=analysis["pre_execution_errors"],
            http_trace_calls_matched=analysis["http_trace_calls_matched"],
            parser_replay_count=len(analysis["parser_replays"]),
        )
        run.update(
            execution_finished_normally=True,
            notebook_runtime_seconds=proof["notebook_runtime_seconds"],
            completed_task_ids=["requests_7505"],
            result_analysis=str(analysis_path.relative_to(EXP)),
        )
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
(EXP / "artifacts/deployment/inference_v4/startup_observations.json").write_text(
    json.dumps(observation, indent=2) + "\n"
)
print(json.dumps(observation))
