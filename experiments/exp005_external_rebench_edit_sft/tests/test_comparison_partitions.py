"""Saved controls are immutable; only assigned adapter tasks may be evaluated."""

import copy
import gzip
import hashlib
import importlib
import json
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture(params=["comparison_partitions", EXP.name + "_inference"])
def module(request, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    return importlib.import_module(request.param)


class Verification:
    @staticmethod
    def check(path, digest):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise ValueError("changed file")

    @staticmethod
    def note(*args, **kwargs):
        pass


@pytest.fixture
def baseline():
    cfg = yaml.safe_load((EXP / "config.yaml").read_text())
    policy = cfg["comparison"]["saved_base"]
    bundle = json.loads(gzip.decompress((EXP / policy["bundle_path"]).read_bytes()))
    current = json.loads(bundle["manifest"])
    current["config"] = cfg
    # Actual model bytes and current corpus membership are compared on Kaggle.
    return current, bundle


def test_five_partitions_cover_both_sets_once(module, baseline):
    current, _ = baseline
    parts = module.comparison_partitions(current["public_ids"], current["confirm_ids"], 5)
    assert [len(p["public_ids"]) + len(p["confirm_ids"]) for p in parts] == [34, 34, 34, 33, 32]
    for key in ("public_ids", "confirm_ids"):
        flat = [issue for part in parts for issue in part[key]]
        assert flat == current[key]
        assert len(flat) == len(set(flat))
    with pytest.raises(ValueError, match="duplicate"):
        module.comparison_partitions(["a", "a"], ["b"], 1)


def test_actual_saved_results_verified_and_selected_without_regeneration(
    module, baseline, tmp_path
):
    current, _ = baseline
    records, bundle = module.load_saved_baseline(EXP, current, Verification())
    assert len(records["public"]) == 129 and len(records["external"]) == 38
    assert sum(row["resolved"] for row in records["public"].values()) == 55
    parts = module.comparison_partitions(current["public_ids"], current["confirm_ids"], 5)
    seen = set()
    for part in parts:
        root = tmp_path / str(part["index"])
        root.mkdir()
        (root / "comparison_partition.json").write_text(json.dumps(part))
        assert module.select_adapter_partition(root, current) == part
        receipt = module.save_baseline_partition(
            root, part, bundle, current["config"]["comparison"]["saved_base"]
        )
        assert len(receipt["inherited_result_sha256"]) == len(part["public_ids"]) + len(
            part["confirm_ids"]
        )
        for name, digest in receipt["inherited_result_sha256"].items():
            assert name not in seen
            seen.add(name)
            assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
            assert (root / name).read_text() == bundle["results"][name]
    assert len(seen) == 167


@pytest.mark.parametrize(
    "changed", ["model", "prompt", "task", "environment", "membership", "source"]
)
def test_rejects_changed_scientific_conditions(module, baseline, changed):
    current, _ = baseline
    if changed == "model":
        current["model_files"]["model.safetensors"] = "different"
    elif changed == "prompt":
        current["config"]["agent"]["system_prompt"] = "different"
    elif changed == "task":
        current["public_ids"] = current["public_ids"][::-1]
    elif changed == "environment":
        current["config"]["runtime"]["evaluation_environment"]["requirements"] = []
    elif changed == "membership":
        current["corpus"]["files"]["eligible_tasks.json"] = "different"
    else:
        current["config"]["comparison"]["saved_base"]["previous_source_sha256"] = "different"
    with pytest.raises(ValueError):
        module.load_saved_baseline(EXP, current, Verification())


@pytest.mark.parametrize("change", ["result", "missing", "duplicate", "adapter"])
def test_rejects_changed_or_incomplete_baseline(module, baseline, tmp_path, change):
    current, bundle = copy.deepcopy(baseline)
    key = next(iter(bundle["results"]))
    if change == "result":
        bundle["results"][key] += " "
    elif change == "missing":
        del bundle["results"][key]
    elif change == "duplicate":
        bundle["results"][key.replace("/tasks/", "/tasks/../")] = bundle["results"][key]
    else:
        bundle["results"][key.replace("/base/", "/adapter/")] = bundle["results"].pop(key)
    path = tmp_path / "baseline.gz"
    path.write_bytes(gzip.compress(json.dumps(bundle).encode()))
    policy = current["config"]["comparison"]["saved_base"]
    policy.update(
        bundle_path=path.name, bundle_sha256=hashlib.sha256(path.read_bytes()).hexdigest()
    )
    with pytest.raises(ValueError):
        module.load_saved_baseline(tmp_path, current, Verification())


def test_rejects_overlap_or_missing_partition_membership(module, baseline, tmp_path):
    current, _ = baseline
    part = module.comparison_partitions(current["public_ids"], current["confirm_ids"], 5)[0]
    part["public_ids"].pop()
    (tmp_path / "comparison_partition.json").write_text(json.dumps(part))
    with pytest.raises(ValueError, match="membership"):
        module.select_adapter_partition(tmp_path, current)


def test_progress_distinguishes_start_completion_and_outcome(module, capsys):
    task = type("Task", (), dict(instance_id="example"))()
    module.comparison_task_progress("adapter", "public", task, 2, 26)
    module.comparison_task_progress(
        "adapter", "public", task, 2, 26, {"state": "error", "resolved": False}
    )
    started, finished = [json.loads(row) for row in capsys.readouterr().out.splitlines()]
    assert started["stage"] == "comparison_task_started" and "resolved" not in started
    assert finished["stage"] == "comparison_task_finished" and finished["state"] == "error"
