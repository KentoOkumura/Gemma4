"""Prepare the authorized call-interface repair without starting GPU jobs."""

import copy
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
frozen = json.loads((EXP / "assets/execution_v2_source_manifest.json").read_text())
config["comparison"]["revision"] = "v3"
config["comparison"]["baseline_generation_revision"] = "v2"
config["comparison"]["baseline_source_sha256"] = frozen["files_sha256"][f"{EXP.name}_control.py"]
config["candidate"]["instruction"] = """You are an expert autonomous software engineer. Fix the reported issue with a minimal precise source change.
Start by calling load_skill with {"skill_name":"budget-control"}.
Use only run_skill_script for repository operations. Every call MUST include all three separate keys: skill_name, file_path, args.
Always use skill_name="budget-control" and file_path="scripts/control.py". Put one operation OBJECT directly in args.request; do not encode it as a JSON string.
Complete argument-format example (choose the needed operation for this task):
{"skill_name":"budget-control","file_path":"scripts/control.py","args":{"request":{"op":"search","pattern":"**/*.py","text":"identifier"}}}
Never omit skill_name or file_path, place them inside args, or combine them into one string. If the tool reports missing arguments, correct the complete call instead of inventing another skill or script.
Locate the relevant files, read the needed lines, edit using SEARCH/REPLACE, verify with one compile check or existing targeted test, correct if needed, and call submit_patch immediately.
Never modify tests, repair pre-existing test breakages, refactor unrelated code, or use a full test suite. For documentation code tasks, edit executable examples under docs_src/.
Follow the controller responses about allowed operations and remaining budget. Do not force a dummy Python change for a legitimate configuration or documentation fix.
Keep the original 28 budgeted operations and 8-minute session limit. Retain the controller's conservative instruction to submit after operation 27. Official submit_patch is not charged a tool operation but must finish within the same session time.
No extra agent or reproduction script is available.
"""
parser_path = EXP / "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt"
config["call_interface_reference"] = {
    "package": "vllm", "version": "0.19.1",
    "source": str(parser_path.relative_to(EXP)),
    "source_sha256": hashlib.sha256(parser_path.read_bytes()).hexdigest(),
    "wheel_sha256": config["runtime"]["original_wheel_sha256"]["vllm-0.19.1-cp38-abi3-manylinux_2_31_x86_64.whl"],
}
assert config["runtime"]["resume_dir"] is None
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
history = metrics["evidence"].setdefault("implementation_history", {})
if "v2" not in history:
    history["v2"] = copy.deepcopy(metrics["evidence"]["implementation"])
current = metrics["evidence"]["implementation"]
current["revision"] = "v3"
for key in ("test_exp_passed", "check_exp_passed", "validate_exp_passed",
            "official_compile_checked", "official_skill_sandbox_checked", "full_model_comparison_run"):
    current[key] = False
current["official_skill_wrapper_reference"]["official_budget_executor_exercised"] = False
metrics["evidence"]["call_interface_repair"] = {
    "revision": "v3", "authorized_at": datetime.now(UTC).isoformat(),
    "user_instruction": "呼び出しを修正して継続する",
    "frozen_v2_source_archive": "assets/execution_v2_source.zip",
    "frozen_v2_source_archive_sha256": frozen["archive_sha256"],
    "structured_operation_payload": True, "legacy_json_string_accepted": True,
    "model_generation_started": False, "gpu_blocker": "quota_remaining_zero",
    "mixes_v2_candidate_results": False, "new_baseline_generation_started": False,
}
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print("Prepared revision v3; frozen v2 control source retained; no GPU launch.")
