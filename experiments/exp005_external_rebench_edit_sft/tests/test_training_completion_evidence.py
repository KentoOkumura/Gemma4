"""A green kernel status must not turn a partial epoch into completed training."""

import copy
import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def evidence(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "studies/exp005_implementation"))
    module = importlib.import_module("verify_training_completion_20261030")
    training = dict(
        effective_batch=16,
        epochs=1,
        max_tokens=8192,
        warmup_ratio=0.1,
        versions={"torch": "2.13.0"},
        rank=16,
        alpha=32,
        dropout=0.05,
        target_modules="fixed-targets",
        profile="kaggle",
        profiles={"kaggle": dict(world_size=4, gpu_name="L4", minimum_memory_mib=22000)},
        real_example_count=2047,
    )
    config = dict(training={k: v for k, v in training.items() if k != "real_example_count"})
    (tmp_path / "config.yaml").write_text("fixture config")
    monkeypatch.setattr(module.first, "EXP", tmp_path)
    monkeypatch.setattr(module.first.execution, "config", lambda: copy.deepcopy(config))
    contract = dict(
        training=training,
        source_sha256="fixed-source",
        model={"weights": "sha"},
        wheel_manifest={"wheel": "sha"},
    )
    contract_file = dict(
        contract=contract,
        sha256=hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest(),
    )
    completion = dict(
        optimizer_steps=128,
        epoch=1.0,
        first_update_verified=True,
        max_backward_length=8192,
        finite_logged_losses=[3.0, 2.5],
    )
    values = {
        "runtime.json": dict(
            real_examples=2047,
            padded_examples=1,
            optimizer_steps=128,
            model_manifest=contract["model"],
            wheel_manifest=contract["wheel_manifest"],
            versions=training["versions"],
            gpus=[dict(name="NVIDIA L4", memory_mib=23034)] * 4,
        ),
        "exp005_contract.json": contract_file,
        "epoch_complete.json": completion,
        "first_update.json": dict(
            gradient_squared_norm=1.0,
            parameter_squared_delta=0.5,
            trainable_parameters=100,
            learning_rates=[5e-5 / 13],
            optimizer_step=2,
            initial_zero_lr_steps=[1],
        ),
        "adapter_config.json": dict(
            peft_type="LORA", r=16, lora_alpha=32, lora_dropout=0.05, target_modules="fixed-targets"
        ),
    }
    for name, value in values.items():
        (tmp_path / name).write_text(json.dumps(value))
    values["adapter_manifest.json"] = dict(
        epoch_complete=True,
        reload_verified=True,
        training={"epoch_complete": True, **completion},
        contract_sha256=module.first.sha(tmp_path / "exp005_contract.json"),
        files={
            "adapter_model.safetensors": "a" * 64,
            "adapter_config.json": module.first.sha(tmp_path / "adapter_config.json"),
        },
        serving_probability_check="pending_inference",
    )
    files = {module.PREFIX + name: "unread-url" for name in values}
    files[module.PREFIX + "adapter_model.safetensors"] = "never-download-weights"
    plan = dict(
        training_examples=2047,
        dev_examples=101,
        source_sha256="fixed-source",
        config_sha256=module.first.sha(tmp_path / "config.yaml"),
    )
    return module, values, files, plan, tmp_path


def test_training_completion_requires_full_epoch_and_published_adapter(evidence):
    module, *arguments = evidence
    result = module.audit(*arguments)
    assert result["complete"] and result["optimizer_steps"] == 128
    assert result["weight_bodies_downloaded"] is False


@pytest.mark.parametrize(
    "fault",
    [
        "partial_steps",
        "partial_epoch",
        "nonfinite_loss",
        "no_update",
        "zero_delta",
        "short_context",
        "unverified_reload",
        "missing_adapter",
        "different_source",
        "different_adapter_rank",
        "changed_contract",
        "wrong_gpu_count",
        "zero_learning_rate",
        "late_first_update",
    ],
)
def test_training_completion_rejects_incomplete_or_mismatched_evidence(evidence, fault):
    module, values, files, plan, directory = evidence
    if fault == "partial_steps":
        values["epoch_complete.json"]["optimizer_steps"] = 127
    elif fault == "partial_epoch":
        values["epoch_complete.json"]["epoch"] = 0.9
    elif fault == "nonfinite_loss":
        values["epoch_complete.json"]["finite_logged_losses"] = [float("nan")]
    elif fault == "no_update":
        values["epoch_complete.json"]["first_update_verified"] = False
    elif fault == "zero_delta":
        values["first_update.json"]["parameter_squared_delta"] = 0.0
    elif fault == "short_context":
        values["epoch_complete.json"]["max_backward_length"] = 4096
    elif fault == "unverified_reload":
        values["adapter_manifest.json"]["reload_verified"] = False
    elif fault == "missing_adapter":
        del files[module.PREFIX + "adapter_model.safetensors"]
    elif fault == "different_source":
        plan["source_sha256"] = "other-source"
    elif fault == "different_adapter_rank":
        values["adapter_config.json"]["r"] = 8
    elif fault == "changed_contract":
        values["exp005_contract.json"]["contract"]["training"]["effective_batch"] = 32
    elif fault == "wrong_gpu_count":
        values["runtime.json"]["gpus"] = values["runtime.json"]["gpus"][:2]
    elif fault == "zero_learning_rate":
        values["first_update.json"]["learning_rates"] = [0]
    elif fault == "late_first_update":
        values["first_update.json"]["optimizer_step"] = 3
    with pytest.raises(AssertionError):
        module.audit(values, files, plan, directory)


def test_training_completion_partial_checkpoint_is_not_success(evidence):
    module, values, files, plan, directory = evidence
    values = {
        "resume_required.json": dict(
            epoch_complete=False,
            worker_exit_code=0,
            resume_checkpoint="checkpoint-40",
            progress={"optimizer_steps": 40},
        )
    }
    result = module.audit(values, files, plan, directory)
    assert not result["complete"] and result["resume_required"]


@pytest.mark.parametrize("fault", [None, "repeated_warmup", "changed_launch_config"])
def test_training_completion_uses_pinned_resume_setting(evidence, monkeypatch, fault):
    module, values, files, plan, directory = evidence
    config = module.first.execution.config()
    config["training"]["resume_from"] = "/kaggle/input/saved-training/checkpoint-80"
    monkeypatch.setattr(module.first.execution, "config", lambda: copy.deepcopy(config))
    assert "resume_from" not in values["exp005_contract.json"]["contract"]["training"]
    values["first_update.json"].update(optimizer_step=81, initial_zero_lr_steps=[])
    if fault == "repeated_warmup":
        values["first_update.json"]["initial_zero_lr_steps"] = [1]
    elif fault == "changed_launch_config":
        (directory / "config.yaml").write_text("changed after launch")
    if fault:
        with pytest.raises(AssertionError):
            module.audit(values, files, plan, directory)
    else:
        result = module.audit(values, files, plan, directory)
        assert result["complete"] and result["optimizer_steps"] == 128


def test_training_completion_refuses_weight_download(evidence):
    module, _, _, _, directory = evidence
    with pytest.raises(ValueError, match="Refusing non-evidence"):
        module.small_json("unused", "adapter_model.safetensors", directory)
