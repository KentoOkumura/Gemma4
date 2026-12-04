"""Record the approved private upload scope and the observed resumed worker."""

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import record  # noqa: E402

artifacts = experiment / "artifacts"
state = json.loads((artifacts / "execution_state.json").read_text())
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())
assert heartbeat["process_id"] == state["process_id"]
assert (datetime.now(UTC) - datetime.fromisoformat(heartbeat["at"])).total_seconds() < 120
os.kill(state["process_id"], 0)
record(
    {
        "execution.user_authorization": {
            "private_dataset_uploads": True,
            "kaggle_owner": "kentookumura",
            "payloads": [
                "external_inputs",
                "training_wheels",
                "teacher_corpus",
                "adapters",
                "checkpoints",
                "evaluation_results",
            ],
            "competition_submission": False,
            "user_reply": "上記のprivate Datasetへの送信と続行を承認",
        },
        "execution.runner.process_id": state["process_id"],
        "execution.runner.observed_heartbeat": heartbeat["at"],
        "execution.input_preparation.snapshot_receipts": len(
            list((artifacts / "snapshot-receipts").glob("*.json"))
        ),
    },
    status="running",
)
