"""Resolve a pinned checkpoint across Kaggle mount layouts; reject incomplete inputs."""

import hashlib
import importlib
import json
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("training_resume_input")


def make_input(helper, root):
    checkpoint = root / "checkpoint-95"
    checkpoint.mkdir(parents=True)
    contract = {"training": {"epochs": 1}, "source_sha256": "unchanged"}
    digest = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
    for name, value in {
        "exp005_contract.json": {"contract": contract, "sha256": digest},
        "exp005_progress.json": {"optimizer_steps": 95, "sampler_position": 1520},
        "trainer_state.json": {"global_step": 95, "max_steps": 128},
    }.items():
        (checkpoint / name).write_text(json.dumps(value))
    (checkpoint / "optimizer.bin").write_bytes(b"fixed optimizer state")
    files = {
        str(path.relative_to(root)): {"bytes": path.stat().st_size, "sha256": helper.sha_file(path)}
        for path in checkpoint.iterdir()
    }
    (root / "preservation_manifest.json").write_text(json.dumps({"files": files}))
    receipt = {"all_files_verified": True, "source_version": 9, "optimizer_steps": 95}
    (root / "verification.json").write_text(json.dumps(receipt))
    return {
        "checkpoint": "checkpoint-95",
        "manifest_sha256": helper.sha_file(root / "preservation_manifest.json"),
        "receipt_sha256": helper.sha_file(root / "verification.json"),
        "receipt": receipt,
        "files": files,
        "contract_sha256": digest,
        "optimizer_steps": 95,
        "total_optimizer_steps": 128,
        "sampler_position": 1520,
    }


@pytest.mark.parametrize("layout", ["saved", "notebooks/owner/saved/artifacts/training_checkpoint"])
def test_resume_input_finds_verified_checkpoint(helper, tmp_path, layout, capsys):
    root = tmp_path / layout
    policy = make_input(helper, root)
    assert helper.resolve_verified_input(policy, tmp_path) == root / "checkpoint-95"
    assert capsys.readouterr().out.count("training_resume_input_file_verified") == 4


@pytest.mark.parametrize(
    "damage", ["missing", "corrupt", "receipt", "inventory", "position", "contract"]
)
def test_resume_input_rejects_invalid_saved_state(helper, tmp_path, damage):
    root = tmp_path / "saved"
    policy = make_input(helper, root)
    if damage == "missing":
        (root / "checkpoint-95/optimizer.bin").unlink()
    elif damage == "corrupt":
        (root / "checkpoint-95/optimizer.bin").write_bytes(b"wrong optimizer state")
    elif damage == "receipt":
        (root / "verification.json").write_text("{}")
    elif damage == "inventory":
        policy["files"] = {}
    elif damage == "position":
        policy["sampler_position"] = 0
    elif damage == "contract":
        policy["contract_sha256"] = "wrong"
    with pytest.raises(ValueError):
        helper.resolve_verified_input(policy, tmp_path)


def test_resume_input_rejects_missing_or_ambiguous_mount(helper, tmp_path):
    root = tmp_path / "saved"
    policy = make_input(helper, root)
    with pytest.raises(ValueError, match="found 0"):
        helper.resolve_verified_input(policy, tmp_path / "missing")
    shutil.copytree(root, tmp_path / "duplicate")
    with pytest.raises(ValueError, match="found 2"):
        helper.resolve_verified_input(policy, tmp_path)


def test_resume_input_rejects_path_escape(helper, tmp_path):
    root = tmp_path / "saved"
    policy = make_input(helper, root)
    policy["checkpoint"] = "../other"
    with pytest.raises(ValueError, match="Unsafe"):
        helper.resolve_verified_input(policy, tmp_path)
    outside = tmp_path / "outside"
    outside.write_bytes(b"state")
    (root / "escape").symlink_to(outside)
    with pytest.raises(ValueError, match="escape"):
        helper.checked_file(root, "escape")
    with pytest.raises(ValueError, match="Unsafe"):
        helper.checked_file(root, "../outside")


def test_resume_alias_is_idempotent_and_does_not_overwrite(helper, tmp_path):
    checkpoint = tmp_path / "input/checkpoint-95"
    checkpoint.mkdir(parents=True)
    target = tmp_path / "alias/checkpoint-95"
    helper.link_checkpoint(checkpoint, target)
    helper.link_checkpoint(checkpoint, target)
    assert target.resolve() == checkpoint
    with pytest.raises(ValueError, match="Refusing"):
        helper.link_checkpoint(tmp_path / "other", target)
