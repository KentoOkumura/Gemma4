"""Keep a repair attempt separate from preserved worker and teacher state."""

import copy
import hashlib
import importlib.util
import io
import json
import subprocess
import tarfile
from pathlib import Path

import jupytext
import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def repair(monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    spec = importlib.util.spec_from_file_location("repair_jobs", EXP / "environment_repair.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture_source(tmp_path, repair, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "input/source"
    root.mkdir(parents=True)
    snapshot = b"immutable snapshot"
    task = {
        "instance_id": "one",
        "snapshot_file": "snapshots/one.tar",
        "snapshot_sha256": hashlib.sha256(snapshot).hexdigest(),
    }
    line = (json.dumps(task) + "\n").encode()
    with tarfile.open(root / "source_metadata.tar.gz", "w:gz") as archive:
        member = tarfile.TarInfo("tasks.jsonl")
        member.size = len(line)
        archive.addfile(member, io.BytesIO(line))
    for name, content in {
        "snapshots/one.tar": snapshot,
        "interpreters/3.10/bin/python3": b"python",
        "dependency_receipts/one.json": b'{"ready":true,"installed":"old==1"}',
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    manifest = {
        "preparation_source_sha256": "old",
        "files": {
            str(p.relative_to(root)): repair.file_sha(p) for p in root.rglob("*") if p.is_file()
        },
    }
    repair.save_json(root / "input_manifest.json", manifest)
    repair.save_json(tmp_path / "tasks.json", [task])
    plan = {
        "source_manifest_sha256": repair.file_sha(root / "input_manifest.json"),
        "historical_preparation_source_sha256": "old",
        "next_preparation_source_sha256": "new",
        "python_version": "3.10",
        "tasks_path": "tasks.json",
        "selected_tasks_sha256": repair.file_sha(tmp_path / "tasks.json"),
        "task_ids": ["one"],
        "tasks_file_sha256": hashlib.sha256(line).hexdigest(),
    }
    plan["plan_sha256"] = repair.repair_digest(plan)
    return root, task, plan


def test_stages_exact_selected_sources_without_modifying_original(tmp_path, repair, monkeypatch):
    root, _, plan = fixture_source(tmp_path, repair, monkeypatch)
    original = {str(p): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    out = tmp_path / "out"
    repair.stage_repair_sources(plan, tmp_path / "input", out)
    assert (out / "snapshots/one.tar").read_bytes() == b"immutable snapshot"
    assert not (out / "dependency_receipts/one.json").exists()
    assert json.loads((out / "original_receipts/one.json").read_text())["ready"]
    assert original == {str(p): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_changed_task_or_snapshot_is_rejected(tmp_path, repair, monkeypatch):
    root, _, plan = fixture_source(tmp_path, repair, monkeypatch)
    changed = copy.deepcopy(plan)
    changed["tasks_file_sha256"] = "incorrect"
    changed["plan_sha256"] = repair.repair_digest(
        {k: v for k, v in changed.items() if k != "plan_sha256"}
    )
    with pytest.raises(ValueError, match="immutable source metadata"):
        repair.stage_repair_sources(changed, tmp_path / "input", tmp_path / "out1")
    (root / "snapshots/one.tar").write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA/path mismatch"):
        repair.stage_repair_sources(plan, tmp_path / "input", tmp_path / "out2")


def test_failed_attempt_preserves_diagnostics_and_refuses_retry(tmp_path, repair, monkeypatch):
    _, task, plan = fixture_source(tmp_path, repair, monkeypatch)
    out = tmp_path / "out"
    repair.stage_repair_sources(plan, tmp_path / "input", out)

    def failure(*args):
        raise subprocess.CalledProcessError(1, ["pip"], "output", "missing backend")

    monkeypatch.setattr(repair, "prepare_one", failure)
    config = {
        "external_data": {
            "environment_repair": plan,
            "dependency_preparation_next_source_sha256": "new",
        }
    }
    row = repair.prepare_repair_task(task, config, out, None)
    assert not row["ready"] and row["stderr"] == "missing backend"
    with pytest.raises(ValueError, match="already attempted"):
        repair.prepare_repair_task(task, config, out, None)
    manifest = repair.seal_repair_output(out, plan, [row])
    assert not manifest["ready_tasks"] and manifest["failed_tasks"] == ["one"]
    sha = repair.file_sha(out / "input_manifest.json")
    assert repair.verify_repair_input(tmp_path, sha, plan)[0] == out
    (out / "dependency_receipts/one.json").write_text("{}")
    with pytest.raises(ValueError, match="SHA/path mismatch"):
        repair.verify_repair_input(tmp_path, sha, plan)


def test_generated_repair_notebooks_execute_the_visible_source():
    import ast

    for kind in ("env_prepare", "env_verify", "env_compat_prepare", "env_compat_verify"):
        path = EXP / f"{EXP.name}_{kind}.py"
        notebook = jupytext.read(path.with_suffix(".ipynb"))
        executable = "\n".join(c.source for c in notebook.cells if c.cell_type == "code")
        assert ast.dump(ast.parse(path.read_text())) == ast.dump(ast.parse(executable))
        assert "__file__" not in executable
        for node in ast.parse(executable).body:
            if isinstance(node, ast.ImportFrom):
                assert node.module not in {"environment_repair", "prepare_external_dependencies"}


def test_compatibility_plan_keeps_task_payloads_and_completed_plan(repair):
    import yaml

    config = yaml.safe_load((EXP / "config.yaml").read_text())
    original = config["external_data"]["environment_repair"]
    candidate = config["external_data"]["environment_compatibility_repair"]
    assert (
        repair.repair_digest(
            {key: value for key, value in candidate.items() if key != "plan_sha256"}
        )
        == candidate["plan_sha256"]
    )
    assert candidate["previous_plan_sha256"] == original["plan_sha256"]
    assert candidate["plan_sha256"] != original["plan_sha256"]
    assert candidate["next_preparation_source_sha256"] != original["next_preparation_source_sha256"]
    original_tasks = {
        row["instance_id"]: row for row in json.loads((EXP / original["tasks_path"]).read_text())
    }
    selected = json.loads((EXP / candidate["tasks_path"]).read_text())
    assert selected == [original_tasks[issue] for issue in candidate["task_ids"]]
    assert (
        hashlib.sha256((EXP / candidate["tasks_path"]).read_bytes()).hexdigest()
        == candidate["selected_tasks_sha256"]
    )
    assert len(selected) == 2
    prepared_sha = config["external_data"]["environment_compatibility_validation"][
        "prepared_manifest_sha256"
    ]
    assert prepared_sha is None or (
        isinstance(prepared_sha, str)
        and len(prepared_sha) == 64
        and all(char in "0123456789abcdef" for char in prepared_sha)
    )
    assert not candidate["unresolved_decisions"]
    runtime = candidate["task_test_runtime"]["tox-dev__sphinx-autodoc-typehints-474"]
    assert "Sphinxも修復する" in runtime["authorization"]
    for kind in ("env_compat_prepare", "env_compat_verify"):
        assert 'if PLAN.get("unresolved_decisions"):' in (EXP / f"{EXP.name}_{kind}.py").read_text()
