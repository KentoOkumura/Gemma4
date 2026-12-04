"""Generate four Kaggle CPU notebooks without executing dependency preparation."""

import copy
from pathlib import Path

import jupytext
import yaml
from build_experiment import build_dependencies

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
path = experiment / "config.yaml"
config = yaml.safe_load(path.read_text())
workers = 4
config["external_data"]["dependency_parallel_workers"] = workers
config["external_data"]["dependency_partitions"] = {
    f"deps_worker_{index + 1:03d}": {"index": index, "count": workers, "total_issues": 5219}
    for index in range(workers)
}
for kind in config["external_data"]["dependency_partitions"]:
    settings = copy.deepcopy(config["runtime"]["kaggle"]["dependencies"])
    settings.update(include_experiment_sources=False, bootstrap_files=["config.yaml"])
    config["runtime"]["kaggle"][kind] = settings
    if kind not in config["experiment"]["notebooks"]:
        config["experiment"]["notebooks"].append(kind)
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
for kind in ("dependencies", *config["external_data"]["dependency_partitions"]):
    build_dependencies(kind)
    source = experiment / f"{experiment.name}_{kind}.py"
    notebook = jupytext.read(source)
    jupytext.write(notebook, source.with_suffix(".ipynb"))
    restored = jupytext.reads(jupytext.writes(notebook, fmt="py:percent"), fmt="py:percent")
    assert [(cell.cell_type, cell.source) for cell in notebook.cells] == [
        (cell.cell_type, cell.source) for cell in restored.cells
    ]
print("Generated four disjoint CPU dependency notebooks; no task install was executed locally")
