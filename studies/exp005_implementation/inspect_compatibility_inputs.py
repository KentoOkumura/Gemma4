"""Read small saved task metadata and receipts without executing external code."""

import json
from pathlib import Path

EXP = Path("experiments/exp005_external_rebench_edit_sft")
ROOT = EXP / "artifacts/kaggle_outputs/env_prepare-v1/artifacts/environment_repair"
for task in json.loads((EXP / "assets/environment_repair_tasks.json").read_text()):
    receipt = json.loads(
        (ROOT / "dependency_receipts" / (task["instance_id"] + ".json")).read_text()
    )
    print(json.dumps({
        "instance_id": task["instance_id"],
        "repo": task["repo"],
        "base_commit": task["base_commit"],
        "install_config": task["install_config"],
        "build_requirements": receipt.get("build_requirements"),
        "requirements": receipt.get("requirements"),
    }, indent=2))
