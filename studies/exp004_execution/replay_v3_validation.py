"""Replay observed rejected calls through the pinned official argument validator."""

import ast
import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v3/artifacts/budget_control_local_edit"
metrics = json.loads((EXP / "metrics.json").read_text())
reference = metrics["evidence"]["implementation"]["official_skill_wrapper_reference"]
source = (EXP / reference["source"]).read_bytes()
assert hashlib.sha256(source).hexdigest() == reference["source_sha256"]
tree = ast.parse(source)
cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "RunSkillScriptTool")
method = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "run_async")
future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
module = ast.fix_missing_locations(ast.Module(body=[future, method], type_ignores=[]))
namespace = {}
exec(compile(module, reference["source"], "exec"), namespace)
official = namespace["run_async"]


class Toolset:
    async def _get_or_fetch_skill(self, name, invocation):
        assert name != "budget-control", "A valid call unexpectedly reached the replay registry"
        return None


async def run():
    count = 0
    for path in ROOT.glob("tasks/*/agent/attempt_001/traces/trace_*.json"):
        for step in json.loads(path.read_text())["steps"]:
            calls = step.get("tool_calls", [])
            if len(calls) != 1 or calls[0]["function_name"] != "run_skill_script":
                continue
            try:
                response = json.loads(step.get("observation", {}).get("content", ""))
            except (ValueError, TypeError):
                continue
            if response.get("error_code") not in {"INVALID_ARGUMENTS", "SKILL_NOT_FOUND"}:
                continue
            replay = await official(SimpleNamespace(_toolset=Toolset()), args=calls[0]["arguments"],
                                    tool_context=SimpleNamespace(invocation_id="offline-v3-replay"))
            assert replay == response, (path.name, step["step_id"], replay, response)
            count += 1
    assert count == 247
    return count


count = asyncio.run(run())
report = {
    "official_google_adk_version": reference["version"],
    "official_source_sha256": reference["source_sha256"],
    "rejected_calls_replayed": count, "exact_official_responses_reproduced": count,
    "script_executions": 0, "model_inference": False,
    "scope": "Recorded post-parser arguments through official pre-execution validation and missing-skill lookup",
}
(EXP / "artifacts/validation_replay_v3.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
