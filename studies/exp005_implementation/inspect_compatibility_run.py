"""Record bounded local process and state evidence for the two approved jobs."""

import fcntl
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import run_environment_repair as repair

repair.configure_compatibility()
ART = repair.execution.ARTIFACTS
control_path = ART / "environment_compatibility_continuation.json"
control = json.loads(control_path.read_text())
pid = control["pid"]
proc = Path("/proc") / str(pid)
process = {"pid": pid, "exists": proc.exists()}
if proc.exists():
    process["cmdline"] = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode()
    process["status"] = [
        line for line in (proc / "status").read_text().splitlines()
        if line.startswith(("Name:", "State:", "PPid:"))
    ]
    process["children"] = (proc / "task" / str(pid) / "children").read_text().split()
    process["held_locks"] = [
        line for fd in (proc / "fdinfo").iterdir()
        for line in fd.read_text().splitlines() if line.startswith("lock:")
    ]
with Path(control["lock_path"]).open() as lock:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        process["os_lock_held"] = True
    else:
        process["os_lock_held"] = False
        fcntl.flock(lock, fcntl.LOCK_UN)
before = json.loads((ART / "compatibility_preparation_local_20261020.json").read_text())
protected = {
    name: hashlib.sha256((ART / name).read_bytes()).hexdigest()
    for name in before["protected_state_sha256"]
}
assert protected == before["protected_state_sha256"]
metrics = json.loads((repair.EXP / "metrics.json").read_text())
runner = metrics["evidence"]["execution"]["environment_compatibility_continuation"]
assert runner["pid"] == pid
evidence = {
    "at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
    "continuation": control,
    "process": process,
    "jobs": json.loads(repair.STATE.read_text())["jobs"],
    "protected_state_sha256": protected,
    "protected_state_unchanged": True,
    "computation_progress_inferred_from_pid": False,
    "pre_dispatch_name_validation": {
        "initial_check": "rejected locally before dispatch",
        "fix": "short explicit kernel IDs; no remote job was retried",
    },
}
log = ART / "kaggle_env_compat_prepare_v1.log"
if log.exists():
    content = log.read_bytes()
    events = []
    for line in content.decode(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("stage") in {
            "repair_preparation_started", "repair_inputs_verified", "repair_task_started",
            "repair_preparation_complete",
        }:
            events.append(event)
    evidence["preparation_log"] = {
        "path": str(log), "sha256": hashlib.sha256(content).hexdigest(), "events": events,
    }
target = ART / "environment_compatibility_observation_20261020.json"
repair.execution.save(target, evidence)
print(json.dumps({
    "evidence": str(target), "at_jst": evidence["at_jst"],
    "process": process, "protected_state_unchanged": True,
    "jobs": {
        kind: {key: job.get(key) for key in ("kernel", "version", "phase", "observation")}
        for kind, job in evidence["jobs"].items()
    },
}, ensure_ascii=False))
