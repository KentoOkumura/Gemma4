"""A continuation must preserve its scientific contract and verified full saved state."""

import copy
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def continuation(monkeypatch):
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "studies/exp005_implementation"))
    module = importlib.import_module("resume_training_v9_20261031")
    base = {
        "training": {
            "resume_from": None,
            "epochs": 1,
            "max_tokens": 8192,
            "learning_rate": 5e-5,
            "seed": 20261014,
            "effective_batch": 16,
        },
        "runtime": {
            "gpu_session_limit_seconds": 21528,
            "kaggle": {
                "train": {
                    "kernel_sources": ["kentookumura/exp005-corpus-training-input"],
                    "model_sources": ["fixed-model/2"],
                    "enable_gpu": True,
                }
            },
        },
    }
    scientific = {k: v for k, v in base["training"].items() if k != "resume_from"}
    scientific["real_example_count"] = 2047
    contract = {"training": scientific, "source_sha256": "fixed"}
    source = {"sha256": module.digest(contract), "contract": contract}
    receipt = dict(
        all_files_verified=True,
        source_version=9,
        source_kernel="kentookumura/exp005-external-rebench-edit-sft-train",
        checkpoint="checkpoint-95",
        optimizer_steps=95,
        total_optimizer_steps=128,
        sampler_position=1520,
        scheduler_last_epoch=95,
        rng_ranks_verified=4,
        optimizer_parameters=360,
        trainable_parameters=54476800,
        files_verified=26,
        epoch_complete=False,
        contract_sha256=source["sha256"],
    )
    return module, base, receipt, source


def test_training_continuation_changes_only_operational_input(continuation):
    module, base, receipt, source = continuation
    original = copy.deepcopy(base)
    candidate = module.continuation_config(base, receipt, source)
    assert base == original
    assert candidate["training"]["resume_from"] == module.RESUME_PATH
    candidate["training"]["resume_from"] = None
    assert candidate["runtime"]["kaggle"]["train"]["kernel_sources"].pop() == module.RESUME_KERNEL
    assert candidate == base


@pytest.mark.parametrize(
    "field,bad",
    [
        ("all_files_verified", False),
        ("source_version", 8),
        ("source_kernel", "other/kernel"),
        ("checkpoint", "checkpoint-72"),
        ("optimizer_steps", 72),
        ("total_optimizer_steps", 95),
        ("sampler_position", 0),
        ("scheduler_last_epoch", 0),
        ("rng_ranks_verified", 1),
        ("optimizer_parameters", 359),
        ("trainable_parameters", 1),
        ("files_verified", 25),
        ("epoch_complete", True),
        ("contract_sha256", "changed"),
    ],
)
def test_training_continuation_rejects_incomplete_preservation(continuation, field, bad):
    module, base, receipt, source = continuation
    receipt[field] = bad
    with pytest.raises(ValueError):
        module.continuation_config(base, receipt, source)


@pytest.mark.parametrize(
    "field,bad", [("epochs", 2), ("learning_rate", 1e-5), ("seed", 3), ("max_tokens", 4096)]
)
def test_training_continuation_rejects_training_change(continuation, field, bad):
    module, base, receipt, source = continuation
    base["training"][field] = bad
    with pytest.raises(ValueError, match="Scientific training contract changed"):
        module.continuation_config(base, receipt, source)


def test_training_continuation_rejects_modified_source_contract(continuation):
    module, base, receipt, source = continuation
    source["contract"]["source_sha256"] = "changed"
    with pytest.raises(ValueError, match="digest mismatch"):
        module.continuation_config(base, receipt, source)


def test_training_continuation_rejects_existing_resume_path(continuation):
    module, base, receipt, source = continuation
    base["training"]["resume_from"] = "/another/checkpoint"
    with pytest.raises(ValueError, match="already points"):
        module.continuation_config(base, receipt, source)


def test_training_continuation_rejects_duplicate_input(continuation):
    module, base, receipt, source = continuation
    base["runtime"]["kaggle"]["train"]["kernel_sources"].append(module.RESUME_KERNEL)
    with pytest.raises(ValueError, match="Duplicate"):
        module.continuation_config(base, receipt, source)
