"""Extract the pinned tool parser for diagnosis; no model loading."""

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
wheel = ROOT / "experiments/exp002_issue_reproduction_verification/artifacts/wheelhouse_v29/vllm-0.19.1-cp38-abi3-manylinux_2_31_x86_64.whl"
assert hashlib.sha256(wheel.read_bytes()).hexdigest() == "6b29fdc200966eda4d0cc4d10b8c338ec32620bb069ad3629d8a78e3b35fd3fa"
output = EXP / "artifacts/official_source_inspection"
with zipfile.ZipFile(wheel) as archive:
    for name in archive.namelist():
        if name.endswith(".py") and "gemma" in name.lower() and "parser" in name.lower():
            target = output / name.replace("/", "_")
            target.write_bytes(archive.read(name))
            print(str(target.relative_to(EXP)))
