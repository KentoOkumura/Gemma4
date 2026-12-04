"""Pin the parser remedy and archive the exact v9 regression input."""

import hashlib
import json
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
report = json.loads((EXP / "artifacts/v9_failure_readout.json").read_text())
raw = report["last_parser_input"]["inputs"]["model_output"]
fixture = {
    "kernel_version": 9,
    "instance_id": "requests_7309",
    "request_id": report["last_parser_input"]["request_id"],
    "recorded_at": report["last_parser_input"]["recorded_at"],
    "source_evidence": "artifacts/v9_failure_readout.json",
    "parser_source_sha256": report["parser_source_sha256"],
    "model_output_sha256": hashlib.sha256(raw.encode()).hexdigest(),
    "model_output": raw,
    "argument_text": report["exact_saved_input_probes"][0]["exact_argument_text"],
}
(EXP / "assets/parser_nonprogress_v9.json").write_text(
    json.dumps(fixture, ensure_ascii=False, indent=2) + "\n"
)
path = EXP / "config.yaml"
config = yaml.safe_load(path.read_text())
failure = config["runtime"]["server_failure_capture"]
failure["plugin_sha256"] = hashlib.sha256((EXP / "server_failure_capture.py").read_bytes()).hexdigest()
failure["parser_progress_guard"] = {
    "enabled": True,
    "revision": "array_progress_guard_v1",
    "source_sha256": hashlib.sha256((EXP / "parser_progress_guard.py").read_bytes()).hexdigest(),
    "on_nonprogress": "raise_value_error_use_official_fallback",
}
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
seal = json.loads((EXP / "artifacts/kaggle_inference_v9/artifacts/full_generation_v6/budget_control_local_edit/checkpoint_sha256.json").read_text())
print(json.dumps({"fixture_saved": True, "guard": failure["parser_progress_guard"], "v9_checkpoint_files": len(seal)}))
