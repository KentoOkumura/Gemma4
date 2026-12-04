"""Verify transport metadata against saved inputs without running task installs."""

import json
import sys
import tempfile
from pathlib import Path

import jupytext
import yaml

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from dependency_inputs import rebuild_external_metadata  # noqa: E402

for kind in yaml.safe_load((experiment / "config.yaml").read_text())["experiment"]["notebooks"]:
    source = experiment / f"{experiment.name}_{kind}.py"
    notebook = jupytext.read(source)
    destination = source.with_suffix(".ipynb")
    jupytext.write(notebook, destination)
    restored = jupytext.reads(jupytext.writes(jupytext.read(destination), fmt="py:percent"), fmt="py:percent")
    assert [(cell.cell_type, cell.source) for cell in notebook.cells] == [
        (cell.cell_type, cell.source) for cell in restored.cells
    ]
if "--notebooks-only" in sys.argv:
    print(json.dumps({"notebook_roundtrip": True}))
    raise SystemExit(0)
settings = yaml.safe_load((experiment / "config.yaml").read_text())
settings["external_data"]["dependency_bootstrap_dir"] = str(experiment / "artifacts/dependency_bootstrap")
with tempfile.TemporaryDirectory(prefix="exp005-metadata-", dir="/tmp") as temporary:
    output = Path(temporary)
    (output / "raw").symlink_to(experiment / "artifacts/external_inputs/raw", target_is_directory=True)
    settings["external_data"]["dependency_source_cache_dir"] = str(output)
    rebuilt = rebuild_external_metadata(settings)
    print(json.dumps({"bootstrap_metadata_verified": str(rebuilt), "notebook_roundtrip": True}))
