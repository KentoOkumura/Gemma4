"""Wait for the just-created private Dataset without uploading it again."""

import json
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import ENV, record  # noqa: E402

identifier = "kentookumura/exp005-external-inputs-seed"
while True:
    response = subprocess.run(["uv", "run", "kaggle", "datasets", "status", identifier,
                               "--format", "json"], cwd=root, env=ENV,
                              capture_output=True, text=True)
    if response.returncode:
        print(json.dumps({"seed_status_api_pending": response.stderr.strip()[-300:]}), flush=True)
    else:
        state = json.loads(response.stdout)["status"]
        print(json.dumps({"seed_dataset_state": state}), flush=True)
        if state == "ready":
            index = json.loads((experiment / "artifacts/dependency_seed/seed_index.json").read_text())
            record({"execution.dependency_seed": {"dataset": identifier, "state": "ready",
                    "file_count": len(index["mapping"])}})
            break
        if state in {"failed", "error"}:
            raise RuntimeError("Kaggle failed processing the private migration seed")
    time.sleep(30)
