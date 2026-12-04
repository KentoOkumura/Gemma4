"""Freeze verified v3 deployment inputs before investigation or repair."""

import hashlib
import json
import zipfile
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
metrics = json.loads((EXP / "metrics.json").read_text())
run = metrics["evidence"]["execution_runs"]["inference_v3"]
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((EXP / "config.yaml").read_bytes()) == run["config_sha256"]
for relative, expected in metrics["evidence"]["implementation"]["source_sha256"].items():
    assert sha((EXP / relative).read_bytes()) == expected, relative
target = EXP / "assets/execution_v3_source.zip"
manifest_path = target.with_name("execution_v3_source_manifest.json")
if target.exists():
    manifest = json.loads(manifest_path.read_text())
    assert sha(target.read_bytes()) == manifest["archive_sha256"]
    print("Existing immutable v3 archive verified.")
    raise SystemExit(0)
names = [
    "config.yaml", f"{EXP.name}_inference.py", f"{EXP.name}_control.py",
    "compare_runs.py", "prepare_notebooks.py", "skill/SKILL.md",
    "skill/scripts/control.py", "skill/assets/editor.py", "assets/parent_config.yaml",
]
files = {}
with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for name in names:
        raw = (EXP / name).read_bytes()
        files[name] = sha(raw)
        entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        entry.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(entry, raw)
manifest_path.write_text(json.dumps({
    "generation_revision": "v3", "kernel_version": 3,
    "archive_sha256": sha(target.read_bytes()), "files_sha256": files,
}, indent=2) + "\n")
print("Frozen verified v3 source and config.")
