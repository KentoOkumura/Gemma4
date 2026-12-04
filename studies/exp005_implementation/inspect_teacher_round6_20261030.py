"""Reconcile version-pinned round6 metadata; do not mutate remote jobs."""

# ruff: noqa: I001
import fcntl
import json
import shutil
from collections import Counter
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_remaining_20261029 as run
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha
from inspect_teacher_round5_20261029 import events

ART, EXP = run.ART, run.EXP
OUT = ART / "teacher_round6_observation_20261030.json"
DEST = ART / "teacher_round6_outputs_20261030"


def main():
    state = json.loads(run.STATE.read_text())
    plan = json.loads(run.setup.PLAN_PATH.read_text())
    entry, partition = run.setup.build_plan()
    assert entry["plan_sha256"] == plan["entry"]["plan_sha256"]
    assert partition == plan["partition"]
    retained = set(partition["retained_tasks"])
    assert len(retained) == 4518
    assert len(state["jobs"]) == len(partition["groups"]) == 4
    api = KaggleApi()
    api.authenticate()
    result = {
        "at_jst": run.chain.now(),
        "base_fully_verified_processed_issues": len(retained),
        "base_teacher_examples": 1865,
        "jobs": {},
        "remote_mutations": [],
        "automation_status": "PAUSED",
        "new_outputs_all_files_reverified": False,
    }
    newly_saved, examples = set(), 0
    for index, (kind, job) in enumerate(sorted(state["jobs"].items())):
        latest = job["latest"]
        observation = latest["observation"]
        assert observation["matches_latest_version"] and job["version"] == 1
        assert observation["version_status"]["status"] == "COMPLETE"
        log = latest["log"]
        assert file_sha(Path(log["path"])) == log["sha256"]
        snapshot = ART / "teacher_round6_logs_20261030" / f"{kind}_v1.log"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(log["path"], snapshot)
        all_events = events(snapshot)
        task_results = [e for e in all_events if e["stage"] == "task_result"]
        task_ids = [e["instance_id"] for e in task_results]
        group = partition["groups"][index]
        assert len(task_ids) == len(set(task_ids))
        assert task_ids == group["task_ids"][: len(task_ids)]
        row = {
            "kernel": job["kernel"],
            "version": 1,
            "status": observation["version_status"],
            "observed_at_jst": latest["observed_at_jst"],
            "assigned_issues": len(group["task_ids"]),
            "log": {**log, "path": str(snapshot)},
            "log_processed_issues": len(task_ids),
            "log_teacher_examples": sum(e["teacher_examples"] for e in task_results),
            "environment_verified_count": sum(
                bool(e.get("environment_verified")) for e in task_results
            ),
            "reason_counts": dict(Counter(str(e.get("reason")) for e in task_results)),
            "last_events": all_events[-6:],
            "deadline_events": [e for e in all_events if "deadline" in e["stage"]],
            "documents": {},
        }

        def fetch(name, job=job, kind=kind):
            local = DEST / kind / "artifacts/corpus" / name
            if local.exists():
                return json.loads(local.read_text()), file_sha(local)
            return read_with_deadline(
                lambda: run.chain.repair.fetch_json(
                    api, job["kernel"], 1, "artifacts/corpus/" + name, DEST / kind
                ),
                90,
            )

        documents = {}
        for name in ("input_manifest.json", "diagnostics.json", "partition_manifest.json"):
            value, sha = fetch(name)
            documents[name] = value
            row["documents"][name] = {
                "path": str(DEST / kind / "artifacts/corpus" / name),
                "sha256": sha,
            }
        manifest, diagnostics = documents["input_manifest.json"], documents["diagnostics.json"]
        assert documents["partition_manifest.json"] == manifest["partition"]
        assert all(manifest["partition"][k] == v for k, v in group.items())
        for name in ("diagnostics.json", "partition_manifest.json"):
            assert manifest["files"][name] == row["documents"][name]["sha256"]
        sealed = {
            p.split("/")[1]
            for p in manifest["files"]
            if p.startswith("task_audits/") and p.endswith("/issue_checkpoint.json")
        }
        assert sealed == set(task_ids) and len(sealed) == manifest["processed_issues"]
        assert not sealed & retained and not sealed & newly_saved
        assert manifest["expected_issues"] == len(group["task_ids"])
        assert manifest["config_sha256"] == file_sha(EXP / "assets" / f"{kind}_20261029.yaml")
        teachers = sum(diagnostics["example_counts"].values())
        assert teachers == row["log_teacher_examples"]
        assert sum(diagnostics["eligible_counts"].values()) == row["environment_verified_count"]
        checkpoints = {}
        for issue in dict.fromkeys(task_ids[:1] + task_ids[-1:]):
            name = f"task_audits/{issue}/issue_checkpoint.json"
            checkpoint, sha = fetch(name)
            assert sha == manifest["files"][name]
            assert checkpoint["contract"]["source"] == job["source_sha256"]
            assert checkpoint["contract"]["input"] == digest(manifest["source_manifest"])
            assert all(
                manifest["files"][f"task_audits/{issue}/{p}"] == h
                for p, h in checkpoint["files"].items()
            )
            checkpoints[issue] = sha
        assert bool(manifest["execution_finished"]) == (len(sealed) == len(group["task_ids"]))
        row.update(
            published_processed_issues=len(sealed),
            published_teacher_examples=teachers,
            execution_finished=manifest["execution_finished"],
            declared_files=len(manifest["files"]),
            diagnostics=diagnostics,
            selected_checkpoints=checkpoints,
        )
        result["jobs"][kind] = row
        newly_saved |= sealed
        examples += teachers
        run.execution.save(OUT, result)
        print(
            json.dumps(
                {
                    "kind": kind,
                    "processed": len(sealed),
                    "teachers": teachers,
                    "finished": manifest["execution_finished"],
                }
            ),
            flush=True,
        )
    remaining = [
        t for g in partition["groups"] for t in g["task_ids"] if t not in newly_saved
    ] + partition["reserved_tasks"]
    assert len(remaining) == len(set(remaining)) == 5219 - len(retained | newly_saved)
    assert not set(remaining) & (retained | newly_saved)
    runner = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]["runner"]
    proc = Path("/proc") / str(runner["process_id"])
    command = (proc / "cmdline").read_bytes().decode().replace("\0", " ") if proc.exists() else ""
    local = {
        "runner": runner,
        "pid_exists": proc.exists(),
        "matches_controller": runner["entrypoint"] in command,
    }
    with (ART / "execution.lock").open("a+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            local["lock"] = "held"
        else:
            local["lock"] = "free"
            fcntl.flock(stream, fcntl.LOCK_UN)
    result.update(
        published_processed_issues=len(retained | newly_saved),
        published_teacher_examples=1865 + examples,
        newly_published_processed_issues=len(newly_saved),
        newly_published_teacher_examples=examples,
        remaining_issues=len(remaining),
        remaining_task_ids=remaining,
        local_process=local,
        finished_at_jst=run.chain.now(),
    )
    run.execution.save(OUT, result)
    print(json.dumps({k: v for k, v in result.items() if k != "jobs"}), flush=True)


if __name__ == "__main__":
    main()
