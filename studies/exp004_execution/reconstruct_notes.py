"""Reconstruct notes from a saved full read and subsequent recorded text edits."""

import ast
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
DEST = EXP / "artifacts/notes_recovery"
text = (DEST / "output_1939_33.txt").read_text()
assert text.endswith("次はquotaの利用可能性の確認とKaggleでの実モデル検証。\n")
index = json.loads((DEST / "patch_index.json").read_text())
errors, applied = [], []
for item in index:
    row = item["row"]
    if row == 1975:
        tree = ast.parse((Path(__file__).parent / "prepare_launch_v3_20261020.py").read_text())
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                call = node.value
                if isinstance(call.func, ast.Attribute) and call.func.attr == "replace":
                    old, new = map(ast.literal_eval, call.args)
                    if old in text:
                        text = text.replace(old, new)
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                call = node.value
                if isinstance(call.func, ast.Attribute) and ast.unparse(call.func) == "notes.write_text":
                    text += ast.literal_eval(call.args[0].right)
        applied.append({"row": row, "kind": "literal text updates from saved helper"})
    path = DEST / f"patch_{row}.txt"
    if path.exists():
        chunks = re.split(r"^@@[^\n]*\n", path.read_text(), flags=re.MULTILINE)[1:]
        for chunk in chunks:
            lines = [s for s in chunk.splitlines(keepends=True) if s[:1] in {" ", "+", "-"}]
            old = "".join(s[1:] for s in lines if s[0] in {" ", "-"})
            new = "".join(s[1:] for s in lines if s[0] in {" ", "+"})
            if text.count(old) == 1:
                text = text.replace(old, new, 1)
                applied.append({"row": row, "kind": "patch", "old_chars": len(old), "new_chars": len(new)})
            elif new not in text:
                errors.append({"row": row, "old": old, "new": new, "matches": text.count(old)})
    source = (DEST / f"call_{row}.txt").read_text()
    try:
        command = json.loads(source).get("cmd", "")
    except ValueError:
        command = ""
    for match in re.finditer(r"cat >> experiments/exp004_budget_control_local_edit/SESSION_NOTES.md <<'EOF'\n(.*?)\nEOF", command, re.DOTALL):
        text += match[1] + "\n"
        applied.append({"row": row, "kind": "literal shell append"})

(DEST / "reconstructed_before_repair.md").write_text(text)
report = {"applied": applied, "errors": errors, "length": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest()}
(DEST / "reconstruction.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({"edits": len(applied), "errors": errors, "length": len(text)}, ensure_ascii=False, indent=2))
