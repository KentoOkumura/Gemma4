"""Fresh retraining must not inherit the adapter trained with the old labels."""

import importlib
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[1]


def test_current_training_uses_verified_repaired_corpus_and_no_old_checkpoint():
    cfg = yaml.safe_load((EXP / "config.yaml").read_text())
    train, runtime = cfg["training"], cfg["runtime"]
    policy = train["corpus_input"]
    assert policy["kernel"] == "kentookumura/exp005-corpus-label-repair"
    assert policy["version"] == 2
    assert policy["manifest_sha256"] == (
        "0ef6e866b31a29896e5ea23b31c5f4694af7fb2b1f9595b0a921f621dcec2452"
    )
    assert policy["expected_issues"] == 5219
    assert train["corpus_dir"] in policy["input_dirs"]
    assert train["resume_from"] is None and train["job_deadline_unix"] is None
    assert "training_resume_input" not in runtime
    assert runtime["kaggle"]["train"]["kernel_sources"] == [policy["kernel"]]
    assert "training_resume_input.py" not in runtime["kaggle"]["train"]["bootstrap_files"]
    assert train["epochs"] == 1 and train["max_tokens"] == 8192
    assert train["effective_batch"] == 16
    assert runtime["notebook_time_limit_hours"] == 12
    assert runtime["gpu_session_limit_seconds"] == 43200


def test_retraining_does_not_enable_implicit_checkpoint_loading(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    training = importlib.import_module("training")
    cfg = yaml.safe_load((EXP / "config.yaml").read_text())
    generated = training.axolotl_config(
        cfg,
        "kaggle",
        cfg["training"]["model_dir"],
        cfg["training"]["tokenizer_dir"],
        tmp_path / "data",
        tmp_path / "output",
    )
    assert generated["base_model"] == cfg["training"]["model_dir"]
    assert generated["auto_resume_from_checkpoints"] is False
    assert "resume_from_checkpoint" not in generated
    assert "lora_model_dir" not in generated
