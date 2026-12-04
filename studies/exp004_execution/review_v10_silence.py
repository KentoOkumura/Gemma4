"""Read exact-version output availability and compare startup observations."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiListKernelSessionOutputRequest,
)

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
DEST = EXP / "artifacts/deployment/inference_v10"
LOG = Path("/tmp/exp004-inference-v10-live-recheck.log")
REMOTE = Path("/tmp/kaggle-pull/exp004-inference-v10-recheck")
metadata = json.loads((REMOTE / "kernel-metadata.json").read_text())
local_meta = json.loads((EXP / "kaggle/inference/kernel-metadata.json").read_text())


def cells(path):
    return [(c["cell_type"], "".join(c["source"])) for c in json.loads(path.read_text())["cells"]]


assert cells(REMOTE / metadata["code_file"]) == cells(EXP / "kaggle/inference" / local_meta["code_file"])
report = {
    "observed_at": datetime.now(UTC).isoformat(),
    "kernel_version": 10,
    "pulled_source_cells_match": True,
    "worker_status_snapshot": "RUNNING",
    "worker_status_observed_at_approx": "2026-10-21T16:24+09:00",
    "old_log_receiver_exited_after_reconnect_failures": True,
    "old_log_last_written_at": datetime.fromtimestamp(Path("/tmp/exp004-inference-v10-live.log").stat().st_mtime, UTC).isoformat(),
    "new_log_path": str(LOG),
    "new_log_sha256": hashlib.sha256(LOG.read_bytes()).hexdigest(),
    "parser_guard_installed_observed": "Parser progress guard installed" in LOG.read_text(),
    "generation_started_observed": "[18/129]" in LOG.read_text(),
    "ui_inspection_available": False,
    "ui_error": "node_repl: sandboxCwd is not a local file URI: file:///home/kento/work/kaggle/Gemma4",
    "output_requests": {},
}
prefix = "artifacts/full_generation_v6/budget_control_local_edit/"
with api.build_kaggle_client() as client:
    request = ApiListKernelSessionOutputRequest()
    request.user_name = "kentookumura"
    request.kernel_slug = "exp004-budget-control-local-edit-inference"
    request.version_label = "10"
    request.page_size = 100
    try:
        response = client.kernels.kernels_api_client.list_kernel_session_output(request)
        report["output_list"] = {"file_count_first_page": len(response.files or []), "has_next_page": bool(response.next_page_token)}
    except requests.RequestException as error:
        report["output_list"] = {"http_status": error.response.status_code if error.response is not None else None}
    for name in ("evaluation_environment.json", "manifest.json"):
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug = "kentookumura"
        request.kernel_slug = "exp004-budget-control-local-edit-inference"
        request.version_number = 10
        request.file_path = prefix + name
        try:
            raw = client.kernels.kernels_api_client.download_kernel_output(request).content
            (DEST / ("live_" + name)).write_bytes(raw)
            report["output_requests"][name] = {"available": True, "sha256": hashlib.sha256(raw).hexdigest()}
        except requests.RequestException as error:
            report["output_requests"][name] = {"available": False, "http_status": error.response.status_code if error.response is not None else None}

report["previous_startups"] = []
for version in (8, 9):
    base = EXP / f"artifacts/kaggle_inference_v{version}/artifacts/full_generation_v6/budget_control_local_edit"
    for runtime_path in base.glob("sessions/*/runtime.json"):
        runtime = json.loads(runtime_path.read_text())
        session = runtime_path.parent.name
        starts = []
        for path in base.glob("tasks/*/agent/attempt_001/started.json"):
            row = json.loads(path.read_text())
            if row.get("session") == session:
                starts.append(row)
        report["previous_startups"].append({"version": version, "session": session, "runtime": runtime, "first_started": sorted(starts, key=lambda r: r.get("started_at", ""))[:1]})

(DEST / "silence_observation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False))
