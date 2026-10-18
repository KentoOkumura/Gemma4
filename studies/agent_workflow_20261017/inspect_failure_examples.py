"""Inspect tool actions for reviewed failures, without model reasoning or execution."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
IDS = ("rich_4079", "fastapi_14099", "rich_3777", "fastapi_14371")
with (ROOT / "studies/exp001_public_error_analysis/failure_causes.csv").open() as stream:
    causes = {row["instance_id"]: row for row in csv.DictReader(stream)}
result = {}
for task_id in IDS:
    cause = causes[task_id]
    trace = json.loads((ROOT / cause["trace_path"]).read_text())
    actions = []
    reproduction_scripts = []
    for step in trace["steps"]:
        for call in step.get("tool_calls", []):
            args = call.get("arguments", {})
            if call["function_name"] == "write_file" and "repro.py" in str(args):
                reproduction_scripts.append({"step_id": step["step_id"], "arguments": args})
            observation = step.get("observation", {}).get("content", "")
            try:
                observation = json.loads(observation)
            except (ValueError, TypeError):
                pass
            if call["function_name"] == "run_command":
                actions.append({"step_id": step["step_id"], "command": args, "result": observation})
    result[task_id] = {
        "cause": cause["cause"],
        "trace": cause["trace_path"],
        "commands": actions,
        "reproduction_scripts": reproduction_scripts,
    }
(HERE / "failure_example_commands.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n"
)
for task_id, entry in result.items():
    print(task_id, entry["cause"])
    for action in entry["commands"]:
        command = str(action["command"].get("command", ""))
        observation = action["result"]
        print("STEP", action["step_id"], command[:240])
        if isinstance(observation, dict):
            print("RESULT", observation.get("status"), observation.get("exit_code"))
            for key in ("stdout", "stderr", "error_message"):
                value = observation.get(key)
                if value and (
                    observation.get("exit_code", 0) != 0
                    or any(
                        token in command for token in ("pytest", "unittest", "compile", "repro.py")
                    )
                ):
                    print(key, str(value)[-800:])
    for script in entry["reproduction_scripts"]:
        print(
            "REPRO SCRIPT",
            script["step_id"],
            json.dumps(script["arguments"], ensure_ascii=False)[:2000],
        )
