"""Publish the explicitly approved immutable source seed as a private Dataset."""

import ast
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from dependency_inputs import stage_dependency_seed  # noqa: E402
from run_execution import record, save  # noqa: E402

config_path = experiment / "config.yaml"
config = yaml.safe_load(config_path.read_text())
if "dependencies" not in config["experiment"]["notebooks"]:
    config["experiment"]["notebooks"].insert(1, "dependencies")
core = []
for filename, name in [
    ("prepare_external_dependencies.py", "prepare_one"),
    ("prepare_external_dependencies.py", "ensure_task_snapshot"),
    ("environment.py", "restore_snapshot"),
]:
    text = (experiment / filename).read_text()
    node = next(node for node in ast.parse(text).body if getattr(node, "name", None) == name)
    core.append(ast.get_source_segment(text, node))
config["external_data"].update(
    dependency_preparation_source_sha256=hashlib.sha256("\n".join(core).encode()).hexdigest(),
    dependency_upload_shard_bytes=2 * 1024**3,
    dependency_source_cache_dir="/tmp/exp005-external-sources",
    dependency_python_cache_dir="/tmp/exp005-python-downloads",
    dependency_git_cache_dir="/tmp/exp005-git-cache",
    dependency_deadline_margin_seconds=600,
    dependency_dirs=[],
    dependency_execution="kaggle",
)
seed_id = "kentookumura/exp005-external-inputs-seed"
seed_mount = "/kaggle/input/datasets/" + seed_id
config["external_data"]["input_dir"] = seed_mount
config["runtime"]["kaggle"]["dependencies"] = {
    "enable_gpu": False,
    "enable_internet": True,
    "machine_shape": None,
    "dataset_sources": [seed_id],
    "model_sources": [],
    "docker_image": config["runtime"]["kaggle"]["build"]["docker_image"],
    "docker_image_pinning_type": "original",
}
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
staged = experiment / "artifacts/dependency_seed"
if staged.exists():
    shutil.rmtree(staged)
index = stage_dependency_seed(config, experiment / "artifacts/external_inputs", staged)
save(
    staged / "dataset-metadata.json",
    {
        "id": seed_id,
        "title": "exp005 external inputs seed",
        "licenses": [{"name": "other"}],
    },
)
print(
    json.dumps(
        {
            "stage": "dependency_seed_staged",
            "files": len(index["mapping"]),
            "bytes": sum((staged / name).stat().st_size for name in index["mapping"].values()),
        }
    ),
    flush=True,
)
api = KaggleApi()
api.authenticate()
matches = [
    row
    for row in api.dataset_list(mine=True, search="exp005-external-inputs-seed")
    if row.ref == seed_id
]
if matches:
    raise RuntimeError(
        "The migration seed already exists; inspect it before publishing another version"
    )
subprocess.run(
    [
        "uv",
        "run",
        "kaggle",
        "datasets",
        "create",
        "-p",
        str(staged),
        "--dir-mode",
        "tar",
        "--keep-tabular",
    ],
    cwd=root,
    check=True,
)
while True:
    response = subprocess.run(
        ["uv", "run", "kaggle", "datasets", "status", seed_id, "--format", "json"],
        capture_output=True,
        text=True,
        check=True,
    )
    state = json.loads(response.stdout)["status"]
    print(json.dumps({"seed_dataset_state": state}), flush=True)
    if state == "ready":
        break
    if state in {"error", "failed"}:
        raise RuntimeError("The migration seed failed Kaggle processing")
    time.sleep(30)
record(
    {
        "execution.dependency_seed": {
            "dataset": seed_id,
            "state": "ready",
            "file_count": len(index["mapping"]),
        }
    }
)
