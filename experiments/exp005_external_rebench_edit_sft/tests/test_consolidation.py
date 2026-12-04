from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    exp = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(exp))
    planner = importlib.import_module("consolidate_dependencies")
    notebook = importlib.import_module("consolidation_notebook")
    metadata, source = tmp_path / "metadata", tmp_path / "source"
    metadata.mkdir()
    source.mkdir()
    external = {
        "revision": "rev",
        "dependency_preparation_source_sha256": "prep",
        "dependency_dirs": [],
        "dependency_part_manifests": {},
        "dependency_min_disk_free_bytes": 0,
    }
    for index in range(3):
        root = source / str(index)
        (root / "dependency_receipts").mkdir(parents=True)
        receipt = root / f"dependency_receipts/{index}.json"
        receipt.write_text("{}")
        shared = root / "same-name.txt"
        shared.write_text(str(index))
        manifest = {
            "revision": "rev",
            "preparation_source_sha256": "prep",
            "source_manifest_sha256": "src",
            "output_bytes": 3,
            "files": {str(p.relative_to(root)): notebook.file_sha(p) for p in (receipt, shared)},
        }
        path = root / "input_manifest.json"
        path.write_text(json.dumps(manifest))
        sha = notebook.file_sha(path)
        kernel = f"owner/saved-{index}"
        nominal = f"/kaggle/input/notebooks/{kernel}/artifacts/checkpoint"
        external["dependency_dirs"].append(nominal)
        external["dependency_part_manifests"][nominal] = sha
        (metadata / f"{index}-manifest.json").write_bytes(path.read_bytes())
        (metadata / f"{index}-preserved.json").write_text(
            json.dumps({"kernel": kernel, "manifest_sha256": sha})
        )
    value = {
        "external_data": external,
        "runtime": {
            "dependency_consolidation_max_bytes": 2000,
            "kaggle_max_data_sources": 50,
            "checkpoint_progress_interval_files": 1,
            "kaggle": {
                k: {
                    "kernel_sources": [f"owner/saved-{i}" for i in range(3)],
                    "dataset_sources": ["data"],
                }
                for k in ("data", "inference")
            },
        },
    }
    state = {
        "workers": {"w": {"phase": "finished", "processed_issues": 2}},
        "inherited_processed_issues": 1,
        "total_issues": 3,
    }
    return planner, notebook, value, state, metadata, source


def test_copy_preserves_all_manifests_and_conflicting_relative_filenames(fixture, tmp_path):
    planner, notebook, value, state, metadata, source = fixture
    plan = planner.build_plan(value, metadata, state)
    value["external_data"]["dependency_consolidation"] = plan
    group = plan["groups"][0]
    output = tmp_path / "output"
    notebook.copy_group(value, group["kind"], source, output)
    assert planner.verify_group(plan, group, output)
    assert len(list((output / "parts").glob("*/input_manifest.json"))) == 3
    assert {p.read_text() for p in (output / "parts").glob("*/same-name.txt")} == {"0", "1", "2"}
    jobs = {group["kind"]: {"phase": "verified", "metadata": {"id": "owner/merged"}}}
    result = planner.attach_consolidated(value, plan, jobs)
    assert result["runtime"]["kaggle"]["data"]["kernel_sources"] == ["owner/merged"]
    assert result["external_data"]["dependency_dirs"] == value["external_data"]["dependency_dirs"]
    assert value["runtime"]["kaggle"]["data"]["kernel_sources"] != ["owner/merged"]
    result["runtime"]["kaggle"]["data"]["kernel_sources"].append("owner/official-wheels")
    resumed = planner.attach_consolidated(result, plan, jobs)
    assert resumed["runtime"]["kaggle"]["data"]["kernel_sources"] == [
        "owner/official-wheels",
        "owner/merged",
    ]
    assert planner.attach_consolidated(resumed, plan, jobs) == resumed
    # The unchanged runtime resolver can find nested manifests by their pinned SHA.
    dependency = importlib.import_module("dependency_inputs")
    result["external_data"]["dependency_metadata_transport"] = {"input_root": str(output)}
    for root in result["external_data"]["dependency_dirs"]:
        assert dependency.dependency_part_root(result, root).is_dir()


@pytest.mark.parametrize(
    "damage", ["corrupt_manifest", "missing_part", "unfinished", "duplicate_part"]
)
def test_plan_rejects_incomplete_or_changed_input(fixture, damage):
    planner, _, value, state, metadata, _ = fixture
    if damage == "corrupt_manifest":
        (metadata / "0-manifest.json").write_text("{}")
    elif damage == "missing_part":
        value["external_data"]["dependency_dirs"].pop()
    elif damage == "unfinished":
        state["workers"]["w"]["phase"] = "running"
    else:
        value["external_data"]["dependency_dirs"].append(
            value["external_data"]["dependency_dirs"][0]
        )
    with pytest.raises(ValueError):
        planner.build_plan(value, metadata, state)


def test_corrupt_body_or_capacity_failure_cannot_publish_success(fixture, tmp_path):
    planner, notebook, value, state, metadata, source = fixture
    plan = planner.build_plan(value, metadata, state)
    value["external_data"]["dependency_consolidation"] = plan
    group = plan["groups"][0]
    value["runtime"]["dependency_consolidation_max_bytes"] = 1
    with pytest.raises(RuntimeError, match="capacity"):
        notebook.copy_group(value, group["kind"], source, tmp_path / "too-small")
    value["runtime"]["dependency_consolidation_max_bytes"] = 2000
    (source / "0/same-name.txt").write_text("corrupted")
    with pytest.raises(ValueError, match="hash mismatch"):
        notebook.copy_group(value, group["kind"], source, tmp_path / "corrupted")
    assert not (tmp_path / "corrupted/verification.json").exists()


def test_unverified_group_cannot_be_attached(fixture):
    planner, _, value, state, metadata, _ = fixture
    plan = planner.build_plan(value, metadata, state)
    original = copy.deepcopy(value)
    with pytest.raises(ValueError, match="Not all"):
        planner.attach_consolidated(value, plan, {plan["groups"][0]["kind"]: {"phase": "running"}})
    assert value == original


@pytest.mark.parametrize("phase", ["failed", "blocked"])
def test_controller_does_not_report_failed_teacher_as_started(
    fixture, tmp_path, monkeypatch, phase
):
    planner, _, value, state, metadata, _ = fixture
    plan = planner.build_plan(value, metadata, state)
    value["external_data"]["dependency_consolidation"] = plan
    controller = importlib.import_module("run_teacher_preparation")
    state_path = tmp_path / "teacher_preparation_state.json"
    state_path.write_text(
        json.dumps(
            {
                "plan_sha256": plan["plan_sha256"],
                "jobs": {group["kind"]: {"phase": "verified"} for group in plan["groups"]},
                "data": {"phase": phase, "version": 1},
            }
        )
    )
    monkeypatch.setattr(controller, "STATE", state_path)
    monkeypatch.setattr(controller.execution, "config", lambda: value)
    monkeypatch.setattr(
        controller.execution, "record", lambda *args, **kwargs: pytest.fail("Must stop first")
    )
    with pytest.raises(RuntimeError, match="requires review: data"):
        controller.main()


@pytest.mark.parametrize("scenario", ["existing", "uncertain", "failed"])
def test_controller_never_repushes_existing_or_uncertain_job(
    fixture, tmp_path, monkeypatch, scenario
):
    controller = importlib.import_module("run_teacher_preparation")
    history = (
        {}
        if scenario == "uncertain"
        else {
            "1": {
                "version": 1,
                "metadata": {"id": "owner/merge"},
                "outcome": "failed" if scenario == "failed" else "running",
            }
        }
    )
    (tmp_path / "metrics.json").write_text(
        json.dumps({"evidence": {"execution": {"jobs": {"merge": history}}}})
    )
    monkeypatch.setattr(controller.execution, "EXPERIMENT", tmp_path)
    monkeypatch.setattr(
        controller.execution, "start_notebook", lambda *args: pytest.fail("duplicate push")
    )
    monkeypatch.setattr(controller.execution, "verify_remote_metadata", lambda *args: None)
    monkeypatch.setattr(controller, "persist", lambda state: None)
    job = {"phase": "dispatching"}
    if scenario == "existing":
        controller.start_once("merge", job, {})
        assert job == {"phase": "running", "metadata": {"id": "owner/merge"}, "version": 1}
    else:
        with pytest.raises(RuntimeError):
            controller.start_once("merge", job, {})


def test_notebook_code_cells_keep_every_executable_statement():
    import ast

    import jupytext

    exp = Path(__file__).resolve().parents[1]
    sources = [exp / "consolidation_notebook.py", *exp.glob("*_deps_merge_*.py")]
    for path in sources:
        notebook = (
            jupytext.read(path.with_suffix(".ipynb"))
            if path.with_suffix(".ipynb").exists()
            else jupytext.read(path)
        )
        combined = "\n\n".join(c.source for c in notebook.cells if c.cell_type == "code")
        assert ast.dump(ast.parse(path.read_text()), include_attributes=False) == ast.dump(
            ast.parse(combined), include_attributes=False
        ), path


def test_approved_retry_can_push_once_and_then_reuses_new_version(fixture, tmp_path, monkeypatch):
    controller = importlib.import_module("run_teacher_preparation")
    path = tmp_path / "metrics.json"
    jobs = {"1": {"version": 1, "outcome": "failed", "metadata": {"id": "owner/merge"}}}
    path.write_text(json.dumps({"evidence": {"execution": {"jobs": {"merge": jobs}}}}))
    monkeypatch.setattr(controller.execution, "EXPERIMENT", tmp_path)
    pushed = []
    monkeypatch.setattr(
        controller.execution,
        "start_notebook",
        lambda kind: (pushed.append(kind) or {"id": "owner/merge"}, 2),
    )
    monkeypatch.setattr(controller.execution, "verify_remote_metadata", lambda *args: None)
    monkeypatch.setattr(controller, "persist", lambda state: None)
    job = {"phase": "pending", "authorized_retry_after_version": 1}
    controller.start_once("merge", job, {})
    assert pushed == ["merge"]
    jobs["2"] = {"version": 2, "metadata": {"id": "owner/merge"}}
    path.write_text(json.dumps({"evidence": {"execution": {"jobs": {"merge": jobs}}}}))
    controller.start_once("merge", job, {})
    assert pushed == ["merge"]
