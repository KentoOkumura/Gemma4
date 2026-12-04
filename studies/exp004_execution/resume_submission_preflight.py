"""Verify saved submission inputs and record current Kaggle state before resuming."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/submission_v2"
config = yaml.safe_load((EXP / "config.yaml").read_text())
reference = config["runtime"]["submission_packaging"]
assert reference["evaluated_kernel_version"] == 13
assert reference["archive_sha256"] == "0ab266c1fb7c9e221668cdebe3fbf255fe369054244db892bbdc170a7c8f70ee"
assert hashlib.sha256((EXP / reference["archive"]).read_bytes()).hexdigest() == reference["archive_sha256"]
smoke = json.loads((EXP / "artifacts/submission_smoke/submission_manifest.json").read_text())
assert smoke["source_sha256"] == hashlib.sha256((EXP / f"{EXP.name}_submission.py").read_bytes()).hexdigest()
assert smoke["config_sha256"] == hashlib.sha256((EXP / "config.yaml").read_bytes()).hexdigest()
assert smoke["submission_sha256"] == reference["archive_sha256"]
assert config["runtime"]["kaggle"]["submission"]["enable_gpu"] is False
assert config["runtime"]["kaggle"]["submission"]["enable_internet"] is False
assert not (OUT / "submission_identity.json").exists(), "Already submitted: inspect the saved ref"


def status(kernel):
    api = KaggleApi()
    api.authenticate()
    response = api.kernels_status(kernel)
    return {"kernel": kernel, "response": json.loads(str(response))}


kernels = [f"kentookumura/exp005-teacher-worker-{i:03d}" for i in range(1, 6)]
kernels.append("kentookumura/exp004-budget-control-local-edit-submission")
with ThreadPoolExecutor(max_workers=6) as pool:
    states = list(pool.map(status, kernels))
api = KaggleApi()
api.authenticate()
submissions = [{"ref": str(row.ref), "description": row.description,
                "date": row.date.isoformat() if row.date else None,
                "status": str(row.status), "error_description": row.error_description}
               for row in api.competition_submissions("gemma-4-developer-agent")]
assert not any(row["description"] == "exp004 text-request-v7 cpu-v2" for row in submissions), "A matching submission already exists"
report = {"observed_at": datetime.now(UTC).isoformat(), "states": states,
          "inputs_unchanged_since_local_verification": True,
          "submission_sha256": reference["archive_sha256"], "submissions": submissions}
path = OUT / "resume_preflight_20261025.json"
assert not path.exists(), "Preserve the initial resume check"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
