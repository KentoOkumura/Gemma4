"""A receipt-based continuation must exclude every saved or reserved task."""

import ast
import copy
import importlib
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    module = importlib.import_module("corpus_verified_partition")
    parallel = importlib.import_module("corpus_parallel")
    p = importlib.import_module("data_pipeline")
    split = {"tasks": [{"instance_id": str(i)} for i in range(12)]}
    receipt = {
        "kernel": "owner/source",
        "version": 2,
        "manifest_sha256": "manifest",
        "processed_issues": 2,
        "teacher_examples": 1,
        "task_ids": ["2", "3"],
        "all_files_verified": True,
        "manifest_itself_verified": True,
    }
    proof = {
        "all_files_verified": True,
        "source_receipts": [receipt],
        "plan_sha256": "verification_plan",
        "retained_processed_issues": 2,
        "published_processed_issues": 4,
        "published_teacher_examples": 2,
    }
    proof_path = tmp_path / "audit/artifacts/output_verification/verification.json"
    p.save_json(proof_path, proof)
    partition = parallel.partition_corpus_tasks(split["tasks"], ["0", "1", "2", "3"], 3, ["4"])
    plan = {
        "verification_kernel": "owner/audit",
        "base_retained_tasks": ["0", "1"],
        "base_retained_task_ids_sha256": p.digest(["0", "1"]),
        "worker_count": 3,
        "reserved_tasks": ["4"],
        "verification_plan_sha256": "verification_plan",
        "verified_sources": [
            {
                k: receipt[k]
                for k in (
                    "kernel",
                    "version",
                    "manifest_sha256",
                    "processed_issues",
                    "teacher_examples",
                )
            }
        ],
        "processed_issues": 4,
        "teacher_examples": 2,
        "expected_issues": 12,
        "task_order_sha256": partition["task_order_sha256"],
        "base_preservation": {"version": 1},
    }
    config = {"runtime": {}, "experiment": {}, "external_data": {}}
    config["external_data"]["corpus_parallel"] = {
        "plan": plan,
        "plan_sha256": p.digest(plan),
        "input_root": str(tmp_path),
        "verification_sha256": p.file_sha(proof_path),
        "partitions_sha256": p.digest(partition),
        "consumer_config_sha256": parallel.parallel_config_digest(config),
    }
    return module, p, config, split, proof, proof_path


def test_saved_reserved_and_active_are_disjoint_and_cover_all(case):
    module, _, config, split, _, path = case
    before = path.read_bytes()
    groups = [module.select_corpus_partition(config, split, i)[0] for i in range(3)]
    ids = [task["instance_id"] for group in groups for task in group]
    assert ids == [str(i) for i in range(5, 12)]
    assert [len(group) for group in groups] == [3, 2, 2]
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "change", ["content", "version", "overlap", "unverified", "order", "assignment"]
)
def test_invalid_receipt_or_partition_fails_closed(case, change):
    module, p, config, split, proof, path = case
    entry = config["external_data"]["corpus_parallel"]
    if change == "content":
        path.write_text("{}")
        expected = "receipt_missing"
    elif change == "order":
        split["tasks"].reverse()
        expected = "provenance"
    elif change == "assignment":
        entry["partitions_sha256"] = "wrong"
        expected = "provenance"
    else:
        if change == "version":
            proof["source_receipts"][0]["version"] = 3
        elif change == "overlap":
            proof["source_receipts"][0]["task_ids"][0] = "0"
        else:
            proof["source_receipts"][0]["all_files_verified"] = False
        p.save_json(path, proof)
        entry["verification_sha256"] = p.file_sha(path)
        expected = "identity_invalid" if change == "overlap" else "provenance"
    with pytest.raises(ValueError, match=expected):
        module.select_corpus_partition(config, split, 0)


@pytest.mark.parametrize(
    "round_number,date,remaining", [(5, "20261026", 1490), (6, "20261029", 698)]
)
def test_new_workers_preserve_teacher_and_input_validation_logic(
    monkeypatch, round_number, date, remaining
):
    monkeypatch.syspath_prepend(str(EXP))
    parallel = importlib.import_module("corpus_parallel")
    source_path = EXP / f"{EXP.name}_data_worker_005.py"
    source_defs = {
        n.name: ast.dump(n, include_attributes=False)
        for n in ast.parse(source_path.read_text()).body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    root = EXP.parents[1]
    old_runtime = config["runtime"]["kaggle"]["data_worker_005"]
    template_path = root / next(
        i["source"]
        for i in old_runtime["bootstrap_dependency_files"]
        if i["destination"] == "config.yaml"
    )
    template = yaml.safe_load(template_path.read_text())
    for i in range(1, 5):
        kind = f"data_round{round_number}_{i:03d}"
        path = EXP / f"{EXP.name}_{kind}.py"
        # The checkpoint's source-file hash must refer to this new notebook.
        # Normalize that filename only; compare every function's remaining AST.
        tree = ast.parse(path.read_text().replace(path.name, source_path.name))
        definitions = {
            n.name: ast.dump(n, include_attributes=False)
            for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        }
        assert definitions.keys() == source_defs.keys()
        assert {k: v for k, v in definitions.items() if k != "select_corpus_partition"} == {
            k: v for k, v in source_defs.items() if k != "select_corpus_partition"
        }
        frozen = yaml.safe_load((EXP / "assets" / f"{kind}_{date}.yaml").read_text())
        assert parallel.parallel_config_digest(frozen) == parallel.parallel_config_digest(template)
        runtime = copy.deepcopy(config["runtime"]["kaggle"][kind])
        for key in ("kernel_id", "kernel_sources", "bootstrap_files", "bootstrap_dependency_files"):
            runtime.pop(key)
        assert runtime == {
            k: v
            for k, v in old_runtime.items()
            if k
            not in {"kernel_id", "kernel_sources", "bootstrap_files", "bootstrap_dependency_files"}
        }
        assert f"{EXP.name}_{kind}.py" in path.read_text()
        assert f"select_corpus_partition(PARTITION_CONFIG, SPLIT, {i - 1})" in path.read_text()
    plan = frozen["external_data"]["corpus_parallel"]["plan"]
    assert (
        plan["expected_issues"] - plan["processed_issues"] - len(plan["reserved_tasks"])
        == remaining
    )
