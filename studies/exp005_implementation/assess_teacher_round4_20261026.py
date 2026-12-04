"""Reconcile published output receipts without counting cancelled versions or starting jobs."""

# ruff: noqa: I001
import fcntl
import json
from pathlib import Path

import yaml
import run_corpus_four_20261025 as run
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha

EXP, ART = run.EXP, run.ART
OBS = ART / "teacher_round4_observation_20261026.json"
OUT = ART / "teacher_round4_assessment_20261026.json"
DEST = ART / "teacher_round4_outputs_20261026"


def events(path):
    result = []
    for line in Path(path).read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            result.append(event)
    return result


def main():
    assert not OUT.exists()
    observed = json.loads(OBS.read_text())
    assert observed.get("finished_at_jst")
    config = run.old.chain.repair.execution.config()
    root = run.old.chain.repair.execution.ROOT
    base_dir = ART / "corpus_four_verified_20261025/artifacts/corpus_saved"
    proof = json.loads((base_dir / "verification.json").read_text())
    partitions = json.loads((base_dir / "partitions.json").read_text())
    policy = config["external_data"]["corpus_parallel"]
    assert file_sha(base_dir / "verification.json") == policy["verification_sha256"]
    assert file_sha(base_dir / "partitions.json") == policy["partitions_sha256"]
    assert proof["all_files_verified"] and proof["processed_issues"] == 3107
    retained, newly_processed = set(partitions["retained_tasks"]), set()
    api = run.KaggleApi()
    api.authenticate()
    rows, examples = {}, 0
    for kind, observation in sorted(observed["jobs"].items()):
        version = observation["version"]
        status = observation["after"]["status"]["status"]
        assert observation["after"]["latest_version"] == version
        assert observation["before"]["version_status"]["status"] == status
        log = observation["log"]
        assert file_sha(Path(log["path"])) == log["sha256"]
        runtime = config["runtime"]["kaggle"][kind]
        source = next(
            x["source"]
            for x in runtime["bootstrap_dependency_files"]
            if x["destination"] == "config.yaml"
        )
        frozen_config = yaml.safe_load((root / source).read_text())
        frozen_policy = frozen_config["external_data"]["corpus_parallel"]
        if kind == "data_worker_001":
            group_dir = ART / "corpus_continuation_verified_20261025/artifacts/corpus_saved"
            groups = json.loads((group_dir / "partitions.json").read_text())
            group = groups["groups"][0]
            assert group["task_ids"] == partitions["reserved_tasks"]
        else:
            group_dir = base_dir
            groups = partitions
            group = groups["groups"][int(kind[-3:]) - 2]
        assert file_sha(group_dir / "partitions.json") == frozen_policy["partitions_sha256"]
        all_events = events(log["path"])
        row = {
            "version": version,
            "status": status,
            "assigned_issues": len(group["task_ids"]),
            "last_events": all_events[-8:],
            "log": log["path"],
            "log_sha256": log["sha256"],
        }
        rows[kind] = row
        assert log["task_ids"] == group["task_ids"][: log["task_result_count"]]
        if status == "CANCEL_ACKNOWLEDGED":
            inventory = observation["before"]["output_inventory"]
            assert not inventory["files"] and not inventory["has_more"]
            prior = ART / "corpus_four_logs_cancellation_20261025/data_worker_005-v8.log"
            row.update(
                outcome="cancelled_without_published_output",
                failure_message=observation["after"]["status"].get("failureMessage"),
                saved_processed_issues=0,
                unsaved_log_task_results=log["task_result_count"],
                unsaved_log_teacher_examples=log["teacher_examples"],
                published_output_files=0,
                counts_added_to_total=False,
                direct_cancellation_cause="unconfirmed",
                prior_version_last_events=events(prior)[-8:],
                same_last_event_as_v8=all_events[-1] == events(prior)[-1],
                additional_retry_authorized=False,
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
                "base_manifest_sha256": frozen_policy["plan"]["source_manifest_sha256"],
                "plan_sha256": frozen_policy["plan_sha256"],
                "global_expected_issues": 5219,
                "base_processed_issues": frozen_policy["plan"]["processed_issues"],
            }
        )
        assert manifest["config_sha256"] == file_sha(root / source)
        sealed = {
            p.split("/")[1]
            for p in manifest["files"]
            if p.startswith("task_audits/") and p.endswith("/issue_checkpoint.json")
        }
        count = manifest["processed_issues"]
        assert len(sealed) == count == log["task_result_count"]
        assert sealed == set(log["task_ids"])
        assert not sealed & retained and not sealed & newly_processed
        assert manifest["expected_issues"] == len(group["task_ids"])
        assert not manifest["execution_finished"] and log["partial_save_message"]
        teachers = sum(diagnostics["example_counts"].values())
        assert teachers == log["teacher_examples"]
        assert sum(diagnostics["eligible_counts"].values()) == log["environment_verified"]
        selected = {}
        for issue in dict.fromkeys(log["task_ids"][:1] + log["task_ids"][-1:]):
            name = f"task_audits/{issue}/issue_checkpoint.json"
            checkpoint, sha = read_with_deadline(
                lambda name=name, observation=observation, kind=kind, version=version: (
                    run.old.chain.repair.fetch_json(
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
        verification = [e for e in all_events if e["stage"] == "input_files_verified"]
        row.update(
            outcome="partial_corpus_saved",
            saved_processed_issues=count,
            remaining_issues=len(group["task_ids"]) - count,
            teacher_examples=teachers,
            example_counts=diagnostics["example_counts"],
            manifest_sha256=docs["input_manifest.json"]["sha256"],
            manifest_declared_files=len(manifest["files"]),
            selected_checkpoints=selected,
            all_output_files_reverified_after_publication=False,
            deadline_events=log["deadline_events"],
            last_input_verification=verification[-1] if verification else None,
        )
    execution_metrics = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]
    runner = execution_metrics["runner"]
    proc = Path("/proc") / str(runner["process_id"])
    command = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode() if proc.exists() else ""
    local = {
        "runner": runner,
        "pid_exists": proc.exists(),
        "matches_controller": runner["entrypoint"] in command,
        "locks": {},
    }
    for path in (run.LOCK, run.old.chain.LOCK, ART / "execution.lock"):
        with path.open("a+") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                local["locks"][str(path)] = "held"
            else:
                local["locks"][str(path)] = "free"
                fcntl.flock(stream, fcntl.LOCK_UN)
    assert runner["state"] == "finished" and not local["matches_controller"]
    assert set(local["locks"].values()) == {"free"}
    run.setup.assert_worker001_unchanged()
    report = {
        "at_jst": run.old.chain.now(),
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
        "worker001_files_config_state_preserved": True,
    }
    run.old.chain.repair.execution.save(OUT, report)
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
