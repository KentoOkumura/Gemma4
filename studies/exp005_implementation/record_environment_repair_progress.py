"""Record bounded, version-scoped repair logs and local validation evidence."""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    state_path = execution.ARTIFACTS / "environment_repair_run_20261020.json"
    state = json.loads(state_path.read_text())
    observation = {
        "at": datetime.now(UTC).isoformat(),
        "plan_sha256": state["plan_sha256"],
        "state_path": str(state_path),
        "jobs": {},
        "validation": {},
    }
    control_path = execution.ARTIFACTS / "environment_repair_continuation.json"
    if control_path.exists():
        control = json.loads(control_path.read_text())
        process = Path("/proc") / str(control["pid"])
        inode = Path(control["lock_path"]).stat().st_ino
        observation["continuation"] = {
            **control,
            "process_exists": process.exists(),
            "children": (process / "task" / str(control["pid"]) / "children").read_text().split()
            if process.exists() else [],
            "os_lock_rows": [
                line for line in Path("/proc/locks").read_text().splitlines()
                if str(control["pid"]) == line.split()[4]
                and line.split()[5].endswith(":" + str(inode))
            ],
        }
    for kind, job in state["jobs"].items():
        path = execution.ARTIFACTS / f"kaggle_{kind}_v{job['version']}.log"
        if not path.exists():
            continue
        events = []
        for line in path.read_text().splitlines():
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict) and value.get("stage", "").startswith("repair_"):
                events.append(value)
        starts = [event for event in events if event["stage"].endswith("_started")]
        identities = {event["plan_sha256"] for event in starts if "plan_sha256" in event}
        if identities and identities != {state["plan_sha256"]}:
            raise ValueError("Log identifies a different repair plan")
        observation["jobs"][kind] = {
            "version": job["version"],
            "kernel": job["kernel"],
            "phase": job["phase"],
            "remote_observation": job.get("observation"),
            "log_path": str(path),
            "log_sha256": sha(path),
            "log_last_written_at": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
            "progress_identity_confirmed": bool(identities),
            "events": events if identities else [],
        }
    for label, name in [
        ("check_exp", "environment_repair_jobs_check_20261020.log"),
        ("test_exp", "environment_repair_jobs_tests_20261020.log"),
        ("continuation_check_exp", "environment_repair_continuation_check_20261020.log"),
        ("continuation_test_exp", "environment_repair_continuation_tests_20261020.log"),
    ]:
        path = execution.ARTIFACTS / name
        observation["validation"][label] = {
            "log_path": str(path), "sha256": sha(path), "tail": path.read_text()[-1000:],
        }
    path = execution.ARTIFACTS / "environment_repair_observation_20261020.json"
    execution.save(path, observation)
    execution.record({"execution.environment_repair_observation": observation})
    print(json.dumps({"evidence": str(path), "jobs": list(observation["jobs"])}))
