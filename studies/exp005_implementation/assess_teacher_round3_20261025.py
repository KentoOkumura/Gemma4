"""Reconcile four round-three saved outputs separately from the active worker."""

# ruff: noqa: I001
import fcntl
import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_continuation_20261025 as run
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha

EXP, ART = run.EXP, run.ART
OBS = ART / "teacher_round3_observation_20261025.json"
OUT = ART / "teacher_round3_assessment_20261025.json"
DEST = ART / "teacher_round3_outputs_20261025"


def main():
    assert not OUT.exists()
    observed = json.loads(OBS.read_text())
    assert observed.get("finished_at_jst")
    config = run.chain.repair.execution.config()
    policy = config["external_data"]["corpus_parallel"]
    base_dir = ART / "corpus_continuation_verified_20261025/artifacts/corpus_saved"
    proof = json.loads((base_dir / "verification.json").read_text())
    partitions = json.loads((base_dir / "partitions.json").read_text())
    assert file_sha(base_dir / "verification.json") == policy["verification_sha256"]
    assert file_sha(base_dir / "partitions.json") == policy["partitions_sha256"]
    assert proof["all_files_verified"] and proof["processed_issues"] == 2387
    plan = json.loads(run.PLAN.read_text())
    assert digest(plan) == proof["merge_plan_sha256"]
    retained, newly_processed = set(partitions["retained_tasks"]), set()
    assert len(retained) == 2387
    api = KaggleApi()
    api.authenticate()
    rows, examples = {}, 0
    for index, (kind, observation) in enumerate(sorted(observed["jobs"].items())):
        version = observation["version"]
        status = observation["after"]["status"]["status"]
        assert observation["after"]["latest_version"] == version
        assert observation["before"]["version_status"]["status"] == status
        log = observation["log"]
        assert file_sha(Path(log["path"])) == log["sha256"]
        group = partitions["groups"][index]
        row = {"version": version, "status": status, "assigned_issues": len(group["task_ids"])}
        rows[kind] = row
        if status in {"RUNNING", "QUEUED"}:
            assert kind == "data_worker_001"
            assert log["task_ids"] == group["task_ids"][: log["task_result_count"]]
            row.update(
                outcome="active_unsaved",
                saved_processed_issues=0,
                unsaved_log_task_results=log["task_result_count"],
                unsaved_log_teacher_examples=log["teacher_examples"],
                counts_added_to_total=False,
                last_task_result=log["last_task_result"],
                last_stages=log["last_stages"],
            )
            continue
        if status == "CANCEL_ACKNOWLEDGED":
            inventory = observation["before"]["output_inventory"]
            assert not inventory["files"] and not inventory["has_more"]
            assert log["task_ids"] == group["task_ids"][: log["task_result_count"]]
            row.update(
                outcome="cancelled_without_published_output",
                failure_message=observation["after"]["status"].get("failureMessage"),
                saved_processed_issues=0,
                unsaved_log_task_results=log["task_result_count"],
                unsaved_log_teacher_examples=log["teacher_examples"],
                counts_added_to_total=False,
            )
            continue
        assert status == "COMPLETE"
        docs = observation["documents"]
        manifest = docs["input_manifest.json"]["value"]
        partition = docs["partition_manifest.json"]["value"]
        diagnostics = docs["diagnostics.json"]["value"]
        for name, item in docs.items():
            assert file_sha(DEST / f"{kind}-v{version}/artifacts/corpus" / name) == item["sha256"]
            if name != "input_manifest.json":
                assert manifest["files"][name] == item["sha256"]
        assert (
            partition
            == manifest["partition"]
            == {
                **group,
                "base_manifest_sha256": proof["manifest_sha256"],
                "plan_sha256": policy["plan_sha256"],
                "global_expected_issues": 5219,
                "base_processed_issues": 2387,
            }
        )
        runtime = config["runtime"]["kaggle"][kind]
        source = next(
            x["source"]
            for x in runtime["bootstrap_dependency_files"]
            if x["destination"] == "config.yaml"
        )
        assert manifest["config_sha256"] == file_sha(run.chain.repair.execution.ROOT / source)
        assert manifest["files"]["split_manifest.json"] == plan["split_file_sha256"]
        assert digest(manifest["source_manifest"]) == plan["input_sha256"]
        assert manifest["revision"] == plan["revision"]
        count = manifest["processed_issues"]
        assert manifest["expected_issues"] == len(group["task_ids"])
        assert not manifest["execution_finished"] and log["partial_save_message"]
        sealed = {
            p.split("/")[1]
            for p in manifest["files"]
            if p.startswith("task_audits/") and p.endswith("/issue_checkpoint.json")
        }
        assert len(sealed) == count == log["task_result_count"]
        assert log["task_ids"] == group["task_ids"][:count]
        assert sealed == set(log["task_ids"])
        assert not sealed & retained and not sealed & newly_processed
        teachers = sum(diagnostics["example_counts"].values())
        assert teachers == log["teacher_examples"]
        assert sum(diagnostics["eligible_counts"].values()) == log["environment_verified"]
        selected = {}
        for issue in dict.fromkeys(log["task_ids"][:1] + log["task_ids"][-1:]):
            name = f"task_audits/{issue}/issue_checkpoint.json"
            checkpoint, sha = read_with_deadline(
                lambda observation=observation, version=version, name=name, kind=kind: (
                    run.chain.repair.fetch_json(
                        api,
                        observation["kernel"],
                        version,
                        "artifacts/corpus/" + name,
                        DEST / f"{kind}-v{version}",
                    )
                ),
                90,
            )
            assert sha == manifest["files"][name]
            assert checkpoint["contract"]["source"] == file_sha(EXP / f"{EXP.name}_{kind}.py")
            assert checkpoint["contract"]["input"] == digest(manifest["source_manifest"])
            assert all(
                manifest["files"][f"task_audits/{issue}/{p}"] == h
                for p, h in checkpoint["files"].items()
            )
            selected[issue] = sha
        newly_processed |= sealed
        examples += teachers
        row.update(
            outcome="partial_corpus_saved",
            saved_processed_issues=count,
            remaining_issues=len(group["task_ids"]) - count,
            teacher_examples=teachers,
            example_counts=diagnostics["example_counts"],
            environment_verified=log["environment_verified"],
            manifest_sha256=docs["input_manifest.json"]["sha256"],
            manifest_declared_files=len(manifest["files"]),
            selected_checkpoints=selected,
            all_output_files_reverified_after_publication=False,
            deadline_events=log["deadline_events"],
            failure_reasons=log["failure_reasons"],
        )
    metrics = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]
    runner = metrics["runner"]
    proc = Path("/proc") / str(runner["process_id"])
    command = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode() if proc.exists() else ""
    local = {
        "runner": runner,
        "pid_exists": proc.exists(),
        "matches_controller": runner["entrypoint"] in command,
        "locks": {},
    }
    for path in (run.LOCK, run.chain.LOCK, ART / "execution.lock"):
        with path.open("a+") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                local["locks"][str(path)] = True
            else:
                local["locks"][str(path)] = False
                fcntl.flock(stream, fcntl.LOCK_UN)
    assert (
        runner["state"] == "finished"
        and not local["matches_controller"]
        and not any(local["locks"].values())
    )
    report = {
        "at_jst": run.chain.now(),
        "workers": rows,
        "base_processed_issues": len(retained),
        "base_teacher_examples": proof["teacher_examples"],
        "new_saved_processed_issues": len(newly_processed),
        "new_saved_teacher_examples": examples,
        "published_processed_issues": len(retained | newly_processed),
        "published_teacher_examples": proof["teacher_examples"] + examples,
        "remaining_issues": 5219 - len(retained | newly_processed),
        "expected_issues": 5219,
        "retained_count_added_once": True,
        "unsaved_counts_excluded": True,
        "new_output_files_all_reverified": False,
        "local_processes": local,
        "observation": str(OBS),
        "remote_mutations": False,
        "recurring_automation": "PAUSED",
    }
    run.chain.repair.execution.save(OUT, report)
    evidence = {
        "execution.corpus_parallel.round3_assessment_20261025": str(OUT),
        "execution.corpus_parallel.phase": "four_outputs_saved_worker001_active",
        "execution.corpus_parallel.published_processed_issues": report[
            "published_processed_issues"
        ],
        "execution.corpus_parallel.published_teacher_examples": report[
            "published_teacher_examples"
        ],
        "execution.corpus_parallel.remaining_issues": report["remaining_issues"],
    }
    for kind, row in rows.items():
        evidence[f"execution.jobs.{kind}.{row['version']}.end_observation"] = row
    run.chain.repair.execution.record(evidence, status="running")
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
