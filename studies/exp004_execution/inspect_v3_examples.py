"""Print bounded examples from the verified v3 traces for root-cause inspection."""

import json
from collections import Counter
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v3/artifacts/budget_control_local_edit"
groups = Counter()
examples = {}
warnings = []
for path in sorted(ROOT.glob("tasks/*/agent/attempt_001/traces/trace_*.json")):
    trace = json.loads(path.read_text())
    for step in trace["steps"]:
        calls = step.get("tool_calls", [])
        if len(calls) != 1 or calls[0]["function_name"] != "run_skill_script":
            continue
        content = step.get("observation", {}).get("content", "")
        try:
            obs = json.loads(content)
        except (ValueError, TypeError):
            continue
        args = calls[0]["arguments"]
        if obs.get("error_code"):
            label = obs["error_code"] + ":" + str(sorted(args))
            groups[label] += 1
            if label not in examples:
                examples[label] = {"task": path.stem, "step": step["step_id"], "arguments": args,
                                   "observation": obs, "message_excerpt": step.get("message", "")[:350]}
        elif obs.get("status") == "warning" and len(warnings) < 2:
            warnings.append({"task": path.stem, "step": step["step_id"], "status": obs.get("status"), "stderr": obs.get("stderr")})
print(json.dumps({"groups": dict(groups), "examples": examples, "warnings": warnings}, ensure_ascii=False, indent=2)[:18000])
