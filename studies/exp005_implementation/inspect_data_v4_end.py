"""Read data v4 session status and bounded output inventory without changing jobs."""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from inspect_output_inventory import inspect

art = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
row = inspect({"kind": "data", "kernel": "kentookumura/exp005-external-rebench-edit-sft-data", "version": 4})
result = {"at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(), "remote": row}
target = art / "data_v4_end_observation_20261022.json"
target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(result, ensure_ascii=False, indent=2))
