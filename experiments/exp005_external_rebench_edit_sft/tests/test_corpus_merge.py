"""Saved generations must be fully verified before any remaining task is assigned."""

import copy
import importlib
import json
from collections import Counter
from pathlib import Path

import pytest


def verification_plan(plan, split):
    return {
        **plan,
        "retained_tasks": ["task-3"],
        "retained_teacher_examples": 1,
        "all_task_ids": [t["instance_id"] for t in split["tasks"]],
    }


def test_read_only_verification_counts_retained_once(corpus):
    _, p, paths, plan, split = corpus
    verify = importlib.import_module("corpus_verify").verify_generations
    before = {str(f): p.file_sha(f) for root in paths for f in root.rglob("*") if f.is_file()}
    proof = verify(paths, verification_plan(plan, split))
    assert proof["all_files_verified"]
    assert proof["published_processed_issues"] == 5
    assert proof["published_teacher_examples"] == 4
    assert proof["remaining_issues"] == 7
    assert not proof["teacher_generation_started"]
    assert all(p.file_sha(Path(name)) == sha for name, sha in before.items())


def completed_source(corpus):
    _, p, paths, plan, _ = corpus
    spec = plan["sources"][0]
    path = paths[0] / "input_manifest.json"
    manifest = json.loads(path.read_text())
    manifest.update(execution_finished=True, expected_issues=manifest["processed_issues"])
    p.save_json(path, manifest)
    spec.update(
        execution_finished=True,
        expected_issues=manifest["expected_issues"],
        manifest_sha256=p.file_sha(path),
    )
    return path, manifest, spec


def test_completed_and_partial_sources_both_require_full_file_verification(corpus):
    _, _, paths, plan, split = corpus
    completed_source(corpus)
    verify = importlib.import_module("corpus_verify").verify_generations
    proof = verify(paths, verification_plan(plan, split))
    assert proof["all_files_verified"]
    assert proof["new_processed_issues"] == 4 and proof["new_teacher_examples"] == 3


@pytest.mark.parametrize(
    "fault", ["unspecified", "wrong_status", "incomplete", "corrupt", "contract"]
)
def test_completed_source_rejects_status_count_content_or_contract_mismatch(corpus, fault):
    _, p, paths, plan, split = corpus
    path, manifest, spec = completed_source(corpus)
    if fault == "unspecified":
        spec.pop("execution_finished")
    elif fault == "wrong_status":
        spec["execution_finished"] = False
    elif fault == "incomplete":
        manifest["expected_issues"] += 1
        spec["expected_issues"] = manifest["expected_issues"]
        p.save_json(path, manifest)
        spec["manifest_sha256"] = p.file_sha(path)
    elif fault == "corrupt":
        (paths[0] / "train.jsonl").write_text("corrupt")
    else:
        spec["contract"]["source"] = "different"
    verify = importlib.import_module("corpus_verify").verify_generations
    with pytest.raises(ValueError):
        verify(paths, verification_plan(plan, split))


@pytest.mark.parametrize("failure", ["unlisted", "corrupt", "overlap", "split", "source_count"])
def test_read_only_verification_rejects_incomplete_evidence(corpus, failure):
    _, _, paths, plan, split = corpus
    verify = importlib.import_module("corpus_verify").verify_generations
    plan = verification_plan(plan, split)
    if failure == "unlisted":
        (paths[0] / "unexpected.txt").write_text("not in manifest")
    elif failure == "corrupt":
        (paths[0] / "train.jsonl").write_text("corrupt")
    elif failure == "overlap":
        plan["retained_tasks"].append("task-0")
    elif failure == "split":
        plan["split_file_sha256"] = "wrong"
    else:
        paths = paths[:-1]
    with pytest.raises(ValueError):
        verify(paths, plan)


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    m = importlib.import_module("corpus_merge")
    p = importlib.import_module("data_pipeline")
    tasks = [{"instance_id": f"task-{i}", "split": "dev" if i == 2 else "train"} for i in range(12)]
    split = {"tasks": tasks}
    contract = {"input": p.digest({"revision": "r1"}), "source": "source", "config": "config"}
    paths, specs = [], []
    for index, indices in enumerate(((0, 1), (4,), (8,))):
        root = tmp_path / f"source{index}"
        audits, examples, eligible = [], [], []
        overrides = {}
        for i in indices:
            task = tasks[i]
            passed = i != 4
            audit = {**task, "environment_verified": passed, "teacher_tests": {"resolved": passed}}
            rows = [{**task, "text": "gold edit"}] if passed else []
            current = {**contract, "source": "historical"} if i == 0 else contract
            if current != contract:
                overrides[task["instance_id"]] = current
            p.seal_issue(
                root / "task_audits" / task["instance_id"],
                {"task": p.digest(task), **current},
                audit,
                rows,
            )
            audits.append(audit)
            examples.extend(rows)
            if passed:
                eligible.append(task)
        for name, value in (
            ("split_manifest.json", split),
            ("environment_audits.json", audits),
            ("eligible_tasks.json", eligible),
            (
                "diagnostics.json",
                {
                    "example_counts": dict(Counter(r["split"] for r in examples)),
                    "eligible_counts": dict(Counter(r["split"] for r in eligible)),
                },
            ),
        ):
            p.save_json(root / name, value)
        for name in ("train", "dev"):
            (root / f"{name}.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in examples if r["split"] == name)
            )
        manifest = {
            "revision": "r1",
            "config_sha256": "config-file",
            "source_manifest": {"revision": "r1"},
            "processed_issues": len(indices),
            "expected_issues": 12,
            "execution_finished": False,
            "files": {
                f.relative_to(root).as_posix(): p.file_sha(f)
                for f in root.rglob("*")
                if f.is_file()
            },
        }
        p.save_json(root / "input_manifest.json", manifest)
        specs.append(
            {
                "name": f"generation{index}",
                "kernel": f"owner/worker{index}",
                "version": index + 1,
                "manifest_sha256": p.file_sha(root / "input_manifest.json"),
                "config_sha256": "config-file",
                "revision": "r1",
                "input_sha256": contract["input"],
                "expected_issues": 12,
                "task_ids": [tasks[i]["instance_id"] for i in indices],
                "contract": contract,
                "contract_overrides": overrides,
                "teacher_examples": len(examples),
            }
        )
        paths.append(root)
    plan = {
        "sources": specs,
        "split_file_sha256": p.file_sha(paths[0] / "split_manifest.json"),
        "expected_issues": 12,
        "input_sha256": contract["input"],
        "revision": "r1",
        "processed_issues": 4,
        "teacher_examples": 3,
        "worker_count": 5,
        "maximum_bytes": 10**7,
        "reserve_bytes": 0,
        "progress_every_files": 250,
    }
    return m, p, paths, plan, split


def test_merge_preserves_every_file_and_assigns_only_unprocessed(corpus, tmp_path):
    m, p, paths, plan, split = corpus
    output = tmp_path / "saved"
    proof = m.merge_corpora(paths, output, plan)
    assert proof["all_files_verified"]
    assert (proof["processed_issues"], proof["teacher_examples"], proof["remaining_issues"]) == (
        4,
        3,
        8,
    )
    assert proof["worker_task_counts"] == [2, 2, 2, 1, 1]
    manifest = json.loads((output / "input_manifest.json").read_text())
    assert all(p.file_sha(output / name) == sha for name, sha in manifest["files"].items())
    for source, spec in zip(paths, plan["sources"], strict=True):
        assert (output / "source_metadata" / spec["name"] / "input_manifest.json").read_bytes() == (
            source / "input_manifest.json"
        ).read_bytes()
    parallel = importlib.import_module("corpus_parallel")
    config = {"external_data": {}, "runtime": {}, "experiment": {}}
    config["external_data"]["corpus_parallel"] = {
        "plan": proof["consumer_plan"],
        "plan_sha256": proof["plan_sha256"],
        "input_root": str(output),
        "consumer_config_sha256": parallel.parallel_config_digest(config),
        "verification_sha256": p.file_sha(output / "verification.json"),
        "partitions_sha256": proof["partitions_sha256"],
    }
    selected = [
        task["instance_id"]
        for i in range(5)
        for task in parallel.select_corpus_partition(config, split, i)[0]
    ]
    assert selected == [f"task-{i}" for i in range(12) if i not in (0, 1, 4, 8)]


def test_active_worker_tasks_remain_unprocessed_and_are_not_reassigned(corpus, tmp_path):
    m, p, paths, plan, split = corpus
    plan = {**plan, "worker_count": 4, "reserved_tasks": ["task-2", "task-3"]}
    output = tmp_path / "saved"
    proof = m.merge_corpora(paths, output, plan)
    assert proof["processed_issues"] == 4
    assert proof["reserved_issues"] == 2
    assert proof["remaining_issues"] == 6
    assert proof["worker_task_counts"] == [2, 2, 1, 1]
    parallel = importlib.import_module("corpus_parallel")
    config = {"external_data": {}, "runtime": {}, "experiment": {}}
    config["external_data"]["corpus_parallel"] = {
        "plan": proof["consumer_plan"],
        "plan_sha256": proof["plan_sha256"],
        "input_root": str(output),
        "consumer_config_sha256": parallel.parallel_config_digest(config),
        "verification_sha256": p.file_sha(output / "verification.json"),
        "partitions_sha256": proof["partitions_sha256"],
    }
    assigned = [
        t["instance_id"]
        for i in range(4)
        for t in parallel.select_corpus_partition(config, split, i)[0]
    ]
    assert assigned == [f"task-{i}" for i in (5, 6, 7, 9, 10, 11)]
    assert len(assigned) + proof["processed_issues"] + proof["reserved_issues"] == 12
    config["external_data"]["corpus_parallel"]["plan"]["reserved_tasks"] = ["task-2"]
    with pytest.raises(ValueError):
        parallel.select_corpus_partition(config, split, 0)


@pytest.mark.parametrize("reserved", [["task-0"], ["missing"], ["task-2", "task-2"]])
def test_invalid_active_task_reservations_never_publish_receipt(corpus, tmp_path, reserved):
    m, _, paths, plan, _ = corpus
    output = tmp_path / "saved"
    with pytest.raises(ValueError, match="reserved_identity"):
        m.merge_corpora(paths, output, {**plan, "reserved_tasks": reserved})
    assert not (output / "verification.json").exists()


@pytest.mark.parametrize(
    "fault", ["file", "contract", "teacher_count", "task_id", "manifest", "overlap", "capacity"]
)
def test_corrupt_or_overlapping_generations_never_publish_receipt(corpus, tmp_path, fault):
    m, _, paths, plan, _ = corpus
    plan = copy.deepcopy(plan)
    if fault == "file":
        (paths[1] / "train.jsonl").write_text("corrupt")
    elif fault == "contract":
        plan["sources"][1]["contract"]["source"] = "different"
    elif fault == "teacher_count":
        plan["sources"][1]["teacher_examples"] += 1
    elif fault == "task_id":
        plan["sources"][1]["task_ids"] = ["task-5"]
    elif fault == "manifest":
        plan["sources"][1]["manifest_sha256"] = "wrong"
    elif fault == "overlap":
        paths[1] = paths[0]
        plan["sources"][1] = {**plan["sources"][0], "name": "duplicate"}
    else:
        plan["maximum_bytes"] = 1
    output = tmp_path / "saved"
    with pytest.raises((ValueError, RuntimeError)):
        m.merge_corpora(paths, output, plan)
    assert not (output / "verification.json").exists()


@pytest.mark.parametrize("corrupt_ancestor", [False, True])
def test_previously_merged_base_retains_contracts_and_rechecks_ancestor_files(
    corpus, tmp_path, corrupt_ancestor
):
    m, p, paths, plan, _ = corpus
    first_plan = {
        **plan,
        "sources": plan["sources"][:2],
        "processed_issues": 3,
        "teacher_examples": 2,
    }
    base = tmp_path / "first_merge"
    first = m.merge_corpora(paths[:2], base, first_plan)
    contracts = json.loads((base / "retained_contracts.json").read_text())
    base_spec = {
        **plan["sources"][0],
        "name": "merged_base",
        "manifest_sha256": first["manifest_sha256"],
        "config_sha256": p.digest(first_plan),
        "task_ids": ["task-0", "task-1", "task-4"],
        "teacher_examples": 2,
        "contract_overrides": contracts,
    }
    if corrupt_ancestor:
        (base / "source_metadata/generation0/train.jsonl").write_text("corrupt")
    second_plan = {**plan, "sources": [base_spec, plan["sources"][2]]}
    final = tmp_path / "second_merge"
    if corrupt_ancestor:
        with pytest.raises(ValueError, match="merge_source_file_mismatch"):
            m.merge_corpora([base, paths[2]], final, second_plan)
        assert not (final / "verification.json").exists()
        return
    second = m.merge_corpora([base, paths[2]], final, second_plan)
    assert (second["processed_issues"], second["teacher_examples"], second["remaining_issues"]) == (
        4,
        3,
        8,
    )
    assert second["worker_task_counts"] == [2, 2, 2, 1, 1]
    assert (
        json.loads((final / "retained_contracts.json").read_text())["task-0"]["source"]
        == "historical"
    )
    assert (
        final / "source_metadata/merged_base/source_metadata/generation0/train.jsonl"
    ).read_bytes() == (paths[0] / "train.jsonl").read_bytes()
