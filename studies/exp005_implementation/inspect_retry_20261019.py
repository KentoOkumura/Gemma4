"""Read compact local evidence for the two user-requested retries."""

import json
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
artifacts = experiment / "artifacts"
metrics = json.loads((experiment / "metrics.json").read_text())
evidence = metrics["evidence"]["execution"]
state = json.loads((artifacts / "execution_state.json").read_text())
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())
pid = evidence["runner"]["process_id"]
process = Path(f"/proc/{pid}/cmdline")
inode = (artifacts / "execution.lock").stat().st_ino
report = {
    "metrics_status": metrics["status"],
    "execution_state": state,
    "heartbeat": heartbeat,
    "inspected_process_id": pid,
    "process_command": process.read_bytes().replace(b"\0", b" ").decode()
    if process.exists()
    else None,
    "lock_inode": inode,
    "lock_owners": [
        line for line in Path("/proc/locks").read_text().splitlines() if f":{inode} " in line
    ],
    "runner": evidence.get("runner"),
    "stop_reason": evidence.get("stop_reason"),
    "validation": evidence.get("validation"),
    "progress_notifications": {
        key: value
        for key, value in evidence.get("progress_notifications", {}).items()
        if key
        in {
            "deps_worker_001_v26",
            "deps_worker_003_v26",
            "deps_worker_003_v27",
            "deps_saved_w6_018_v1",
            "deps_saved_w6_018_v2",
            "deps_worker_004_v29",
        }
    },
    "latest_jobs": {
        kind: max(versions.values(), key=lambda job: job["version"])
        for kind, versions in evidence.get("jobs", {}).items()
        if kind in {"deps_worker_001", "deps_worker_003", "deps_saved_w6_018", "deps_saved_w4_029"}
        and versions
    },
}
print(json.dumps(report, ensure_ascii=False, indent=2))
