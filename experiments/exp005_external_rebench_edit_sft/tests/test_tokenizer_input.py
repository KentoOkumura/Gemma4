"""Transport repair must preserve tokenizer content and fail before consuming corrupt input."""

import ast
import copy
import importlib
import json
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    module = importlib.import_module("tokenizer_input")
    root = tmp_path / "input"
    root.mkdir()
    models = {
        "training": "owner/model/transformers/train/2",
        "serving": "owner/model/Other/serve/2",
    }
    manifest = {"schema_version": 1, "models": models, "files": {}}
    for role in models:
        for name in (
            "config.json",
            "tokenizer.json",
            "tokenizer_config.json",
            "chat_template.jinja",
        ):
            path = root / f"{role}__{name}"
            path.write_text(
                "template" if name.endswith("jinja") else json.dumps({"role": role, "file": name})
            )
            manifest["files"][f"{role}/{name}"] = {
                "bytes": path.stat().st_size,
                "sha256": module.tokenizer_file_sha(path),
            }
    manifest_path = root / "tokenizer_manifest.json"
    manifest_path.write_text(json.dumps(manifest))
    policy = {
        "input_dirs": [str(root)],
        "manifest_sha256": module.tokenizer_file_sha(manifest_path),
        "serving_model": models["serving"],
    }
    config = {
        "training": {"kaggle_model": models["training"]},
        "runtime": {
            "model_dir": "/kaggle/input/models/" + models["serving"].lower(),
            "kaggle": {"worker": {"tokenizer_input": policy}},
        },
    }
    return module, root, manifest, config


def test_transport_preserves_bytes_config_and_both_tokenizers(bundle, tmp_path):
    module, root, manifest, config = bundle
    before = copy.deepcopy(config)
    training, serving, proof = module.verified_teacher_tokenizer_input(
        config, "worker", tmp_path / "local"
    )
    assert config == before
    assert training != serving and proof["verified_file_count"] == 8
    for relative in manifest["files"]:
        assert (tmp_path / "local" / relative).read_bytes() == (
            root / relative.replace("/", "__")
        ).read_bytes()
    assert module.verified_teacher_tokenizer_input(config, "worker", tmp_path / "local") == (
        training,
        serving,
        proof,
    )


@pytest.mark.parametrize(
    "fault",
    [
        "manifest",
        "file",
        "missing",
        "symlink",
        "models",
        "extra_file",
        "serving_path",
        "ambiguous",
        "absent",
    ],
)
def test_invalid_transport_is_rejected_before_copy(bundle, tmp_path, fault):
    module, root, manifest, config = bundle
    policy = config["runtime"]["kaggle"]["worker"]["tokenizer_input"]
    path = root / "training__tokenizer.json"
    if fault == "manifest":
        policy["manifest_sha256"] = "0" * 64
    elif fault == "file":
        data = path.read_bytes()
        path.write_bytes(b"!" + data[1:])  # Equal-size corruption must still fail.
    elif fault == "missing":
        path.unlink()
    elif fault == "symlink":
        external = tmp_path / "outside"
        path.replace(external)
        path.symlink_to(external)
    elif fault in {"models", "extra_file"}:
        if fault == "models":
            manifest["models"]["training"] = "owner/model/transformers/train/3"
        else:
            manifest["files"]["../weights.safetensors"] = {"bytes": 0, "sha256": "0" * 64}
        (root / "tokenizer_manifest.json").write_text(json.dumps(manifest))
        policy["manifest_sha256"] = module.tokenizer_file_sha(root / "tokenizer_manifest.json")
    elif fault == "serving_path":
        config["runtime"]["model_dir"] += "wrong"
    elif fault == "ambiguous":
        second = tmp_path / "second"
        second.mkdir()
        (second / "tokenizer_manifest.json").write_text(json.dumps(manifest))
        policy["input_dirs"].append(str(second))
    else:
        policy["input_dirs"] = [str(tmp_path / "missing")]
    destination = tmp_path / "local"
    with pytest.raises(ValueError, match="tokenizer_input_"):
        module.verified_teacher_tokenizer_input(config, "worker", destination)
    assert not destination.exists()


def test_destination_conflict_does_not_overwrite(bundle, tmp_path):
    module, _, _, config = bundle
    destination = tmp_path / "local"
    module.verified_teacher_tokenizer_input(config, "worker", destination)
    path = destination / "training/tokenizer.json"
    path.write_text("preserve this existing file")
    with pytest.raises(ValueError, match="destination_conflict"):
        module.verified_teacher_tokenizer_input(config, "worker", destination)
    assert path.read_text() == "preserve this existing file"


def test_only_003_and_005_remove_model_mount_and_keep_tokenizer_compatibility_check():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    for index in range(1, 6):
        kind = f"data_worker_{index:03d}"
        runtime = config["runtime"]["kaggle"][kind]
        tree = ast.parse((EXP / f"{EXP.name}_{kind}.py").read_text())
        checks = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "verify_tokenizers"
        ]
        assert len(checks) == 1
        if index in (3, 5):
            assert runtime["model_sources"] == []
            assert runtime["tokenizer_input"]["dataset"] in runtime["dataset_sources"]
            assert [ast.unparse(arg) for arg in checks[0].args] == [
                "TEACHER_TRAIN_TOKENIZER",
                "TEACHER_SERVE_TOKENIZER",
            ]
            transport = [
                node
                for node in ast.walk(tree)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "verified_teacher_tokenizer_input"
            ]
            assert len(transport) == 1 and ast.literal_eval(transport[0].args[1]) == kind
        else:
            assert len(runtime["model_sources"]) == 2
            assert "tokenizer_input" not in runtime

    def definition(path, name):
        return next(
            ast.dump(node)
            for node in ast.parse(path.read_text()).body
            if isinstance(node, ast.FunctionDef) and node.name == name
        )

    for number in (3, 5):
        worker = EXP / f"{EXP.name}_data_worker_{number:03d}.py"
        for name in ("verified_teacher_tokenizer_input", "tokenizer_file_sha"):
            assert definition(worker, name) == definition(EXP / "tokenizer_input.py", name)
        assert definition(worker, "verify_tokenizers") == definition(
            EXP / "training.py", "verify_tokenizers"
        )


def test_worker003_bootstrap_includes_transport_and_preserves_corpus_contract(monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    parallel = importlib.import_module("corpus_parallel")
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    entry = config["runtime"]["kaggle"]["data_worker_003"]
    mapping = next(
        item for item in entry["bootstrap_dependency_files"] if item["destination"] == "config.yaml"
    )
    frozen = yaml.safe_load((EXP.parents[1] / mapping["source"]).read_text())
    original = yaml.safe_load(
        (EXP / "assets/corpus_workers_001_004_config_20261023.yaml").read_text()
    )
    expected = copy.deepcopy(original)
    expected["runtime"]["kaggle"]["data_worker_003"] = entry
    # A verified continuation changes only the execution partition and pinned saved input.
    expected["external_data"]["corpus_parallel"] = config["external_data"]["corpus_parallel"]
    assert frozen == expected
    assert (
        frozen["runtime"]["kaggle"]["data_worker_003"]["tokenizer_input"]
        == (config["runtime"]["kaggle"]["data_worker_005"]["tokenizer_input"])
    )
    assert parallel.parallel_config_digest(frozen) == parallel.parallel_config_digest(original)
    assert frozen["external_data"]["corpus_parallel"] == config["external_data"]["corpus_parallel"]


@pytest.mark.parametrize("kind", ["data_worker_003", "data_worker_005"])
def test_tokenizer_input_generator_does_not_duplicate_formatted_checks(monkeypatch, kind):
    monkeypatch.syspath_prepend(str(EXP.parents[1] / "studies/exp005_implementation"))
    builder = importlib.import_module("build_worker005_tokenizer_repair_20261023")
    assignment = (
        "    TEACHER_TRAIN_TOKENIZER, TEACHER_SERVE_TOKENIZER, TOKENIZER_INPUT_PROOF = (\n"
        f'        verified_teacher_tokenizer_input(CONFIG, "{kind}", '
        'PACKAGE_DIR / "teacher_tokenizers")\n'
        "    )\n"
    )
    source = (
        'if __name__ == "__main__":\n'
        + assignment * 2
        + "    prepare_official_wheel_input(CONFIG)\n"
    )
    repaired = builder.tokenizer_setup_once(source, kind=kind)
    assert builder.tokenizer_setup_once(repaired, kind=kind) == repaired
    assert (
        sum(
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == "verified_teacher_tokenizer_input"
            for n in ast.walk(ast.parse(repaired))
        )
        == 1
    )
