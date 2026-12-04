"""Read version-pinned small metadata and reconcile the four round5 jobs."""

# ruff: noqa: I001
import json
import shutil
from collections import Counter
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_remaining_20261026 as run
from api_deadline import read_with_deadline
from data_pipeline import file_sha

ART = run.ART
OUT = ART / "teacher_round5_observation_20261029.json"
DEST = ART / "teacher_round5_outputs_20261029"


def events(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("stage"):
            rows.append(row)
    return rows


def main():
    state = json.loads(run.STATE.read_text())
    plan = json.loads(run.setup.PLAN_PATH.read_text())
    retained = set(plan["partition"]["retained_tasks"])
    assert len(retained) == 3727
    newly_saved = set()
    api = KaggleApi()
    api.authenticate()
    result = {
        "at_jst": run.chain.now(),
        "base_fully_verified_processed_issues": 3727,
        "base_teacher_examples": 1549,
        "jobs": {},
        "remote_mutations": [],
        "automation_status": "PAUSED",
        "new_outputs_all_files_reverified": False,
    }
    examples = 0
    for index, (kind, job) in enumerate(sorted(state["jobs"].items())):
        latest = job["latest"]
        observation = latest["observation"]
        assert observation["matches_latest_version"] and job["version"] == 1
        status = observation["version_status"]["status"]
        log = latest["log"]
        assert file_sha(Path(log["path"])) == log["sha256"]
        snapshot = ART / "teacher_round5_logs_20261029" / f"{kind}_v1.log"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(log["path"], snapshot)
        log = {**log, "path": str(snapshot)}
        all_events = events(log["path"])
        task_results = [e for e in all_events if e["stage"] == "task_result"]
        task_ids = [e["instance_id"] for e in task_results]
        group = plan["partition"]["groups"][index]
        assert len(task_ids) == len(set(task_ids))
        assert task_ids == group["task_ids"][: len(task_ids)]
        row = {
            "kernel": job["kernel"],
            "version": 1,
            "status": observation["version_status"],
            "observed_at_jst": latest["at_jst"],
            "assigned_issues": len(group["task_ids"]),
            "log": log,
            "log_processed_issues": len(task_ids),
            "log_teacher_examples": sum(e["teacher_examples"] for e in task_results),
            "environment_verified_count": sum(
                bool(e.get("environment_verified")) for e in task_results
            ),
            "reason_counts": dict(Counter(e.get("reason") for e in task_results)),
            "last_events": all_events[-6:],
            "deadline_events": [e for e in all_events if "deadline" in e["stage"]],
            "partial_save_message": "partial" in Path(log["path"]).read_text().lower(),
            "documents": {},
        }
        result["jobs"][kind] = row
        if status == "COMPLETE":
            for name in ("input_manifest.json", "diagnostics.json", "partition_manifest.json"):
                local = DEST / kind / "artifacts/corpus" / name
                if local.exists():
                    sha = file_sha(local)
                else:
                    _, sha = read_with_deadline(
                        lambda name=name, job=job, kind=kind: run.chain.repair.fetch_json(
                            api, job["kernel"], 1, "artifacts/corpus/" + name, DEST / kind
                        ),
                        90,
                    )
                row["documents"][name] = {
                    "path": str(DEST / kind / "artifacts/corpus" / name),
                    "sha256": sha,
                }
            manifest = json.loads(Path(row["documents"]["input_manifest.json"]["path"]).read_text())
            diagnostics = json.loads(Path(row["documents"]["diagnostics.json"]["path"]).read_text())
            partition = json.loads(
                Path(row["documents"]["partition_manifest.json"]["path"]).read_text()
            )
            assert partition == manifest["partition"]
            assert partition["task_ids"] == group["task_ids"]
            for name in ("diagnostics.json", "partition_manifest.json"):
                assert manifest["files"][name] == row["documents"][name]["sha256"]
            sealed = {
                p.split("/")[1]
                for p in manifest["files"]
                if p.startswith("task_audits/") and p.endswith("/issue_checkpoint.json")
            }
            assert sealed == set(task_ids)
            assert len(sealed) == manifest["processed_issues"]
            assert not sealed & retained and not sealed & newly_saved
            assert manifest["expected_issues"] == len(group["task_ids"])
            assert manifest["config_sha256"] == file_sha(
                run.EXP / "assets" / f"{kind}_20261026.yaml"
            )
            teachers = sum(diagnostics["example_counts"].values())
            assert teachers == row["log_teacher_examples"]
            assert sum(diagnostics["eligible_counts"].values()) == row["environment_verified_count"]
            checkpoints = {}
            for issue in dict.fromkeys(task_ids[:1] + task_ids[-1:]):
                name = f"task_audits/{issue}/issue_checkpoint.json"
                local = DEST / kind / "artifacts/corpus" / name
                if local.exists():
                    checkpoint, sha = json.loads(local.read_text()), file_sha(local)
                else:
                    checkpoint, sha = read_with_deadline(
                        lambda name=name, job=job, kind=kind: run.chain.repair.fetch_json(
                            api, job["kernel"], 1, "artifacts/corpus/" + name, DEST / kind
                        ),
                        90,
                    )
                assert sha == manifest["files"][name]
                assert checkpoint["contract"]["source"] == job["source_sha256"]
                assert all(
                    manifest["files"][f"task_audits/{issue}/{p}"] == h
                    for p, h in checkpoint["files"].items()
                )
                checkpoints[issue] = sha
            row.update(
                published_processed_issues=len(sealed),
                published_teacher_examples=teachers,
                execution_finished=manifest["execution_finished"],
                declared_files=len(manifest["files"]),
                diagnostics=diagnostics,
                selected_checkpoints=checkpoints,
            )
            newly_saved |= sealed
            examples += teachers
        elif status == "CANCEL_ACKNOWLEDGED":
            assert not observation["output_inventory"]["files"]
            assert not observation["output_inventory"]["has_more"]
            row.update(
                published_processed_issues=0,
                published_teacher_examples=0,
                cancellation_cause="unconfirmed",
            )
        else:
            row["published_processed_issues"] = None
            row["published_teacher_examples"] = None
        run.execution.save(OUT, result)
        print(
            json.dumps(
                {
                    k: v
                    for k, v in row.items()
                    if k
                    not in {"documents", "last_events", "diagnostics", "deadline_events", "log"}
                }
            ),
            flush=True,
        )
    result.update(
        published_processed_issues=len(retained | newly_saved),
        published_teacher_examples=1549 + examples,
        newly_published_processed_issues=len(newly_saved),
        remaining_issues=5219 - len(retained | newly_saved),
        remaining_task_ids=[
            t for g in plan["partition"]["groups"] for t in g["task_ids"] if t not in newly_saved
        ]
        + plan["partition"]["reserved_tasks"],
        finished_at_jst=run.chain.now(),
    )
    assert len(result["remaining_task_ids"]) == result["remaining_issues"]
    run.execution.save(OUT, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"jobs", "remaining_task_ids"}}))


if __name__ == "__main__":
    main()
