"""Stage the byte-identical v9 resume archive for private Kaggle distribution."""

import hashlib
import json
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
stage = EXP / "artifacts/resume_dataset_v9"
stage.mkdir(parents=True, exist_ok=True)
config = yaml.safe_load((EXP / "config.yaml").read_text())
raw = (EXP / "artifacts/resume_full_v6_v9.zip").read_bytes()
assert hashlib.sha256(raw).hexdigest() == config["runtime"]["resume_checkpoint"]["archive_sha256"]
(stage / "full_generation_v6_v9.zip").write_bytes(raw)
(stage / "dataset-metadata.json").write_text(json.dumps({
    "title": "Gemma4 exp004 resume v9",
    "id": "kentookumura/gemma4-exp004-resume-v9",
    "licenses": [{"name": "other"}],
    "description": "Private execution checkpoint for exp004. Retains the first 17 task attempts and session logs from kernel version 9. Used only to resume the remaining tasks.",
}, indent=2) + "\n")
print(json.dumps({"private_dataset_stage": str(stage), "archive_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}))
