"""Prepare four new, disjoint continuations without overwriting verified source outputs."""

# ruff: noqa: I001
import ast
import copy
import json
from pathlib import Path

import jupytext
import yaml

import build_experiment as build
import run_corpus_four_20261025 as run
from corpus_parallel import parallel_config_digest, partition_corpus_tasks
from data_pipeline import digest, file_sha

EXP, ART = run.EXP, run.ART
execution = run.old.chain.repair.execution
ROOT = execution.ROOT
KINDS = tuple(f"data_round5_{i:03d}" for i in range(1, 5))
PLAN_PATH = ART / "teacher_remaining_plan_20261026.json"


def replace_function(source, replacement):
    tree = ast.parse(source)
    node = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == "select_corpus_partition"
    )
    lines = source.splitlines(keepends=True)
    return (
        "".join(lines[: node.lineno - 1]) + replacement + "\n" + "".join(lines[node.end_lineno :])
    )


def build_plan():
    audit = json.loads((ART / "corpus_verify_round5_run_20261026.json").read_text())
    assert audit["phase"] == "complete" and audit["version"] == 1
    proof_path = (
        ART / "corpus_verify_round5_output_20261026/artifacts/output_verification/verification.json"
    )
    assert file_sha(proof_path) == audit["proof_sha256"]
    proof = json.loads(proof_path.read_text())
    verified_plan = json.loads((ART / "corpus_verify_round5_plan_20261026.json").read_text())
    assert digest(verified_plan) == proof["plan_sha256"] and proof["all_files_verified"]
    base_root = ART / "corpus_four_verified_20261025/artifacts/corpus_saved"
    base_proof = json.loads((base_root / "verification.json").read_text())
    base_partition = json.loads((base_root / "partitions.json").read_text())
    assert base_proof["all_files_verified"]
    assert (
        file_sha(base_root / "verification.json")
        == "2c523ea6a7a4fdbb8b59b9b4f8c3981a5cd9cb311a6d5ca9aa2436f50ebefd8d"
    )
    assert file_sha(base_root / "partitions.json") == base_proof["partitions_sha256"]
    assert len(base_partition["retained_tasks"]) == len(verified_plan["retained_tasks"]) == 3107
    assert set(base_partition["retained_tasks"]) == set(verified_plan["retained_tasks"])
    retained = verified_plan["retained_tasks"] + [
        i for s in proof["source_receipts"] for i in s["task_ids"]
    ]
    reserved = ["http-apis__hydrus-590", "http-apis__hydrus-591"]
    tasks = [{"instance_id": i} for i in verified_plan["all_task_ids"]]
    partition = partition_corpus_tasks(tasks, retained, 4, reserved)
    assert len(retained) == 3727 and partition["remaining_issues"] == 1490
    assert [len(g["task_ids"]) for g in partition["groups"]] == [373, 373, 372, 372]
    assert proof["published_teacher_examples"] == 1549
    plan = {
        "authorization": "2026-10-26 user: 残りの課題は進めないんですか？",
        "source_outputs_kept_intact": True,
        "verification_kernel": audit["kernel"],
        "verification_version": 1,
        "verification_plan_sha256": proof["plan_sha256"],
        "base_preservation": {
            "kernel": "kentookumura/exp005-corpus-round4-preserve",
            "version": 1,
            "manifest_sha256": base_proof["manifest_sha256"],
            "verification_sha256": file_sha(base_root / "verification.json"),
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
        "processed_issues": 3727,
        "teacher_examples": 1549,
        "expected_issues": 5219,
        "worker_count": 4,
        "reserved_tasks": reserved,
        "reservation_reason": (
            "Hydrus diagnostic v1 remains active; both tasks remain unprocessed "
            "and must be resumed later."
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
    assert not PLAN_PATH.exists(), "Already prepared; do not overwrite packages"
    config = execution.config()
    original = copy.deepcopy(config)
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["data_worker_005"])
    frozen_path = ROOT / next(
        i["source"]
        for i in runtime["bootstrap_dependency_files"]
        if i["destination"] == "config.yaml"
    )
    template_config = yaml.safe_load(frozen_path.read_text())
    entry, partition = build_plan()
    entry["consumer_config_sha256"] = parallel_config_digest(template_config)
    original_source = EXP / f"{EXP.name}_data_worker_005.py"
    source = original_source.read_text()
    replacement_source = (EXP / "corpus_verified_partition.py").read_text()
    node = next(
        n
        for n in ast.parse(replacement_source).body
        if isinstance(n, ast.FunctionDef) and n.name == "select_corpus_partition"
    )
    source = replace_function(source, ast.get_source_segment(replacement_source, node))
    snapshots = {}
    for i in range(1, 6):
        kind = f"data_worker_{i:03d}"
        for suffix in ("py", "ipynb"):
            path = EXP / f"{EXP.name}_{kind}.{suffix}"
            snapshots[str(path)] = file_sha(path)
    for index, kind in enumerate(KINDS):
        new_runtime = copy.deepcopy(runtime)
        new_runtime["kernel_id"] = f"kentookumura/exp005-teacher-round5-{index + 1:03d}"
        new_runtime["kernel_sources"] = [
            i
            for i in runtime["kernel_sources"]
            if i != "kentookumura/exp005-corpus-round4-preserve"
        ] + [entry["plan"]["verification_kernel"]]
        new_runtime["bootstrap_files"] = [f"{EXP.name}_{kind}.py"]
        asset = EXP / "assets" / f"{kind}_20261026.yaml"
        new_runtime["bootstrap_dependency_files"] = [
            {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"}
        ]
        config["runtime"]["kaggle"][kind] = new_runtime
        config["experiment"]["notebooks"].append(kind)
        frozen = copy.deepcopy(template_config)
        frozen["external_data"]["corpus_parallel"] = copy.deepcopy(entry)
        frozen["runtime"]["kaggle"][kind] = copy.deepcopy(new_runtime)
        assert parallel_config_digest(frozen) == entry["consumer_config_sha256"]
        asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
        new_source = source.replace(
            "select_corpus_partition(PARTITION_CONFIG, SPLIT, 3)",
            f"select_corpus_partition(PARTITION_CONFIG, SPLIT, {index})",
        )
        new_source = new_source.replace(f"{EXP.name}_data_worker_005.py", f"{EXP.name}_{kind}.py")
        assert not (EXP / f"{EXP.name}_{kind}.py").exists()
        build.write_notebook(kind, [new_source])
        path = EXP / f"{EXP.name}_{kind}.py"
        jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    for i in range(1, 6):
        kind = f"data_worker_{i:03d}"
        assert config["runtime"]["kaggle"][kind] == original["runtime"]["kaggle"][kind]
    assert all(file_sha(Path(p)) == sha for p, sha in snapshots.items())
    execution.write_config(config)
    execution.save(
        PLAN_PATH,
        {
            "entry": entry,
            "partition": partition,
            "kinds": KINDS,
            "protected_source_files": snapshots,
            "worker_template_sha256": file_sha(original_source),
            "template_config": str(frozen_path),
        },
    )
    print(
        json.dumps(
            {
                "plan": str(PLAN_PATH),
                "remaining_assigned": 1490,
                "reserved": 2,
                "groups": [373, 373, 372, 372],
            }
        )
    )


if __name__ == "__main__":
    main()
