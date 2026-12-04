"""Prepare four independent continuations from the verified round5 output sets."""

# ruff: noqa: I001
import ast
import copy
import json
from pathlib import Path

import jupytext
import yaml

import build_experiment as build
import build_remaining_20261026 as previous
from corpus_parallel import parallel_config_digest, partition_corpus_tasks
from data_pipeline import digest, file_sha

EXP, ART, ROOT, execution = previous.EXP, previous.ART, previous.ROOT, previous.execution
KINDS = tuple(f"data_round6_{i:03d}" for i in range(1, 5))
PLAN_PATH = ART / "teacher_remaining_plan_20261029.json"


def build_plan():
    audit = json.loads((ART / "corpus_verify_round6_run_20261029.json").read_text())
    proof_path = (
        ART / "corpus_verify_round6_output_20261029/artifacts/output_verification/verification.json"
    )
    verified_plan = json.loads((ART / "corpus_verify_round6_plan_20261029.json").read_text())
    prior = json.loads((ART / "teacher_remaining_plan_20261026.json").read_text())
    proof = json.loads(proof_path.read_text())
    assert audit["phase"] == "complete" and audit["version"] == 1
    assert file_sha(proof_path) == audit["proof_sha256"]
    assert proof["all_files_verified"] and proof["plan_sha256"] == digest(verified_plan)
    assert proof["retained_processed_issues"] == len(verified_plan["retained_tasks"]) == 3727
    assert verified_plan["retained_tasks"] == prior["partition"]["retained_tasks"]
    assert (proof["published_processed_issues"], proof["published_teacher_examples"]) == (
        4518,
        1865,
    )
    for spec, receipt in zip(verified_plan["sources"], proof["source_receipts"], strict=True):
        assert all(
            receipt[k] == spec[k]
            for k in ("kernel", "version", "manifest_sha256", "task_ids", "teacher_examples")
        )
        assert receipt["all_files_verified"] and receipt["manifest_itself_verified"]
    retained = verified_plan["retained_tasks"] + [
        issue for receipt in proof["source_receipts"] for issue in receipt["task_ids"]
    ]
    reserved = [f"http-apis__hydrus-{i}" for i in (590, 591, 593)]
    tasks = [{"instance_id": issue} for issue in verified_plan["all_task_ids"]]
    partition = partition_corpus_tasks(tasks, retained, len(KINDS), reserved)
    assert partition["remaining_issues"] == 698
    assert [len(g["task_ids"]) for g in partition["groups"]] == [175, 175, 174, 174]
    plan = {
        "authorization": "2026-10-29 user: 並行して進められるものがあれば進めてください",
        "source_outputs_kept_intact": True,
        "verification_kernel": audit["kernel"],
        "verification_version": 1,
        "verification_plan_sha256": proof["plan_sha256"],
        "base_preservation": prior["entry"]["plan"]["base_preservation"],
        "prior_verification": {
            "kernel": prior["entry"]["plan"]["verification_kernel"],
            "version": 1,
            "verification_sha256": prior["entry"]["verification_sha256"],
            "plan_sha256": prior["entry"]["plan"]["verification_plan_sha256"],
            "verified_sources": prior["entry"]["plan"]["verified_sources"],
        },
        "base_retained_tasks": verified_plan["retained_tasks"],
        "base_retained_task_ids_sha256": digest(verified_plan["retained_tasks"]),
        "verified_sources": [
            {
                k: r[k]
                for k in (
                    "kernel",
                    "version",
                    "manifest_sha256",
                    "processed_issues",
                    "teacher_examples",
                )
            }
            for r in proof["source_receipts"]
        ],
        "processed_issues": 4518,
        "teacher_examples": 1865,
        "expected_issues": 5219,
        "worker_count": len(KINDS),
        "reserved_tasks": reserved,
        "reservation_reason": (
            "Hydrus v2 finished its tests in the log, but the backend cancelled the session; "
            "its publication and cancellation require separate assessment. "
            "These three tasks remain unprocessed and are not excluded from the experiment."
        ),
        "task_order_sha256": partition["task_order_sha256"],
    }
    entry = {
        "plan": plan,
        "plan_sha256": digest(plan),
        "input_root": "/kaggle/input",
        "verification_sha256": file_sha(proof_path),
        "partitions_sha256": digest(partition),
    }
    return entry, partition


def main():
    assert not PLAN_PATH.exists(), "Already prepared; inspect rather than replacing"
    config = execution.config()
    original = copy.deepcopy(config)
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["data_round5_001"])
    frozen_path = ROOT / next(
        i["source"]
        for i in runtime["bootstrap_dependency_files"]
        if i["destination"] == "config.yaml"
    )
    template = yaml.safe_load(frozen_path.read_text())
    entry, partition = build_plan()
    entry["consumer_config_sha256"] = parallel_config_digest(template)
    template_source = EXP / f"{EXP.name}_data_round5_001.py"
    source = template_source.read_text()
    snapshots = {}
    protected_kinds = (
        [f"data_worker_{i:03d}" for i in range(1, 6)]
        + [f"data_round5_{i:03d}" for i in range(1, 5)]
        + ["hydrus_diagnostic", "corpus_verify_round6"]
    )
    for kind in protected_kinds:
        for suffix in ("py", "ipynb"):
            path = EXP / f"{EXP.name}_{kind}.{suffix}"
            snapshots[str(path)] = file_sha(path)
        for item in config["runtime"]["kaggle"][kind].get("bootstrap_dependency_files", []):
            path = ROOT / item["source"]
            snapshots[str(path)] = file_sha(path)
    definitions = {
        n.name: ast.dump(n, include_attributes=False)
        for n in ast.parse(source).body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    for index, kind in enumerate(KINDS):
        new_runtime = copy.deepcopy(runtime)
        new_runtime["kernel_id"] = f"kentookumura/exp005-teacher-round6-{index + 1:03d}"
        new_runtime["kernel_sources"] = [
            k for k in runtime["kernel_sources"] if k != "kentookumura/exp005-corpus-round5-verify"
        ] + [entry["plan"]["verification_kernel"]]
        new_runtime["bootstrap_files"] = [f"{EXP.name}_{kind}.py"]
        asset = EXP / "assets" / f"{kind}_20261029.yaml"
        assert not asset.exists() and not (EXP / f"{EXP.name}_{kind}.py").exists()
        new_runtime["bootstrap_dependency_files"] = [
            {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"}
        ]
        config["runtime"]["kaggle"][kind] = new_runtime
        config["experiment"]["notebooks"].append(kind)
        frozen = copy.deepcopy(template)
        frozen["external_data"]["corpus_parallel"] = copy.deepcopy(entry)
        frozen["runtime"]["kaggle"][kind] = copy.deepcopy(new_runtime)
        assert parallel_config_digest(frozen) == entry["consumer_config_sha256"]
        asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
        new_source = source.replace(
            "select_corpus_partition(PARTITION_CONFIG, SPLIT, 0)",
            f"select_corpus_partition(PARTITION_CONFIG, SPLIT, {index})",
        ).replace(template_source.name, f"{EXP.name}_{kind}.py")
        normalized = new_source.replace(f"{EXP.name}_{kind}.py", template_source.name)
        assert {
            n.name: ast.dump(n, include_attributes=False)
            for n in ast.parse(normalized).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        } == definitions
        build.write_notebook(kind, [new_source])
        path = EXP / f"{EXP.name}_{kind}.py"
        jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    assert all(
        config["runtime"]["kaggle"][k] == original["runtime"]["kaggle"][k] for k in protected_kinds
    )
    assert all(file_sha(Path(p)) == sha for p, sha in snapshots.items())
    execution.write_config(config)
    execution.save(
        PLAN_PATH,
        {
            "entry": entry,
            "partition": partition,
            "kinds": KINDS,
            "protected_source_files": snapshots,
            "worker_template_sha256": file_sha(template_source),
            "template_config": str(frozen_path),
        },
    )
    print(
        json.dumps(
            {
                "plan": str(PLAN_PATH),
                "remaining_assigned": 698,
                "reserved": 3,
                "groups": [175, 175, 174, 174],
            }
        )
    )


if __name__ == "__main__":
    main()
