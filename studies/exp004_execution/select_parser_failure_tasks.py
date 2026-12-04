"""Identify tasks from saved parser nonprogress evidence without new generation."""

import hashlib
import json
from datetime import datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
BASE = EXP / "artifacts/kaggle_inference_v10"
OUTPUT = BASE / "artifacts/full_generation_v6/budget_control_local_edit"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main():
    audit = read(BASE / "download_full_audit.json")
    manifest = read(OUTPUT / "manifest.json")
    starts = []
    for path in OUTPUT.glob("tasks/*/agent/attempt_001/started.json"):
        assert sha(path) == audit["files_sha256"][str(path.relative_to(BASE))]
        start = read(path)
        result_path = path.with_name("result.json")
        assert sha(result_path) == audit["files_sha256"][str(result_path.relative_to(BASE))]
        result = read(result_path)
        starts.append((start, result, path))
    raw = next(OUTPUT.glob("sessions/*/raw_calls/capture-*.jsonl"))
    assert sha(raw) == audit["files_sha256"][str(raw.relative_to(BASE))]
    events = []
    with raw.open() as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("event") == "parser_nonprogress":
                when = datetime.fromisoformat(row["recorded_at"])
                matches = [
                    (start, result, path)
                    for start, result, path in starts
                    if datetime.fromisoformat(start["started_at"])
                    <= when
                    <= datetime.fromisoformat(result["finished_at"])
                ]
                assert len(matches) == 1, (row["request_id"], len(matches))
                start, result, path = matches[0]
                events.append(
                    {
                        "kernel_version": 10,
                        "instance_id": start["instance_id"],
                        "request_id": row["request_id"],
                        "recorded_at": row["recorded_at"],
                        "kind": "nonprogress_guard_triggered",
                        "started_at": start["started_at"],
                        "finished_at": result["finished_at"],
                        "started_file": str(path.relative_to(EXP)),
                        "started_sha256": sha(path),
                        "result_sha256": sha(path.with_name("result.json")),
                    }
                )
    assert len(events) == 4
    fixture = read(EXP / "assets/parser_nonprogress_v9.json")
    events.insert(
        0,
        {
            key: fixture[key]
            for key in ("kernel_version", "instance_id", "request_id", "recorded_at")
        }
        | {"kind": "confirmed_parser_hang"},
    )
    ids = {row["instance_id"] for row in events}
    ordered = [name for name in manifest["contract"]["task_ids"] if name in ids]
    assert len(ordered) == len(ids)
    report = {
        "task_ids": ordered,
        "events": events,
        "selection": "Confirmed v9 parser hang and v10 nonprogress guard events only",
        "v10_raw_capture": str(raw.relative_to(EXP)),
        "v10_raw_capture_sha256": sha(raw),
        "v9_fixture_sha256": sha(EXP / "assets/parser_nonprogress_v9.json"),
    }
    target = EXP / "assets/parser_failure_tasks_v1.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"task_ids": ordered, "events": events}, ensure_ascii=False))


if __name__ == "__main__":
    main()
