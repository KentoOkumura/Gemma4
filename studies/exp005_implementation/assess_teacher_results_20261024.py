"""Reconcile published partial corpus counts and selected checkpoint hashes."""

# chain initializes experiment imports.
# ruff: noqa: I001
import fcntl
import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha

EXP, ART = chain.EXP, chain.ART
OBSERVATION = ART / "teacher_workers_end_observation_20261024.json"
OUTPUT = ART / "teacher_workers_end_assessment_20261024.json"
DEST = ART / "teacher_workers_end_20261024"


def main():
    assert not OUTPUT.exists()
    observed = json.loads(OBSERVATION.read_text())
    assert observed.get("finished_at_jst")
    config = chain.repair.execution.config()
    policy = config["external_data"]["corpus_parallel"]
    base_dir = ART / "corpus_parallel_saved_v1_20261023/artifacts/corpus_saved"
    partitions = json.loads((base_dir / "partitions.json").read_text())
    base = json.loads((base_dir / "input_manifest.json").read_text())
    proof = json.loads((base_dir / "verification.json").read_text())
    assert file_sha(base_dir / "partitions.json") == policy["partitions_sha256"]
    assert file_sha(base_dir / "input_manifest.json") == proof["manifest_sha256"]
    assert proof["all_files_verified"] and proof["processed_issues"] == 908
    retained = set(partitions["retained_tasks"])
    assert len(retained) == 908
    api = KaggleApi()
    api.authenticate()
    rows, newly_processed, examples = {}, set(), 0
    for index, (kind, observation) in enumerate(sorted(observed["jobs"].items())):
        version = observation["version"]
        assert observation["before"]["version_status"]["status"] == "COMPLETE"
        assert observation["after"]["latest_version"] == observation["after"]["version"] == version
        assert observation["after"]["status"]["status"] == "COMPLETE"
        docs = observation["documents"]
        manifest = docs["input_manifest.json"]["value"]
        partition = docs["partition_manifest.json"]["value"]
        diagnostics = docs["diagnostics.json"]["value"]
        for name, item in docs.items():
            path = DEST / f"{kind}-v{version}" / "artifacts/corpus" / name
            assert file_sha(path) == item["sha256"]
            if name != "input_manifest.json":
                assert manifest["files"][name] == item["sha256"]
        expected = {
            **partitions["groups"][index],
            "base_manifest_sha256": proof["manifest_sha256"],
            "plan_sha256": policy["plan_sha256"],
            "global_expected_issues": 5219,
            "base_processed_issues": 908,
        }
        assert partition == expected == manifest["partition"]
        runtime = config["runtime"]["kaggle"][kind]
        bootstrap = next(
            (
                item["source"]
                for item in runtime.get("bootstrap_dependency_files", [])
                if item["destination"] == "config.yaml"
            ),
            None,
        )
        if bootstrap is not None:
            sent_config = chain.repair.execution.ROOT / bootstrap
        else:
            assert "config.yaml" in runtime["bootstrap_files"]
            sent_config = EXP / "kaggle" / kind / "config.yaml"
        assert manifest["config_sha256"] == file_sha(sent_config), (kind, str(sent_config))
        assert manifest["files"]["split_manifest.json"] == base["files"]["split_manifest.json"]
        assert digest(manifest["source_manifest"]) == digest(base["source_manifest"])
        assert (
            manifest["global_expected_issues"] == 5219 and manifest["revision"] == base["revision"]
        )
        count = manifest["processed_issues"]
        assert not manifest["execution_finished"] and manifest["expected_issues"] == len(
            partition["task_ids"]
        )
        sealed = {
            name.split("/")[1]
            for name in manifest["files"]
            if name.startswith("task_audits/") and name.endswith("/issue_checkpoint.json")
        }
        log = observation["log"]
        assert file_sha(Path(log["path"])) == log["sha256"]
        assert len(sealed) == count == log["task_result_count"]
        assert log["task_ids"] == partition["task_ids"][:count]
        assert sealed == set(log["task_ids"]) and log["partial_save_message"]
        assert not sealed & retained and not sealed & newly_processed
        newly_processed |= sealed
        teachers = sum(diagnostics["example_counts"].values())
        assert teachers == log["teacher_examples"]
        assert sum(diagnostics["eligible_counts"].values()) == log["environment_verified"]
        examples += teachers
        selected = {}
        for issue in dict.fromkeys((log["task_ids"][0], log["task_ids"][-1])):
            name = f"task_audits/{issue}/issue_checkpoint.json"
            checkpoint, sha = read_with_deadline(
                lambda name=name, observation=observation, kind=kind, version=version: (
                    chain.repair.fetch_json(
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
            assert {"audit.json", "examples.json"} <= checkpoint["files"].keys()
            assert all(
                manifest["files"][f"task_audits/{issue}/{file}"] == value
                for file, value in checkpoint["files"].items()
            )
            selected[issue] = {"sha256": sha, "contract": checkpoint["contract"]}
        rows[kind] = {
            "version": version,
            "status": "COMPLETE",
            "outcome": "partial_corpus_saved",
            "processed_issues": count,
            "assigned_issues": manifest["expected_issues"],
            "remaining_issues": manifest["expected_issues"] - count,
            "teacher_examples": teachers,
            "example_counts": diagnostics["example_counts"],
            "environment_verified": log["environment_verified"],
            "manifest_sha256": docs["input_manifest.json"]["sha256"],
            "manifest_declared_files": len(manifest["files"]),
            "selected_checkpoints": selected,
            "all_output_files_reverified_after_publication": False,
        }
        print(
            json.dumps(
                {
                    "kind": kind,
                    **{
                        key: rows[kind][key]
                        for key in (
                            "version",
                            "processed_issues",
                            "assigned_issues",
                            "teacher_examples",
                        )
                    },
                }
            ),
            flush=True,
        )
    metrics = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]
    runner = metrics["runner"]
    proc = Path("/proc") / str(runner["process_id"])
    local = {"runner": runner, "process_exists": proc.exists(), "locks": {}}
    for path in (chain.LOCK, ART / "execution.lock"):
        with path.open("a+") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                local["locks"][str(path)] = True
            else:
                local["locks"][str(path)] = False
                fcntl.flock(stream, fcntl.LOCK_UN)
    assert runner["state"] == "finished" and not proc.exists() and not any(local["locks"].values())
    report = {
        "at_jst": chain.now(),
        "workers": rows,
        "new_processed_issues": len(newly_processed),
        "new_teacher_examples": examples,
        "base_processed_issues": len(retained),
        "base_teacher_examples": proof["teacher_examples"],
        "published_processed_issues": len(retained | newly_processed),
        "expected_issues": 5219,
        "remaining_issues": 5219 - len(retained | newly_processed),
        "published_teacher_examples": proof["teacher_examples"] + examples,
        "retained_count_added_once": True,
        "metadata_log_and_checkpoint_sets_matched": True,
        "new_output_files_all_reverified": False,
        "local_processes": local,
        "recurring_automation": "PAUSED",
        "observation": str(OBSERVATION),
        "additional_push_performed": False,
        "training_started": False,
        "cancelled_worker001_v2_counts_not_included": True,
    }
    chain.repair.execution.save(OUTPUT, report)
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        state = json.loads(chain.STATE.read_text())
        evidence = {
            "execution.corpus_parallel.partial_outputs_20261024": str(OUTPUT),
            "execution.corpus_parallel.phase": "partial_outputs_pending_full_verification",
        }
        for kind, row in rows.items():
            assert state["jobs"][kind]["version"] == row["version"]
            state["jobs"][kind].update(
                phase="partial_saved",
                result_evidence=str(OUTPUT),
                observation=observed["jobs"][kind]["after"],
            )
            evidence[f"execution.jobs.{kind}.{row['version']}.partial_result"] = row
        chain.save(state, phase="partial_outputs_pending_full_verification")
        chain.repair.execution.record(evidence, status="running")
        chain.documents(
            "5本とも正常終了し時間制限前の途中保存。保存manifest・ログ・担当集合を照合。"
            f"新規{len(newly_processed)}課題・教師{examples}例、既存分を一度加えて"
            f"{report['published_processed_issues']}/5219課題・教師{report['published_teacher_examples']}例。"
            "新出力の全ファイル再検証は未実施。定期監視PAUSED",
            "[5本の途中保存結果](artifacts/teacher_workers_end_assessment_20261024.json)を参照し、"
            "Kaggleで新出力の全ファイルと課題契約を検証した後、未処理IDから再開する。学習はまだ開始しない",
        )
    print(
        json.dumps(
            {
                key: value
                for key, value in report.items()
                if key not in {"workers", "local_processes"}
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
