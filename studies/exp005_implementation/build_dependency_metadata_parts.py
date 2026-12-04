"""Create small private Kaggle transport notebooks below the API source limit."""

import hashlib
import json
import tarfile
from pathlib import Path

import jupytext
import yaml

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
bootstrap = experiment / "artifacts/dependency_bootstrap"
output = experiment / "artifacts/dependency_metadata_transport"
output.mkdir(exist_ok=True)
archive = output / "metadata.tar.xz"
with tarfile.open(archive, "w:xz", preset=6) as contents:
    for name in ("task_additions.json.xz", "source_specification.json", "ancestry.json", "public_tasks.jsonl"):
        contents.add(bootstrap / name, arcname=name)
config_path = experiment / "config.yaml"
config = yaml.safe_load(config_path.read_text())
parts, kernels = [], []
with archive.open("rb") as stream:
    while chunk := stream.read(550_000):
        number = len(parts) + 1
        kind = f"metadata_{number:03d}"
        name = f"{kind}.bin"
        target = output / name
        target.write_bytes(chunk)
        parts.append({"name": name, "sha256": hashlib.sha256(chunk).hexdigest()})
        notebook = experiment / f"{experiment.name}_{kind}.py"
        notebook.write_text(f'''# %% [markdown]
# # exp005 immutable source metadata part {number}
# Copy one verified transport part to a Kaggle output.

# %%
import hashlib
import json
import shutil
from pathlib import Path

import yaml

if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Metadata transport runs on Kaggle CPU")
    config = yaml.safe_load(Path("config.yaml").read_text())
    part = config["external_data"]["dependency_metadata_transport"]["parts"][{number - 1}]
    source = Path("artifacts/dependency_metadata_transport") / part["name"]
    destination = Path("artifacts") / part["name"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == part["sha256"]
    shutil.copy2(source, destination)
    print(json.dumps({{"metadata_transport_finished": True, "part": part}}), flush=True)
''')
        jupytext.write(jupytext.read(notebook), notebook.with_suffix(".ipynb"))
        if kind not in config["experiment"]["notebooks"]:
            config["experiment"]["notebooks"].append(kind)
        settings = dict(config["runtime"]["kaggle"]["dependencies"])
        settings.update(enable_internet=False, dataset_sources=[], kernel_sources=[],
                        bootstrap_files=["config.yaml", str(target.relative_to(experiment))],
                        include_experiment_sources=False)
        config["runtime"]["kaggle"][kind] = settings
        kernels.append("kentookumura/" + experiment.name.replace("_", "-") + "-" + kind.replace("_", "-"))
config["external_data"]["dependency_metadata_transport"] = {
    "input_root": "/kaggle/input", "parts": parts,
    "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
}
config["runtime"]["kaggle"]["dependencies"]["bootstrap_files"] = []
config["runtime"]["kaggle"]["dependencies"]["kernel_sources"] = kernels
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
print(json.dumps({"metadata_parts": len(parts), "archive_bytes": archive.stat().st_size, "kernels": kernels}))
