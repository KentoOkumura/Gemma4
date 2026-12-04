"""Print bounded local execution and Hydrus summaries without fetching outputs."""

import fcntl
import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"


def compact(value):
    if isinstance(value, dict):
        return {k: compact(v) for k, v in value.items() if k not in {"tests", "files", "plan"}}
    if isinstance(value, list):
        return value[:4]
    if isinstance(value, str):
        return value[:1800]
    return value


def main():
    assessment = ART / "teacher_round5_observation_20261029.json"
    if assessment.exists():
        report = json.loads(assessment.read_text())
        for kind, row in report["jobs"].items():
            print(
                "TEACHER",
                json.dumps(
                    {
                        "kind": kind,
                        **{
                            k: row.get(k)
                            for k in (
                                "status",
                                "assigned_issues",
                                "published_processed_issues",
                                "published_teacher_examples",
                                "execution_finished",
                                "log_processed_issues",
                                "log_teacher_examples",
                                "deadline_events",
                            )
                        },
                    }
                ),
            )
    hydrus = json.loads((ART / "hydrus_diagnostic_run_20261026.json").read_text())
    print("HYDRUS", json.dumps(compact(hydrus.get("proof", {}))))
    runner = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]["runner"]
    process = Path("/proc") / str(runner["process_id"])
    cmd = (
        (process / "cmdline").read_bytes().replace(b"\0", b" ").decode() if process.exists() else ""
    )
    locks = {}
    for path in ART.glob("*.lock"):
        with path.open("a+") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                locks[path.name] = "held"
            else:
                locks[path.name] = "free"
                fcntl.flock(stream, fcntl.LOCK_UN)
    local = {
        "runner": runner,
        "pid_exists": process.exists(),
        "matches_controller": runner["entrypoint"] in cmd,
        "locks": locks,
    }
    (ART / "teacher_round5_local_process_20261029.json").write_text(
        json.dumps(local, indent=2) + "\n"
    )
    print("LOCAL", json.dumps(local))
    legacy_text = Path("/tmp/exp005_inspect_monitor_20261029.json").read_text()
    legacy = json.loads(legacy_text[legacy_text.index("{") :])
    print("LEGACY", json.dumps({k: v for k, v in legacy.items() if k != "jobs"}))
    print(
        "LEGACY_JOBS",
        json.dumps(
            [{k: row[k] for k in ("kind", "version", "remote_status")} for row in legacy["jobs"]]
        ),
    )
    print("HYDRUS_FILE_NAMES", json.dumps(list(hydrus.get("proof", {}).get("files", {}))))


if __name__ == "__main__":
    main()
