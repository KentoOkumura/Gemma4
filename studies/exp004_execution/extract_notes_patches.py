"""Extract this chat's earlier notes patches as recovery data, without executing them."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "experiments/exp004_budget_control_local_edit/artifacts/notes_recovery"
history = Path("/mnt/c/Users/kento/.codex/sessions/2026/10/14/rollout-2026-10-14T12-54-07-01a1388b-c7da-7b62-967d-920274731021.jsonl")
reports = []
for number, line in enumerate(history.open()):
    if number <= 1939 or number >= 4880:
        continue
    row = json.loads(line)
    payload = row.get("payload", {})
    if payload.get("type") not in {"function_call", "custom_tool_call"}:
        continue
    source = payload.get("input", payload.get("arguments", ""))
    if "SESSION_NOTES" not in source:
        continue
    (DEST / f"call_{number}.txt").write_text(source)
    patches = []
    if source.startswith("*** Begin Patch"):
        patches = [source]
    else:
        for match in re.finditer(r'apply_patch\(("(?:\\.|[^"\\])*")\)', source):
            patches.append(json.loads(match[1]))
        for match in re.finditer(r'apply_patch\(`([\s\S]*?)`\)', source):
            patches.append(match[1])
    sections = []
    for patch in patches:
        parts = re.split(r"(?=\*\*\* (?:Update|Add|Delete) File:)", patch)
        for part in parts:
            if "exp004_budget_control_local_edit/SESSION_NOTES.md" in part.splitlines()[0]:
                sections.append(part.removesuffix("*** End Patch"))
    if sections:
        (DEST / f"patch_{number}.txt").write_text("\n".join(sections))
    reports.append({"row": number, "timestamp": row["timestamp"], "patches": len(sections), "headings": re.findall(r"\+?### [^\n\\]+", "\n".join(sections))})
(DEST / "patch_index.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2))
print(json.dumps(reports, ensure_ascii=False, indent=2))
