"""Read only bounded, version-pinned Hydrus output metadata and all three checkpoints."""

# ruff: noqa: I001
import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_hydrus_teacher_20261030 as run
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha

OUT = run.ART / "hydrus_teacher_completion_20261030.json"
DEST = run.ART / "hydrus_teacher_output_20261030"


def main():
    job = json.loads(run.STATE.read_text())
    prepared = run.assert_prepared()
    _, partition = run.setup.build_plan()
    group = partition["groups"][0]
    latest = job["latest"]
    assert file_sha(Path(latest["log"]["path"])) == latest["log"]["sha256"]
    assert job["version"] == 1 and latest["observation"]["matches_latest_version"]
    assert latest["observation"]["version_status"]["status"] == "COMPLETE"
    rows = latest["task_results"]
    assert [row["instance_id"] for row in rows] == group["task_ids"]
    api = KaggleApi()
    api.authenticate()
    documents = {}

    def fetch(name):
        value, sha = read_with_deadline(
            lambda: run.chain.repair.fetch_json(
                api, job["kernel"], 1, "artifacts/corpus/" + name, DEST
            ),
            90,
        )
        documents[name] = {"path": str(DEST / "artifacts/corpus" / name), "sha256": sha}
        return value, sha

    manifest, manifest_sha = fetch("input_manifest.json")
    diagnostics, diagnostics_sha = fetch("diagnostics.json")
    partition_doc, partition_sha = fetch("partition_manifest.json")
    assert manifest["files"]["diagnostics.json"] == diagnostics_sha
    assert manifest["files"]["partition_manifest.json"] == partition_sha
    assert partition_doc == manifest["partition"]
    assert all(partition_doc[k] == v for k, v in group.items())
    assert manifest["config_sha256"] == prepared["config_sha256"]
    assert manifest["execution_finished"] is True
    assert manifest["expected_issues"] == manifest["processed_issues"] == len(rows) == 3
    sealed = {
        p.split("/")[1]
        for p in manifest["files"]
        if p.startswith("task_audits/") and p.endswith("/issue_checkpoint.json")
    }
    assert sealed == set(group["task_ids"]) and not sealed & set(partition["retained_tasks"])
    teachers = sum(diagnostics["example_counts"].values())
    assert teachers == sum(row["teacher_examples"] for row in rows)
    assert sum(diagnostics["eligible_counts"].values()) == sum(
        row["environment_verified"] for row in rows
    )
    contracts = {}
    for issue in group["task_ids"]:
        name = f"task_audits/{issue}/issue_checkpoint.json"
        checkpoint, sha = fetch(name)
        assert manifest["files"][name] == sha
        assert checkpoint["contract"]["source"] == job["source_sha256"]
        assert checkpoint["contract"]["input"] == digest(manifest["source_manifest"])
        assert all(
            manifest["files"][f"task_audits/{issue}/{p}"] == h
            for p, h in checkpoint["files"].items()
        )
        contracts[issue] = {k: v for k, v in checkpoint["contract"].items() if k != "task"}
    assert all(c == next(iter(contracts.values())) for c in contracts.values())
    result = {
        "at_jst": run.chain.now(),
        "kernel": job["kernel"],
        "version": 1,
        "status": latest["observation"]["version_status"],
        "log": latest["log"],
        "task_results": rows,
        "documents": documents,
        "manifest_sha256": manifest_sha,
        "declared_files": len(manifest["files"]),
        "published_processed_issues": 3,
        "published_teacher_examples": teachers,
        "diagnostics": diagnostics,
        "contract": next(iter(contracts.values())),
        "execution_finished": True,
        "base_fully_verified_processed_issues": 5216,
        "base_teacher_examples": 2139,
        "total_published_processed_issues": 5219,
        "total_published_teacher_examples": 2139 + teachers,
        "remaining_task_ids": [],
        "all_files_reverified": False,
        "remote_mutations": [],
        "automation_status": "PAUSED",
    }
    run.execution.save(OUT, result)
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in {"documents", "diagnostics", "contract"}}
        )
    )


if __name__ == "__main__":
    main()
