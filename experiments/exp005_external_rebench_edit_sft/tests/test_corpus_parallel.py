"""Preservation and worker assignment must not lose or duplicate sealed tasks."""

import ast
import copy
import importlib
import json
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def parallel(monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    return importlib.import_module("corpus_parallel")


def make_corpus(tmp_path, parallel):
    p = importlib.import_module("data_pipeline")
    source = tmp_path / "source"
    tasks = [{"instance_id": f"task-{n}", "split": "train"} for n in range(9)]
    tasks[1]["split"] = "dev"
    split = {"tasks": tasks, "counts": {"train": 8, "dev": 1, "confirm": 0}, "excluded": []}
    input_manifest = {"revision": "fixed-revision"}
    old = {"input": p.digest(input_manifest), "source": "old-source", "config": "old-config"}
    current = {**old, "source": "new-source", "config": "new-config"}
    audits, examples = [], []
    for index, task in enumerate(tasks[:2]):
        audit = {**task, "environment_verified": True, "teacher_tests": {"resolved": True}}
        rows = [{**task, "messages": ["validated example"]}]
        p.seal_issue(
            source / "task_audits" / task["instance_id"],
            {"task": p.digest(task), **(current if index else old)},
            audit,
            rows,
        )
        audits.append(audit)
        examples.extend(rows)
    p.save_json(source / "split_manifest.json", split)
    p.save_json(
        source / "inherited_corpus.json",
        {
            "retained_tasks": [tasks[0]["instance_id"]],
            "manifest_sha256": "old-manifest",
            "source_contract": old,
        },
    )
    p.save_json(source / "environment_audits.json", audits)
    p.save_json(source / "eligible_tasks.json", tasks[:2])
    p.save_json(
        source / "diagnostics.json",
        {"example_counts": {"train": 1, "dev": 1}, "eligible_counts": {"train": 1, "dev": 1}},
    )
    for name in ("train", "dev"):
        (source / (name + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in examples if r["split"] == name)
        )
    manifest = {
        "revision": "fixed-revision",
        "config_sha256": "source-config",
        "source_manifest": input_manifest,
        "processed_issues": 2,
        "expected_issues": 9,
        "execution_finished": False,
    }
    plan = {
        "source_manifest_sha256": None,
        "revision": "fixed-revision",
        "source_config_file_sha256": "source-config",
        "processed_issues": 2,
        "expected_issues": 9,
        "teacher_examples": 2,
        "inherited_issues": 1,
        "inherited_manifest_sha256": "old-manifest",
        "inherited_contract": old,
        "current_contract": current,
        "worker_count": 5,
        "maximum_bytes": 10**7,
        "reserve_bytes": 0,
        "progress_every_files": 250,
    }
    reseal(source, manifest, plan, p)
    return source, split, manifest, plan


def reseal(source, manifest, plan, p):
    manifest["files"] = {
        f.relative_to(source).as_posix(): p.file_sha(f)
        for f in source.rglob("*")
        if f.is_file() and f.name != "input_manifest.json"
    }
    p.save_json(source / "input_manifest.json", manifest)
    plan["source_manifest_sha256"] = p.file_sha(source / "input_manifest.json")


def consumer_config(parallel, saved, plan, proof):
    config = {"external_data": {}, "experiment": {}, "runtime": {}}
    entry = {
        "plan": plan,
        "plan_sha256": parallel.digest(plan),
        "input_root": str(saved.parent),
        "consumer_config_sha256": parallel.parallel_config_digest(config),
        "verification_sha256": parallel.file_sha(saved / "verification.json"),
        "partitions_sha256": proof["partitions_sha256"],
    }
    config["external_data"]["corpus_parallel"] = entry
    return config


def test_preservation_and_five_workers_cover_only_remaining_tasks_once(tmp_path, parallel):
    source, split, _, plan = make_corpus(tmp_path, parallel)
    before = {f.relative_to(source): f.read_bytes() for f in source.rglob("*") if f.is_file()}
    saved = tmp_path / "input/saved"
    proof = parallel.preserve_completed_corpus(source, saved, plan)
    assert proof["processed_issues"] == proof["teacher_examples"] == 2
    assert proof["remaining_issues"] == 7
    assert proof["worker_task_counts"] == [2, 2, 1, 1, 1]
    assert all(
        (saved / p).read_bytes() == b == (source / p).read_bytes() for p, b in before.items()
    )
    config = consumer_config(parallel, saved, plan, proof)
    assigned = [parallel.select_corpus_partition(config, split, i)[0] for i in range(5)]
    assert [task for group in assigned for task in group] == split["tasks"][2:]
    assert sum(len(group) for group in assigned) + proof["processed_issues"] == 9


@pytest.mark.parametrize(
    "damage",
    [
        "content",
        "contract",
        "missing",
        "duplicate_teacher",
        "duplicate_audit",
        "unsealed",
        "symlink",
        "capacity",
        "confirm_teacher",
    ],
)
def test_invalid_saved_output_never_publishes_proof(tmp_path, parallel, damage):
    source, _, manifest, plan = make_corpus(tmp_path, parallel)
    p = importlib.import_module("data_pipeline")
    reseal_manifest = True
    if damage == "content":
        (source / "task_audits/task-0/examples.json").write_text("[]")
        reseal_manifest = False
    elif damage == "contract":
        path = source / "task_audits/task-1/issue_checkpoint.json"
        value = json.loads(path.read_text())
        value["contract"]["source"] = "old-source"
        p.save_json(path, value)
    elif damage == "missing":
        (source / "task_audits/task-0/audit.json").unlink()
        reseal_manifest = False
    elif damage == "duplicate_teacher":
        path = source / "train.jsonl"
        path.write_text(path.read_text() * 2)
    elif damage == "duplicate_audit":
        path = source / "environment_audits.json"
        values = json.loads(path.read_text())
        p.save_json(path, values + values[:1])
    elif damage == "unsealed":
        (source / "task_audits/task-1/issue_checkpoint.json").unlink()
    elif damage == "symlink":
        path = source / "train.jsonl"
        outside = tmp_path / "outside.jsonl"
        path.rename(outside)
        path.symlink_to(outside)
    elif damage == "capacity":
        plan["maximum_bytes"] = 1
    elif damage == "confirm_teacher":
        path = source / "task_audits/task-1/audit.json"
        value = json.loads(path.read_text())
        value["teacher_tests"]["resolved"] = False
        p.save_json(path, value)
        cp = source / "task_audits/task-1/issue_checkpoint.json"
        value = json.loads(cp.read_text())
        value["files"]["audit.json"] = p.file_sha(path)
        p.save_json(cp, value)
    if reseal_manifest:
        reseal(source, manifest, plan, p)
    saved = tmp_path / "input/saved"
    with pytest.raises((ValueError, RuntimeError, FileNotFoundError)):
        parallel.preserve_completed_corpus(source, saved, plan)
    assert not (saved / "verification.json").exists()


@pytest.mark.parametrize(
    "damage", ["proof", "partition", "input_order", "condition", "worker_index"]
)
def test_worker_refuses_unverified_or_changed_assignment(tmp_path, parallel, damage):
    source, split, _, plan = make_corpus(tmp_path, parallel)
    saved = tmp_path / "input/saved"
    proof = parallel.preserve_completed_corpus(source, saved, plan)
    config = consumer_config(parallel, saved, plan, proof)
    index = 0
    if damage == "proof":
        proof["all_files_verified"] = False
        parallel.save_json(saved / "verification.json", proof)
    elif damage == "partition":
        path = saved / "partitions.json"
        partition = json.loads(path.read_text())
        partition["groups"][0]["task_ids"][0] = "task-0"
        parallel.save_json(path, partition)
    elif damage == "input_order":
        split["tasks"].reverse()
    elif damage == "condition":
        config["external_data"]["revision"] = "different"
    else:
        index = 5
    with pytest.raises(ValueError, match="corpus_partition"):
        parallel.select_corpus_partition(config, split, index)


@pytest.mark.parametrize(
    "ids,retained,count",
    [
        (["a", "a"], [], 1),
        (["a", "b"], ["a", "a"], 1),
        (["a", "b"], ["c"], 1),
        (["a"], [], 0),
        (["a"], [], 2),
    ],
)
def test_invalid_partition_identity_is_rejected(parallel, ids, retained, count):
    with pytest.raises(ValueError):
        parallel.partition_corpus_tasks([{"instance_id": x} for x in ids], retained, count)


def test_worker_keeps_original_teacher_and_environment_implementation():
    original = ast.parse((EXP / (EXP.name + "_data.py")).read_text())
    original_defs = {
        n.name: ast.dump(n) for n in original.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    for index in range(1, 6):
        source = (EXP / f"{EXP.name}_data_worker_{index:03d}.py").read_text()
        tree = ast.parse(source)
        definitions = {
            n.name: ast.dump(n) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        }
        for name in ("replay_teacher", "ExternalEnvironment", "seal_issue", "CorpusTimeBudget"):
            assert definitions[name] == original_defs[name]
        assert 'for TASK in SPLIT["tasks"]' not in source
        assert "for TASK in PARTITION_TASKS:" in source


@pytest.mark.parametrize("index", range(5))
@pytest.mark.parametrize("tamper", [False, True])
def test_worker_setup_keeps_declared_config_through_input_resolution(
    tmp_path, parallel, monkeypatch, index, tamper
):
    """Execute the actual setup cell; input helpers resolve paths in-place."""
    source, split, _, plan = make_corpus(tmp_path, parallel)
    saved = tmp_path / "input/saved"
    proof = parallel.preserve_completed_corpus(source, saved, plan)
    config = consumer_config(parallel, saved, plan, proof)
    config["runtime"].update(
        notebook_time_limit_hours=12,
        model_dir="declared-model",
        wheelhouse_dir="declared-wheels",
        official_override_wheels={"original.whl": "fixed-sha"},
    )
    config["training"] = {"deadline_margin_minutes": 30, "model_dir": "declared-model"}
    config["external_data"].update(
        revision="fixed-revision",
        dependency_dirs=["declared-dependencies"],
        install_timeout_seconds=60,
        test_timeout_seconds=60,
    )
    config["external_data"]["corpus_parallel"]["consumer_config_sha256"] = (
        parallel.parallel_config_digest(config)
    )
    if tamper:
        config["external_data"]["test_timeout_seconds"] += 1
    work = tmp_path / "working"
    work.mkdir()
    (work / "config.yaml").write_text(yaml.safe_dump(config))
    (work / "tasks.jsonl").write_text("\n".join(json.dumps(t) for t in split["tasks"]))
    (work / "public_tasks.jsonl").write_text("")
    (work / "ancestry.json").write_text("{}")
    monkeypatch.chdir(work)
    original_is_dir = Path.is_dir
    monkeypatch.setattr(Path, "is_dir", lambda p: str(p) == "/kaggle/working" or original_is_dir(p))
    calls = []

    def wheels(value):
        calls.append("wheels")
        value["runtime"]["wheelhouse_dir"] = "resolved-wheels"
        value["runtime"]["official_override_wheels"] = {}

    def dependencies(value, *_):
        calls.append("dependencies")
        value["external_data"]["dependency_dirs"] = ["resolved-dependencies"]

    def repairs(value, *_):
        calls.append("repairs")
        value["external_data"]["dependency_dirs"].append("resolved-repair")

    namespace = {
        **vars(parallel),
        "__name__": "__main__",
        "yaml": yaml,
        "copy": copy,
        "DATA_STARTED": 0,
        "prepare_official_wheel_input": wheels,
        "install_offline_wheels": lambda _: None,
        "InputVerification": lambda _: type("Verifier", (), {"note": lambda *a, **k: None})(),
        "external_input_view": lambda *_: work,
        "verified_dependency_roots": dependencies,
        "attach_verified_repair_inputs": repairs,
        "TaskDependencyInputs": lambda *a: calls.append("task_inputs"),
        "verify_input_manifest": lambda *_: {},
        "verify_tokenizers": lambda *_: object(),
        "verified_teacher_tokenizer_input": lambda *_: (
            "training-tokenizer",
            "serving-tokenizer",
            {},
        ),
        "split_tasks": lambda *_: copy.deepcopy(split),
    }
    path = EXP / f"{EXP.name}_data_worker_{index + 1:03d}.py"
    worker_source = path.read_text()
    task_scoped = "TASK_INPUTS = TaskDependencyInputs(" in worker_source
    tree = ast.parse(worker_source)
    # Use the embedded helper as well as its real calling cell.
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in {
            "verified_corpus_partition_config",
            "select_corpus_partition",
        }:
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), namespace)
    setup = next(
        node
        for node in tree.body
        if isinstance(node, ast.If)
        and any(
            isinstance(child, ast.Name)
            and child.id == "PARTITION_TASKS"
            and isinstance(child.ctx, ast.Store)
            for child in ast.walk(node)
        )
    )
    code = compile(ast.Module(body=[setup], type_ignores=[]), str(path), "exec")
    if tamper:
        with pytest.raises(ValueError, match="corpus_partition_config_mismatch"):
            exec(code, namespace)
        assert calls == []  # Reject changed conditions before expensive initialization.
    else:
        exec(code, namespace)
        expected = parallel.partition_corpus_tasks(split["tasks"], ["task-0", "task-1"], 5)
        selected_index = next(
            n.args[-1].value
            for n in ast.walk(setup)
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == "select_corpus_partition"
        )
        assert [t["instance_id"] for t in namespace["PARTITION_TASKS"]] == expected["groups"][
            selected_index
        ]["task_ids"]
        assert calls == (
            ["wheels", "task_inputs"] if task_scoped else ["wheels", "dependencies", "repairs"]
        )
        assert namespace["CONFIG"]["external_data"]["dependency_dirs"] == (
            ["declared-dependencies"]
            if task_scoped
            else ["resolved-dependencies", "resolved-repair"]
        )
        assert config["external_data"]["dependency_dirs"] == ["declared-dependencies"]
