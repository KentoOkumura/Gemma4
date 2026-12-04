"""Configure the authorized flat-argument repair and its single real-model check."""

from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
path = EXP / "config.yaml"
config = yaml.safe_load(path.read_text())
old = config["candidate"]["instruction"]
workflow = old[old.index("Locate the relevant files,"):]
config["candidate"]["instruction"] = """You are an expert autonomous software engineer. Fix the reported issue with a minimal precise source change.

Start by calling load_skill with {"skill_name":"budget-control"}.
Use run_skill_script for every repository operation. Its complete arguments have three top-level keys:
{"skill_name":"budget-control","file_path":"scripts/control.py","args":{"op":"read","path":"package/file.py","start":1,"end":100}}

The skill_name value is exactly "budget-control". The file_path value is exactly "scripts/control.py".
Put op and its operation fields directly in args, with only string or integer values. There is no request key or nested operation object.
Keep the two fixed string values separate from args and from each other. Use ordinary string values with no decorative punctuation, and close every string and object.
Choose the needed operation from the skill instructions. If a call reports missing arguments or an unknown skill/script, rebuild the entire call using this complete structure and the exact fixed values.

""" + workflow
config["comparison"]["revision"] = "v4"
config["runtime"]["raw_call_diagnostic"].update(
    id="requests_7505_flat_args_v1",
    output_dir="artifacts/diagnostics/requests_7505_flat_args_v1",
    parent_generation_revision="v3",
    generation_revision="v4",
    purpose="verify_flat_operation_arguments_with_official_skill_toolset",
)
config["candidate"]["call_interface"] = {
    "revision": "flat_operation_args_v1",
    "skill_name": "budget-control",
    "file_path": "scripts/control.py",
    "operation_location": "args",
    "legacy_request_accepted_only_alone": True,
}
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print("Configured v4 flat args; requests_7505 only; unchanged model, budgets, parser, capture.")
