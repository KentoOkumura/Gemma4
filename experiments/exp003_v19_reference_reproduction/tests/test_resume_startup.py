import copy
import hashlib
import json
import runpy
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
STARTUP = runpy.run_path(str(EXP / "resume_startup.py"))
BUILDER = runpy.run_path(str(EXP / "prepare_resume_notebook.py"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def setup_case(tmp_path, layout):
    package = tmp_path / "working"
    package.mkdir()
    original = package / f"{EXP.name}_inference.py"
    original.write_bytes((EXP / original.name).read_bytes())
    deployment = package / f"{EXP.name}_resume.py"
    deployment.write_bytes(
        BUILDER["build_source"](original.read_bytes(), (EXP / "resume_startup.py").read_bytes())
    )
    input_root = tmp_path / "input"
    previous = input_root / layout / "checkpoint"
    previous.mkdir(parents=True)
    (previous / "manifest.json").write_text('{"contract": "test"}')
    evidence = previous / "tasks/task/agent/attempt_001/agent.patch"
    evidence.parent.mkdir(parents=True)
    evidence.write_text("preserved first patch")
    sealed = {str(evidence.relative_to(previous)): digest(evidence)}
    (previous / "checkpoint_sha256.json").write_text(json.dumps(sealed))
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    config["runtime"]["resume_dir"] = str(input_root / "missing/checkpoint")
    config["runtime"]["kaggle"]["resume"] = {
        "inference_source_sha256": digest(original),
        "manifest_sha256": digest(previous / "manifest.json"),
        "seal_sha256": digest(previous / "checkpoint_sha256.json"),
    }
    (package / "config.yaml").write_text(yaml.safe_dump(config))
    return package, input_root, previous, config


@pytest.mark.parametrize("layout", ["datasets/owner/checkpoint-v1", "checkpoint-v1"])
def test_resolve_both_mounts_without_changing_generation_contract(tmp_path, layout):
    package, input_root, previous, config = setup_case(tmp_path, layout)
    before = copy.deepcopy(config)
    proof = STARTUP["prepare_resume_input"](package, input_root)
    after = yaml.safe_load((package / "config.yaml").read_text())
    assert proof["resolved_resume_dir"] == str(previous)
    assert proof["checkpoint_files_verified"] == 1
    assert proof["inference_cells_byte_identical"]
    assert after["runtime"].pop("resume_dir") == str(previous)
    before["runtime"].pop("resume_dir")
    assert after == before
    assert yaml.safe_load((package / "resume_original_config.yaml").read_text()) == config


@pytest.mark.parametrize("failure", ["missing", "ambiguous", "corrupt", "seal", "source"])
def test_invalid_inputs_stop_before_config_update(tmp_path, failure):
    package, input_root, previous, _ = setup_case(tmp_path, "checkpoint-v1")
    config_bytes = (package / "config.yaml").read_bytes()
    if failure == "missing":
        (previous / "manifest.json").unlink()
    elif failure == "ambiguous":
        duplicate = input_root / "duplicate"
        duplicate.mkdir()
        (duplicate / "manifest.json").write_bytes((previous / "manifest.json").read_bytes())
    elif failure == "corrupt":
        (previous / "tasks/task/agent/attempt_001/agent.patch").write_text("changed")
    elif failure == "seal":
        (previous / "checkpoint_sha256.json").write_text("{}")
    else:
        deployment = package / f"{EXP.name}_resume.py"
        changed = deployment.read_text().replace(
            "def initialize_checkpoint(", "def changed_initialize_checkpoint("
        )
        assert changed != deployment.read_text()
        deployment.write_text(changed)
    with pytest.raises(ValueError):
        STARTUP["prepare_resume_input"](package, input_root)
    assert (package / "config.yaml").read_bytes() == config_bytes
    assert not (package / "resume_input_check.json").exists()


def test_generated_resume_keeps_original_inference_source():
    original = (EXP / f"{EXP.name}_inference.py").read_bytes()
    expected = BUILDER["build_source"](original, (EXP / "resume_startup.py").read_bytes())
    assert (EXP / f"{EXP.name}_resume.py").read_bytes() == expected
    assert hashlib.sha256(original).hexdigest() == (
        "3872b4704d7e27b04c51635084edd2ddcc71b59a005ca036f4d1c7a0c480da0e"
    )
