"""Inspect active CPU workers and the rejected submission push, read-only on Kaggle."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiments/exp004_budget_control_local_edit/artifacts/submission_v2"


def status(kernel):
    api = KaggleApi()
    api.authenticate()
    response = api.kernels_status(kernel)
    return {"kernel": kernel, "response": response}


kernels = [f"kentookumura/exp005-teacher-worker-{i:03d}" for i in range(1, 6)]
with ThreadPoolExecutor(max_workers=5) as pool:
    results = list(pool.map(status, kernels))
report = {"observed_at": datetime.now(UTC).isoformat(), "workers": results}
raw = json.dumps(report, default=str, ensure_ascii=False, indent=2) + "\n"
(OUT / "cpu_capacity.json").write_text(raw)
print(raw)
