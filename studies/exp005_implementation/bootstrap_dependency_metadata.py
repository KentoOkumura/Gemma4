"""Transfer only immutable row additions; reconstruct exact task JSON on Kaggle."""

import json
import lzma
import shutil
from pathlib import Path

import pyarrow.parquet as pq
import yaml

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
inputs = experiment / "artifacts/external_inputs"
output = experiment / "artifacts/dependency_bootstrap"
output.mkdir(exist_ok=True)
manifest = json.loads((inputs / "input_manifest.json").read_text())
parquet = next((inputs / "raw").rglob("*.parquet"))
columns = [
    name
    for name in pq.ParquetFile(parquet).schema_arrow.names
    if name not in {"interface", "pr_description"}
]
extra = {}
with (inputs / "tasks.jsonl").open() as stream:
    for line in stream:
        row = json.loads(line)
        extra[row["instance_id"]] = {key: value for key, value in row.items() if key not in columns}
with lzma.open(output / "task_additions.json.xz", "wt", encoding="utf-8", preset=9) as stream:
    json.dump(extra, stream)
(output / "task_additions.json.gz").unlink(missing_ok=True)
for name in ("ancestry.json", "public_tasks.jsonl"):
    shutil.copy2(inputs / name, output / name)
specification = {
    "revision": manifest["revision"],
    "dataset": manifest["dataset"],
    "parquet_files": manifest["parquet_files"],
    "columns": columns,
    "additions_file": "task_additions.json.xz",
    "expected_files": {
        name: manifest["files"][name]
        for name in ("tasks.jsonl", "ancestry.json", "public_tasks.jsonl")
    },
}
(output / "source_specification.json").write_text(json.dumps(specification))
config_path = experiment / "config.yaml"
config = yaml.safe_load(config_path.read_text())
config["external_data"]["dependency_bootstrap_dir"] = "artifacts/dependency_bootstrap"
config["runtime"]["kaggle"]["dependencies"]["dataset_sources"] = []
config["runtime"]["kaggle"]["dependencies"]["bootstrap_files"] = [
    str(path.relative_to(experiment)) for path in output.iterdir() if path.is_file()
]
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
print(
    json.dumps(
        {"dependency_bootstrap_bytes": sum(path.stat().st_size for path in output.iterdir())}
    )
)
