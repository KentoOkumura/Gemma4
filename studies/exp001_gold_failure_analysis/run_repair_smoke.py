"""Run a diagnostic using exactly the wheel files staged for Kaggle."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
wheelhouse = ROOT / "experiments/exp001_budget_fit_baseline/artifacts/repair_wheelhouse"
manifest = json.loads((wheelhouse / "wheel_manifest.json").read_text())
for profile, settings in manifest["profiles"].items():
    command = ["uv", "run", "--isolated", "--no-project", "--python", "3.12"]
    for name in settings["files"]:
        command.extend(["--with", str(wheelhouse / name)])
    command.extend(
        ["python", str(Path(__file__).with_name("check_repair_plugins.py")), "--profile", profile]
    )
    subprocess.run(command, cwd=ROOT, check=True)
