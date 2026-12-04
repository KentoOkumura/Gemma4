"""Training input assembly preserves accepted rows and refuses incomplete evidence."""

import copy
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def assembled_sources(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    module = importlib.import_module("corpus_training_input")
    pipeline = importlib.import_module("data_pipeline")
    tasks = [
        {"instance_id": f"task{i}", "repo": f"owner/repo{i}", "split": split}
        for i, split in enumerate(("train", "dev", "confirm"))
    ]
    split = {"tasks": tasks}
    roots, specs, expected = [], [], []
    for i, task in enumerate(tasks):
        root = tmp_path / "inputs" / f"source{i}" / "artifacts/corpus"
        contract = {"input": "source", "source": "code", "config": "cfg"}
        rows = (
            []
            if task["split"] == "confirm"
            else [
                {
                    **task,
                    "edit_index": 0,
                    "input_ids": [i, i + 10],
                    "labels": [-100, i + 10],
                    "attention_mask": [1, 1],
                    "supervised_tokens": 1,
                }
            ]
        )
        audit = {**task, "environment_verified": True, "teacher_tests": {"resolved": True}}
        pipeline.seal_issue(
            root / "task_audits" / task["instance_id"],
            {"task": pipeline.digest(task), **contract},
            audit,
            rows,
        )
        for name, value in (
            ("split_manifest.json", split),
            ("environment_audits.json", [audit]),
            ("eligible_tasks.json", [task]),
            (
                "diagnostics.json",
                {
                    "example_counts": {task["split"]: 1} if rows else {},
                    "eligible_counts": {task["split"]: 1},
                },
            ),
        ):
            pipeline.save_json(root / name, value)
        for name in ("train", "dev"):
            (root / f"{name}.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in rows if r["split"] == name)
            )
        manifest = {
            "revision": "r1",
            "config_sha256": "cfg",
            "source_manifest": {"dataset": "fixed"},
            "processed_issues": 1,
            "expected_issues": 1,
            "execution_finished": True,
            "files": {
                str(p.relative_to(root)): pipeline.file_sha(p)
                for p in root.rglob("*")
                if p.is_file()
            },
        }
        pipeline.save_json(root / "input_manifest.json", manifest)
        specs.append(
            {
                "name": f"source{i}",
                "kernel": f"owner/source{i}",
                "version": 1,
                "output_path": "artifacts/corpus",
                "manifest_sha256": pipeline.file_sha(root / "input_manifest.json"),
                "config_sha256": "cfg",
                "revision": "r1",
                "input_sha256": pipeline.digest(manifest["source_manifest"]),
                "expected_issues": 1,
                "execution_finished": True,
                "task_ids": [task["instance_id"]],
                "teacher_examples": len(rows),
                "contract": contract,
                "contract_overrides": {},
            }
        )
        roots.append(root)
        expected.extend(rows)
    plan = {
        "sources": specs,
        "revision": "r1",
        "expected_issues": 3,
        "teacher_examples": 2,
        "max_tokens": 8,
        "all_task_ids": [t["instance_id"] for t in tasks],
        "split_file_sha256": pipeline.file_sha(roots[0] / "split_manifest.json"),
    }
    return module, pipeline, roots, plan, split, expected


def test_assembly_preserves_rows_sources_and_is_readable_by_training(assembled_sources, tmp_path):
    m, p, roots, plan, _, expected = assembled_sources
    before = {str(f): p.file_sha(f) for root in roots for f in root.rglob("*") if f.is_file()}
    output = tmp_path / "final"
    proof = m.assemble_training_corpus(roots, output, plan)
    reader = importlib.import_module("training")
    manifest = reader.verify_input_manifest(output, "r1")
    assert manifest["execution_finished"] and manifest["processed_issues"] == 3
    assert (
        proof["teacher_examples"] == 2
        and proof["training_input_validation"]["confirmation_examples"] == 0
    )
    actual = [
        json.loads(line)
        for split in ("train", "dev")
        for line in (output / f"{split}.jsonl").read_text().splitlines()
    ]
    assert actual == expected
    assert all(p.file_sha(Path(f)) == sha for f, sha in before.items())
    for spec in plan["sources"]:
        assert (
            p.file_sha(output / "source_manifests" / (spec["name"] + ".json"))
            == spec["manifest_sha256"]
        )
    assert not (output / "task_audits").exists()
    (output / "train.jsonl").write_text("changed")
    with pytest.raises(ValueError, match="input_content_mismatch"):
        reader.verify_input_manifest(output, "r1")


@pytest.mark.parametrize(
    "fault", ["corrupt", "missing_task", "wrong_order", "wrong_count", "overlap"]
)
def test_assembly_refuses_bad_sources_without_publishing(assembled_sources, tmp_path, fault):
    m, _, roots, plan, _, _ = assembled_sources
    if fault == "corrupt":
        (roots[0] / "train.jsonl").write_text("changed")
    elif fault == "missing_task":
        roots.pop()
        plan["sources"].pop()
    elif fault == "wrong_order":
        plan["all_task_ids"].reverse()
    elif fault == "wrong_count":
        plan["teacher_examples"] += 1
    else:
        roots.append(roots[0])
        plan["sources"].append({**plan["sources"][0], "name": "duplicate"})
    with pytest.raises(ValueError):
        m.assemble_training_corpus(roots, tmp_path / "bad", plan)
    assert not (tmp_path / "bad/input_manifest.json").exists()


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate_edit",
        "duplicate_tokens",
        "split",
        "confirm",
        "label",
        "mask",
        "length",
        "supervised",
        "repo_group",
    ],
)
def test_training_preflight_rejects_invalid_rows(assembled_sources, fault):
    m, _, _, _, split, original = assembled_sources
    rows, tasks = (
        copy.deepcopy(original),
        {t["instance_id"]: copy.deepcopy(t) for t in split["tasks"]},
    )
    if fault == "duplicate_edit":
        rows.append(copy.deepcopy(rows[0]))
    elif fault == "duplicate_tokens":
        rows.append({**rows[0], "edit_index": 1})
    elif fault == "split":
        rows[0]["split"] = "dev"
    elif fault == "confirm":
        rows[0].update(tasks["task2"])
    elif fault == "label":
        rows[0]["labels"] = [-100, 99]
    elif fault == "mask":
        rows[0]["attention_mask"] = [1, 0]
    elif fault == "length":
        rows[0]["input_ids"] *= 10
    elif fault == "supervised":
        rows[0]["supervised_tokens"] = 99
    else:
        tasks["task0"]["group_repos"] = ["owner/repo1"]
    with pytest.raises(ValueError):
        m.validate_training_examples(rows, tasks, 8)


def test_input_lookup_checks_only_fixed_mount_paths(assembled_sources, tmp_path, monkeypatch):
    m, _, roots, plan, _, _ = assembled_sources
    monkeypatch.setattr(Path, "rglob", lambda *_: pytest.fail("No recursive scans"))
    assert m.locate_training_sources(tmp_path / "inputs", plan["sources"]) == roots
    plan["sources"][0]["manifest_sha256"] = "wrong"
    with pytest.raises(ValueError, match="missing_or_ambiguous"):
        m.locate_training_sources(tmp_path / "inputs", plan["sources"])
