"""Guard partial-state preservation against missing, changed, or inconsistent inputs."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def preservation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("exp005_external_rebench_edit_sft_training_checkpoint_v9")


@pytest.fixture
def checkpoint(preservation, tmp_path):
    settings = {
        "effective_batch": 16,
        "real_example_count": 2047,
        "seed": 20261014,
        "max_tokens": 8192,
    }
    contract = {"training": settings}
    identity = preservation.json_digest(contract)
    values = {
        "exp005_contract.json": {"sha256": identity, "contract": contract},
        "exp005_progress.json": {
            "optimizer_steps": 95,
            "epoch": 95 / 128,
            "sampler_position": 1520,
            "data_order_seed": 20261014,
            "max_backward_length": 8192,
            "finite_logged_losses": [0.5] * 95,
        },
        "trainer_state.json": {"global_step": 95, "max_steps": 128, "epoch": 95 / 128},
    }
    for name, value in values.items():
        (tmp_path / name).write_text(json.dumps(value))
    plan = {"optimizer_steps": 95, "total_optimizer_steps": 128, "contract_sha256": identity}
    return tmp_path, plan, values


def test_training_checkpoint_preservation_position(preservation, checkpoint):
    root, plan, _ = checkpoint
    _, progress, state = preservation.check_position(root, plan)
    assert progress["sampler_position"] == 1520 and state["max_steps"] == 128


@pytest.mark.parametrize(
    "name,key,value",
    [
        ("exp005_contract.json", "sha256", "changed"),
        ("exp005_progress.json", "optimizer_steps", 94),
        ("exp005_progress.json", "epoch", 1.0),
        ("exp005_progress.json", "sampler_position", 1519),
        ("exp005_progress.json", "data_order_seed", 1),
        ("exp005_progress.json", "max_backward_length", 4096),
        ("exp005_progress.json", "finite_logged_losses", [0.5] * 94),
        ("exp005_progress.json", "finite_logged_losses", [float("nan")] * 95),
        ("trainer_state.json", "global_step", 90),
        ("trainer_state.json", "max_steps", 95),
    ],
)
def test_training_checkpoint_preservation_rejects_bad_position(
    preservation, checkpoint, name, key, value
):
    root, plan, values = checkpoint
    values[name][key] = value
    (root / name).write_text(json.dumps(values[name]))
    with pytest.raises(ValueError):
        preservation.check_position(root, plan)


@pytest.mark.parametrize(
    "chunks", [[], [((0,), (2,))], [((0,), (3,)), ((2,), (1,))], [((0,), (5,))], [((-1,), (4,))]]
)
def test_training_checkpoint_preservation_rejects_missing_or_overlapping_chunks(
    preservation, chunks
):
    with pytest.raises(ValueError):
        preservation.verify_chunk_coverage((4,), chunks)


def test_training_checkpoint_preservation_accepts_complete_shards_and_scalar(preservation):
    preservation.verify_chunk_coverage((4, 2), [((0, 0), (2, 2)), ((2, 0), (2, 2))])
    preservation.verify_chunk_coverage((), [((), ())])


def test_training_checkpoint_preservation_copy_and_reject_modified_evidence(preservation, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    path = source / "state.json"
    path.write_bytes(b"original")
    plan = {
        "bytes": 8,
        "files": {
            "artifacts/training/state.json": {"bytes": 8, "sha256": preservation.sha_file(path)}
        },
    }
    manifest = preservation.copy_verified(source, tmp_path / "good", plan)
    assert manifest["state.json"]["sha256"] == preservation.sha_file(tmp_path / "good/state.json")
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="Pinned evidence"):
        preservation.copy_verified(source, tmp_path / "bad", plan)


def test_training_checkpoint_preservation_rejects_unsafe_paths(preservation, tmp_path):
    with pytest.raises(ValueError):
        preservation.safe_file(tmp_path, "../outside")
    (tmp_path / "link").symlink_to(tmp_path.parent)
    with pytest.raises(ValueError):
        preservation.safe_file(tmp_path, "link/outside")


@pytest.mark.parametrize(
    "changed", [None, "betas", "eps", "weight_decay", "initial_lr", "lr", "params"]
)
def test_training_checkpoint_preservation_optimizer_contract(preservation, changed):
    settings = {"betas": [0.9, 0.995], "epsilon": 1e-8, "weight_decay": 0.0, "learning_rate": 5e-5}
    group = {
        "betas": (0.9, 0.995),
        "eps": 1e-8,
        "weight_decay": 0.0,
        "initial_lr": 5e-5,
        "lr": 9e-6,
        "params": ["a", "b"],
    }
    if changed:
        group[changed] = {"betas": (0.9, 0.999), "params": ["a", "a"]}.get(changed, 0.25)
    values = {"optimizer.param_groups.0." + key: value for key, value in group.items()}
    if changed:
        with pytest.raises(ValueError):
            preservation.verify_optimizer_groups(values, settings, [9e-6], {"a", "b"})
    else:
        preservation.verify_optimizer_groups(values, settings, [9e-6], {"a", "b"})
