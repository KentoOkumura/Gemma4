"""Compare fetched worker code cells while ignoring randomized notebook cell IDs."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

artifacts = (
    Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft/artifacts"
)
names = ("deps_worker_002_v4_source_probe.ipynb", "deps_worker_001_v5_source_probe.ipynb")
cells = []
for name in names:
    notebook = json.loads((artifacts / name).read_text())
    cells.append(
        [
            (
                cell["source"] if isinstance(cell["source"], str) else "".join(cell["source"])
            ).replace("deps_worker_002", "deps_worker_001")
            for cell in notebook["cells"]
            if cell["cell_type"] == "code"
        ]
    )
report = {
    "checked_at_utc": datetime.now(UTC).isoformat(),
    "code_cells_equal_except_worker_identifier": cells[0] == cells[1],
    "differing_code_cell_indices": [
        index for index, pair in enumerate(zip(*cells, strict=True)) if pair[0] != pair[1]
    ],
    "code_cell_counts": [len(value) for value in cells],
    "normalized_code_sha256": [
        hashlib.sha256(json.dumps(value).encode()).hexdigest() for value in cells
    ],
    "bootstrap_cell_equal": cells[0][0] == cells[1][0],
}
(artifacts / "worker002_v4_source_comparison.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
