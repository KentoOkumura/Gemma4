"""Configure the user-approved requests_7505 capture without changing agent inputs."""

import hashlib
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
path = EXP / "config.yaml"
config = yaml.safe_load(path.read_text())
config["runtime"]["raw_call_diagnostic"] = {
    "enabled": True,
    "id": "requests_7505_raw_v1",
    "task_ids": ["requests_7505"],
    "output_dir": "artifacts/diagnostics/requests_7505_raw_v1",
    "performance_result": False,
    "parent_generation_revision": "v3",
    "capture_source_sha256": hashlib.sha256((EXP / "raw_call_capture.py").read_bytes()).hexdigest(),
    "vllm_source_sha256": {
        "serving": "1f60379d22c80bbea2580ff6674ea679f932af401c7934c786ded98682e91f24",
        "parser": config["call_interface_reference"]["source_sha256"],
    },
}
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print("Configured one requests_7505 diagnostic; agent and vLLM generation settings retained")
