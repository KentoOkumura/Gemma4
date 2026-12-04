from __future__ import annotations

import hashlib
import importlib
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture
def execution(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("run_execution")


def test_model_metadata_allows_only_framework_case_normalization(execution):
    expected = {"model_sources": ["google/gemma-4/transformers/checkpoint/2"]}
    observed = {"model_sources": ["google/gemma-4/Transformers/checkpoint/2"]}
    assert execution.metadata_mismatches(expected, observed) == []
    for changed in (
        "google/gemma-4/Transformers/checkpoint/3",
        "google/gemma-4/Other/checkpoint/2",
        "google/gemma-4/Transformers/different/2",
        "different/gemma-4/Transformers/checkpoint/2",
    ):
        assert execution.metadata_mismatches(expected, {"model_sources": [changed]}) == [
            "model_sources"
        ]
    assert execution.metadata_mismatches(expected, {"model_sources": []}) == ["model_sources"]


@pytest.fixture
def wheels(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    module = importlib.import_module("exp005_external_rebench_edit_sft_official_wheels")
    attached = tmp_path / "attached"
    attached.mkdir()
    (attached / "a.whl").write_bytes(b"unchanged")
    (attached / "b.whl").write_bytes(b"changed after original run")
    expected = {
        "a.whl": hashlib.sha256(b"unchanged").hexdigest(),
        "b.whl": hashlib.sha256(b"original").hexdigest(),
    }
    config = {
        "runtime": {
            "wheelhouse_dir": str(attached),
            "original_wheel_sha256": expected,
            "official_wheelhouse_version": 29,
            "official_wheel_preservation": {
                "dataset": "owner/fixed",
                "download_base_url": "https://example.invalid/fixed",
                "max_bytes": 1000,
                "reserve_bytes": 0,
                "request_timeout_seconds": 5,
            },
        }
    }
    return module, config


def historical_response(body):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def raise_for_status(self):
            pass

        def iter_content(self, size):
            yield body[:2]
            yield body[2:]

    return Response()


def test_official_wheel_changed_bytes_restore_exact_historical_version(
    wheels, tmp_path, monkeypatch
):
    module, config = wheels
    calls = []

    def download(url, **kwargs):
        calls.append((url, kwargs))
        return historical_response(b"original")

    monkeypatch.setattr(module.requests, "get", download)
    output = tmp_path / "preserved"
    proof = module.preserve_official_wheels(config, output)
    assert calls == [
        (
            "https://example.invalid/fixed/b.whl",
            {"params": {"datasetVersionNumber": 29}, "stream": True, "timeout": 5},
        )
    ]
    assert (output / "b.whl").read_bytes() == b"original"
    manifest = json.loads((output / "input_manifest.json").read_text())
    assert manifest["files"] == config["runtime"]["original_wheel_sha256"]
    assert proof["manifest_sha256"] == module.sha256_file(output / "input_manifest.json")
    assert proof["verified_files"] == 2


@pytest.mark.parametrize("damage", ["wrong_bytes", "capacity"])
def test_official_wheel_bad_download_never_publishes_success(wheels, tmp_path, monkeypatch, damage):
    module, config = wheels
    if damage == "capacity":
        config["runtime"]["official_wheel_preservation"]["max_bytes"] = 10
    monkeypatch.setattr(
        module.requests, "get", lambda *args, **kwargs: historical_response(b"wrong bytes")
    )
    output = tmp_path / "preserved"
    with pytest.raises((ValueError, RuntimeError), match="SHA mismatch|capacity"):
        module.preserve_official_wheels(config, output)
    assert not (output / "b.whl").exists()
    assert not (output / "b.partial").exists()
    assert not (output / "verification.json").exists()


@pytest.fixture(params=["offline_wheels", "data", "inference", "env_verify"])
def wheel_consumer(request, tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))
    name = request.param
    module = importlib.import_module(name if name == "offline_wheels" else root.name + "_" + name)
    inputs = tmp_path / "input"
    saved = inputs / "actual-kaggle-mount/artifacts/official_wheels"
    saved.mkdir(parents=True)
    expected = {}
    for filename, content in (
        ("anthropic-1.4.0-py3-none-any.whl", b"fixed"),
        ("a.whl", b"override"),
    ):
        (saved / filename).write_bytes(content)
        expected[filename] = hashlib.sha256(content).hexdigest()
    manifest = saved / "input_manifest.json"
    manifest.write_text(json.dumps({"version": 29, "files": expected}))
    sha = hashlib.sha256(manifest.read_bytes()).hexdigest()
    proof = {
        "all_files_verified": True,
        "verified_files": 2,
        "manifest_sha256": sha,
    }
    (saved / "verification.json").write_text(json.dumps(proof))
    config = {
        "runtime": {
            "required_python_version": f"{sys.version_info.major}.{sys.version_info.minor}",
            "wheelhouse_dir": str(inputs / "notebooks/owner/assumed-mount"),
            "official_wheels": expected,
            "original_wheel_sha256": expected,
            "official_override_wheels": {"a.whl": expected["a.whl"]},
            "evaluation_environment": {"wheelhouse_dir": str(inputs / "old-overrides")},
            "official_wheelhouse_version": 29,
            "official_wheel_preservation": {
                "manifest_sha256": sha,
                "input_root": str(inputs),
            },
        }
    }
    return module, config, saved


def test_preserved_wheels_resolve_by_sha_despite_a_different_mount(wheel_consumer):
    module, config, saved = wheel_consumer
    decoy = Path(config["runtime"]["wheelhouse_dir"])
    decoy.mkdir(parents=True)
    (decoy / "input_manifest.json").write_text('{"files": {}}')
    (decoy / "anthropic-1.4.0-py3-none-any.whl").write_bytes(b"current changed wheel")
    selected = module.select_official_wheels(config)
    assert selected == {name: saved / name for name in config["runtime"]["original_wheel_sha256"]}
    module.prepare_official_wheel_input(config)
    assert config["runtime"]["wheelhouse_dir"] == str(saved)


def test_resolved_preserved_wheels_reach_the_actual_parent_installer(
    wheel_consumer, tmp_path, monkeypatch
):
    module, config, saved = wheel_consumer
    config["runtime"].update(environment={}, official_versions={})
    expected = dict(config["runtime"]["original_wheel_sha256"])
    module.prepare_official_wheel_input(config)
    installer = module
    if not hasattr(installer, "install_offline_wheels"):
        parent = Path(__file__).resolve().parents[2] / "exp001_budget_fit_baseline"
        monkeypatch.syspath_prepend(str(parent))
        installer = importlib.import_module("exp001_budget_fit_baseline_inference")
    staging = tmp_path / "pip-wheel-links"
    monkeypatch.setattr(
        installer,
        "Path",
        lambda path: staging if str(path) == "/tmp/budget-fit-wheelhouse" else Path(path),
    )
    monkeypatch.setattr(installer.glob, "glob", lambda pattern: [])
    installed = []

    def install(argv, **kwargs):
        assert "--no-index" in argv and "--no-deps" in argv and kwargs["check"]
        paths = [Path(arg) for arg in argv if arg.endswith(".whl")]
        assert {path.resolve() for path in paths} == {saved / name for name in expected}
        installed.extend(path.name for path in paths)

    monkeypatch.setattr(installer.subprocess, "run", install)
    assert installer.install_offline_wheels(config) == {}
    assert set(installed) == set(expected)
    assert config["runtime"]["original_wheel_sha256"] == expected


def test_legacy_override_inputs_remain_without_a_preservation_manifest(wheel_consumer):
    module, config, _ = wheel_consumer
    config["runtime"].pop("official_wheel_preservation")
    before = json.loads(json.dumps(config))
    module.prepare_official_wheel_input(config)
    assert config == before


@pytest.mark.parametrize(
    "damage", ["wheel_changed", "wheel_missing", "manifest_changed", "proof_false"]
)
def test_preserved_wheel_damage_stops_before_installation(wheel_consumer, damage):
    module, config, saved = wheel_consumer
    if damage == "wheel_changed":
        (saved / "anthropic-1.4.0-py3-none-any.whl").write_bytes(b"changed")
        error, message = ValueError, "Official wheel SHA mismatch"
    elif damage == "wheel_missing":
        (saved / "anthropic-1.4.0-py3-none-any.whl").unlink()
        error, message = FileNotFoundError, "Required official wheel is missing"
    elif damage == "manifest_changed":
        (saved / "input_manifest.json").write_text("{}")
        error, message = FileNotFoundError, "Preserved official wheel manifest"
    else:
        path = saved / "verification.json"
        proof = json.loads(path.read_text())
        proof["all_files_verified"] = False
        path.write_text(json.dumps(proof))
        error, message = ValueError, "manifest or verification differs"
    original_directory = config["runtime"]["wheelhouse_dir"]
    original_overrides = dict(config["runtime"]["official_override_wheels"])
    with pytest.raises(error, match=message):
        module.prepare_official_wheel_input(config)
    assert config["runtime"]["wheelhouse_dir"] == original_directory
    assert config["runtime"]["official_override_wheels"] == original_overrides


def test_preserved_wheels_reject_changed_expected_contract(wheel_consumer):
    module, config, _ = wheel_consumer
    config["runtime"]["original_wheel_sha256"]["a.whl"] = "0" * 64
    with pytest.raises(ValueError, match="manifest or verification differs"):
        module.select_official_wheels(config)


def test_offline_wheel_helpers_and_executable_notebook_cells_match():
    import ast

    root = Path(__file__).resolve().parents[1]
    helpers = {
        node.name: ast.dump(node, include_attributes=False)
        for node in ast.parse((root / "offline_wheels.py").read_text()).body
        if isinstance(node, ast.FunctionDef)
    }
    for kind in ("data", "inference", "env_verify"):
        path = root / f"{root.name}_{kind}.py"
        source_tree = ast.parse(path.read_text())
        functions = {
            node.name: ast.dump(node, include_attributes=False)
            for node in source_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        for name in ("select_official_wheels", "prepare_official_wheel_input"):
            assert functions[name] == helpers[name]
        notebook = json.loads(path.with_suffix(".ipynb").read_text())
        code = "\n".join(
            "".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"
        )
        assert ast.dump(ast.parse(code), include_attributes=False) == ast.dump(
            source_tree, include_attributes=False
        )
