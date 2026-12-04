"""Freeze the executed revision before changing the candidate interface."""

import hashlib
import json
import zipfile
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
names = [
    "config.yaml", "exp004_budget_control_local_edit_inference.py",
    "exp004_budget_control_local_edit_control.py", "compare_runs.py",
    "prepare_notebooks.py", "skill/SKILL.md", "skill/scripts/control.py",
    "skill/assets/editor.py",
]
target = EXP / "assets/execution_v2_source.zip"
if target.exists():
    raise SystemExit("Executed revision is already frozen; refusing to replace it")
manifest = {}
with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for name in names:
        raw = (EXP / name).read_bytes()
        manifest[name] = hashlib.sha256(raw).hexdigest()
        entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        entry.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(entry, raw)
(EXP / "assets/execution_v2_source_manifest.json").write_text(
    json.dumps({"archive_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "files_sha256": manifest}, indent=2) + "\n"
)
print("Frozen executed version 2 source and config.")
