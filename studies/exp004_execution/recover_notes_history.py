"""Read only this chat's saved tool outputs to recover its experiment notes."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
history = Path("/mnt/c/Users/kento/.codex/sessions/2026/10/14/rollout-2026-10-14T12-54-07-01a1388b-c7da-7b62-967d-920274731021.jsonl")
destination = EXP / "artifacts/notes_recovery"
destination.mkdir(exist_ok=True)
marker = "# exp004_budget_control_local_edit セッションノート"
matches = []


def strings(value, depth=0):
    if isinstance(value, dict):
        for child in value.values():
            yield from strings(child, depth)
    elif isinstance(value, list):
        for child in value:
            yield from strings(child, depth)
    elif isinstance(value, str):
        yield value
        if depth < 4 and value.startswith(("{", "[")):
            try:
                yield from strings(json.loads(value), depth + 1)
            except (ValueError, RecursionError):
                pass


for number, line in enumerate(history.open()):
    row = json.loads(line)
    payload = row.get("payload", {})
    if payload.get("type") not in {"function_call_output", "custom_tool_call_output"}:
        continue
    for i, value in enumerate(strings(payload)):
        if marker not in value or "\n## 現在の作業" not in value:
            continue
        candidate = value[value.index(marker):]
        name = f"output_{number}_{i}.txt"
        (destination / name).write_text(candidate)
        matches.append({"file": name, "date": row.get("timestamp"), "length": len(candidate), "headings": [s for s in candidate.splitlines() if s.startswith("### ")][-8:]})
(destination / "index.json").write_text(json.dumps(matches, ensure_ascii=False, indent=2))
print(json.dumps(matches, ensure_ascii=False, indent=2))
