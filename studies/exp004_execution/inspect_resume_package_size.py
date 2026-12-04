"""Inspect preserved resume files and bootstrap size without changing them."""

import io
import json
import zipfile
from collections import Counter
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
with zipfile.ZipFile(EXP / "artifacts/resume_full_v6_v9.zip") as archive:
    groups = Counter()
    for info in archive.infolist():
        groups["sessions" if info.filename.startswith("sessions/") else "checkpoint"] += info.compress_size
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as compact:
        for name in archive.namelist():
            if not name.startswith("sessions/"):
                compact.writestr(name, archive.read(name))
print(json.dumps({"compressed_bytes": dict(groups), "checkpoint_only_zip_bytes": len(buffer.getvalue())}))
