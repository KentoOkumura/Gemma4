"""Setup caching preserves the full SHA contract, including mutable-file rejection."""

import ast
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path

import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def inputs(monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    return importlib.import_module("dependency_inputs")


def settings(tmp_path):
    return {
        "runtime": {"checkpoint_progress_interval_files": 2, "kaggle_log_retry_seconds": 30},
        "external_data": {
            "revision": "fixed",
            "dependency_preparation_source_sha256": "code",
            "dependency_metadata_transport": {"input_root": str(tmp_path / "mount")},
            "dependency_source_cache_dir": str(tmp_path / "cache"),
        },
    }


def manifest(root, value):
    root.mkdir(parents=True)
    (root / "data.bin").write_bytes(value)
    path = root / "input_manifest.json"
    path.write_text(
        json.dumps(
            {
                "revision": "fixed",
                "preparation_source_sha256": "code",
                "files": {"data.bin": hashlib.sha256(value).hexdigest()},
            }
        )
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_two_relocated_roots_share_one_discovery_and_one_sha_pass(
    tmp_path, inputs, monkeypatch, capsys
):
    config = settings(tmp_path)
    roots = [tmp_path / "mount" / str(i) for i in range(2)]
    pins = {
        str(tmp_path / f"missing{i}"): manifest(root, bytes([i])) for i, root in enumerate(roots)
    }
    config["external_data"].update(dependency_dirs=list(pins), dependency_part_manifests=pins)
    walk = inputs.os.walk
    walks = []

    def counted(*args, **kwargs):
        walks.append(args)
        yield from walk(*args, **kwargs)

    monkeypatch.setattr(inputs.os, "walk", counted)
    verifier = inputs.InputVerification(config)
    monkeypatch.setattr(verifier, "immutable", lambda path: path.is_relative_to(tmp_path / "mount"))
    views = inputs.verified_dependency_roots(config, verifier)
    assert len(walks) == 1
    assert verifier.files == 4  # Both manifests AND both content files were actually read.
    for view, root in zip(views, roots, strict=True):
        verifier.check(
            view / "data.bin", hashlib.sha256((root / "data.bin").read_bytes()).hexdigest()
        )
    assert verifier.files == 4 and verifier.cache_hits >= 4
    logs = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["root_index"] for row in logs if row["stage"] == "dependency_root_verified"] == [
        1,
        2,
    ]
    assert all("elapsed_seconds" in row and "hashed_bytes" in row for row in logs)
    assert any(row["stage"] == "input_files_verified" for row in logs)


def test_consolidation_plan_avoids_full_mount_walk(tmp_path, inputs, monkeypatch):
    config = settings(tmp_path)
    temporary = tmp_path / "part"
    expected = manifest(temporary, b"immutable")
    target = tmp_path / "mount/notebooks/owner/merged/artifacts/checkpoint/parts" / expected
    target.parent.mkdir(parents=True)
    temporary.rename(target)
    config["runtime"]["kaggle"] = {"merge": {"kernel_id": "owner/merged"}}
    config["external_data"]["dependency_consolidation"] = {
        "groups": [{"kind": "merge", "parts": [{"manifest_sha256": expected}]}]
    }
    config["external_data"]["dependency_part_manifests"] = {"missing": expected}
    monkeypatch.setattr(inputs.os, "walk", lambda *a, **k: pytest.fail("unnecessary full walk"))
    verifier = inputs.InputVerification(config)
    assert inputs.dependency_part_root(config, "missing", verifier) == target
    (target / "input_manifest.json").write_text("changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        inputs.dependency_part_root(config, "missing", verifier)


def test_cached_bytes_rechecked_after_same_size_change_even_when_mtime_restored(tmp_path, inputs):
    verifier = inputs.InputVerification(settings(tmp_path))
    path = tmp_path / "value"
    path.write_bytes(b"old")
    original = path.stat()
    digest = verifier.sha(path)
    path.write_bytes(b"new")
    os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
    with pytest.raises(ValueError, match="hash mismatch"):
        verifier.check(path, digest)
    assert verifier.files == 2
    # An incorrect expected digest never passes just because bytes were cached.
    with pytest.raises(ValueError, match="hash mismatch"):
        verifier.check(path, digest)


def test_replaced_file_and_symlink_target_are_not_reused(tmp_path, inputs):
    verifier = inputs.InputVerification(settings(tmp_path))
    first, second, link = [tmp_path / name for name in ("first", "second", "link")]
    first.write_bytes(b"a")
    second.write_bytes(b"b")
    link.symlink_to(first)
    digest = verifier.sha(link)
    link.unlink()
    link.symlink_to(second)
    with pytest.raises(ValueError, match="hash mismatch"):
        verifier.check(link, digest)
    second.replace(first)
    with pytest.raises(ValueError, match="hash mismatch"):
        verifier.check(first, digest)


def test_change_during_hash_is_not_cached(tmp_path, inputs, monkeypatch):
    verifier = inputs.InputVerification(settings(tmp_path))
    path = tmp_path / "value"
    path.write_bytes(b"a")
    identity = verifier.identity(path)
    identities = iter([identity, (*identity[:-1], identity[-1] + 1)])
    monkeypatch.setattr(verifier, "identity", lambda path: next(identities))
    with pytest.raises(ValueError, match="changed during"):
        verifier.sha(path)
    assert not verifier.hashes


def test_elapsed_progress_within_large_file(tmp_path, inputs, monkeypatch, capsys):
    tick = iter(range(0, 1000, 31))
    monkeypatch.setattr(inputs.time, "monotonic", lambda: next(tick))
    verifier = inputs.InputVerification(settings(tmp_path))
    path = tmp_path / "value"
    path.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    verifier.sha(path)
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    progress = [row["file_bytes"] for row in rows if row["stage"] == "input_file_hash_progress"]
    assert progress == [1024 * 1024, 2 * 1024 * 1024, 2 * 1024 * 1024 + 1]


def test_writable_manifest_files_are_rehashed_and_tampering_is_rejected(
    tmp_path, inputs, monkeypatch
):
    monkeypatch.syspath_prepend(str(EXP))
    training = importlib.import_module("training")
    root = tmp_path / "data"
    manifest(root, b"immutable")
    verifier = inputs.InputVerification(settings(tmp_path))
    training.verify_input_manifest(root, "fixed", verifier)
    training.verify_input_manifest(root, "fixed", verifier)
    assert verifier.files == 2 and verifier.cache_hits == 0
    (root / "data.bin").write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="input_content_mismatch"):
        training.verify_input_manifest(root, "fixed", verifier)


def test_readonly_cache_is_discarded_after_becoming_writable(tmp_path, inputs, monkeypatch):
    verifier = inputs.InputVerification(settings(tmp_path))
    path = tmp_path / "value"
    path.write_bytes(b"old")
    monkeypatch.setattr(verifier, "immutable", lambda path: True)
    expected = verifier.sha(path)
    verifier.check(path, expected)
    assert verifier.files == 1
    monkeypatch.setattr(verifier, "immutable", lambda path: False)
    path.write_bytes(b"new")
    with pytest.raises(ValueError, match="hash mismatch"):
        verifier.check(path, expected)
    assert verifier.files == 2


@pytest.mark.parametrize("number", range(1, 6))
def test_candidate_keeps_replay_and_contract_and_checks_all_inputs(number, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP.parents[1] / "studies/exp005_implementation"))
    builder = importlib.import_module("build_input_verification_candidates_20261023")
    source = (EXP / f"{EXP.name}_data_worker_{number:03d}.py").read_text()
    result = builder.candidate(source)
    assert source.split("# ## 6. Replay tasks")[1] == result.split("# ## 6. Replay tasks")[1]
    tree = ast.parse(result)
    candidate_definitions = {
        n.name: ast.dump(n) for n in tree.body if isinstance(n, ast.FunctionDef)
    }
    current = ast.parse((EXP / "environment_repair.py").read_text())
    for node in current.body:
        if isinstance(node, ast.FunctionDef) and node.name in {
            "attach_verified_repair_inputs",
            "verify_repair_input",
            "checked_repair_file",
        }:
            assert candidate_definitions[node.name] == ast.dump(node)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    setups = [
        n for n in tree.body if isinstance(n, ast.If) and "PARTITION_CONFIG" in ast.unparse(n)
    ]
    assert len(setups) == 1
    setup_calls = [
        n for n in ast.walk(setups[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    ]
    task_scoped = "TASK_INPUTS = TaskDependencyInputs(" in source
    required = ["external_input_view", "verify_input_manifest"]
    required += (
        ["TaskDependencyInputs"]
        if task_scoped
        else ["verified_dependency_roots", "attach_verified_repair_inputs"]
    )
    for name in required:
        selected = [n for n in setup_calls if n.func.id == name]
        assert selected and all(ast.unparse(n.args[-1]) == "INPUT_VERIFICATION" for n in selected)
    if task_scoped:
        assert not any(
            n.func.id in {"verified_dependency_roots", "attach_verified_repair_inputs"}
            for n in setup_calls
        )
    assert len([n for n in calls if n.func.id == "verified_teacher_tokenizer_input"]) == (
        number in (3, 5)
    )
    # All non-setup executable blocks are byte-for-byte identical.
    original = [ast.dump(n) for n in ast.parse(source).body if isinstance(n, ast.If)]
    changed = [ast.dump(n) for n in tree.body if isinstance(n, ast.If)]
    assert len(original) == len(changed)
    already_applied = "    INPUT_VERIFICATION = InputVerification(CONFIG)" in source
    assert sum(a != b for a, b in zip(original, changed, strict=True)) == (
        0 if already_applied else 1
    )
    assert builder.candidate(result) == result


def test_cache_does_not_change_config(tmp_path, inputs):
    config = settings(tmp_path)
    before = copy.deepcopy(config)
    verifier = inputs.InputVerification(config)
    path = tmp_path / "value"
    path.write_bytes(b"a")
    verifier.sha(path)
    assert config == before


def test_repair_inputs_share_discovery_but_still_check_every_file(tmp_path, inputs, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    repairs = importlib.import_module("environment_repair")
    config = settings(tmp_path)
    root = tmp_path / "mount/unexpected/artifacts/environment_repair"
    manifest(root, b"immutable")
    path = root / "input_manifest.json"
    content = json.loads(path.read_text())
    content["plan_sha256"] = "plan"
    path.write_text(json.dumps(content))
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    (root / "verification.json").write_text(
        json.dumps({"manifest_sha256": expected, "all_files_verified": True, "verified_files": 1})
    )
    plan = {"plan_sha256": "plan", "next_preparation_source_sha256": "code"}
    verifier = inputs.InputVerification(config)
    assert verifier.manifest_root(None, expected) == root
    monkeypatch.setattr(inputs.os, "walk", lambda *a, **k: pytest.fail("discovery repeated"))
    actual, result = repairs.verify_repair_input(tmp_path / "mount", expected, plan, verifier)
    assert actual == root and result == content
    (root / "data.bin").write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="SHA/path mismatch"):
        repairs.verify_repair_input(tmp_path / "mount", expected, plan, verifier)


def test_planned_repair_mount_avoids_discovery(tmp_path, inputs, monkeypatch):
    config = settings(tmp_path)
    root = tmp_path / "mount/notebooks/owner/repair/artifacts/environment_repair"
    expected = manifest(root, b"immutable")
    config["external_data"]["verified_environment_repairs"] = [
        {"kernel": "owner/repair", "manifest_sha256": expected}
    ]
    monkeypatch.setattr(inputs.os, "walk", lambda *a, **k: pytest.fail("unnecessary full walk"))
    assert inputs.InputVerification(config).manifest_root(None, expected) == root
