"""Keep immutable dependency parts in private Kaggle Notebook outputs."""

from pathlib import Path


def configure_checkpoint_notebook(
    experiment, config, source_kernel, version, manifest_sha256, *, kind=None
):
    import jupytext

    experiment = Path(experiment)
    kind = kind or f"deps_saved_{version:03d}"
    specification = {
        "source_kernel": source_kernel,
        "manifest_sha256": manifest_sha256,
    }
    config["external_data"].setdefault("checkpoint_copies", {})[kind] = specification
    runtime = config["runtime"]["kaggle"]
    runtime[kind] = {
        "enable_gpu": False,
        "enable_internet": False,
        "machine_shape": None,
        "dataset_sources": [],
        "model_sources": [],
        "kernel_sources": [source_kernel],
        "docker_image": runtime["dependencies"]["docker_image"],
        "docker_image_pinning_type": "original",
        "include_experiment_sources": False,
        "bootstrap_files": ["config.yaml"],
    }
    if kind not in config["experiment"]["notebooks"]:
        config["experiment"]["notebooks"].append(kind)
    source = experiment / f"{experiment.name}_{kind}.py"
    code = """# %% [markdown]
# # Preserve an immutable dependency checkpoint
# Verify the source manifest and every file before saving the private output.

# %%
import hashlib
import json
import shutil
from pathlib import Path

import yaml


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Checkpoint copying runs on Kaggle CPU")
    config = yaml.safe_load(Path("config.yaml").read_text())
    specification = config["external_data"]["checkpoint_copies"][KIND]
    print(json.dumps({"stage": "checkpoint_copy_started",
                      "manifest_sha256": specification["manifest_sha256"]}), flush=True)
    matches = [path for path in Path("/kaggle/input").rglob("input_manifest.json")
               if file_sha(path) == specification["manifest_sha256"]]
    if not matches:
        raise ValueError("The completed source checkpoint is not attached")
    original = matches[0].parent
    manifest = json.loads(matches[0].read_text())
    destination = Path.cwd() / "artifacts/checkpoint"
    destination.mkdir(parents=True, exist_ok=True)
    interval = config["runtime"]["checkpoint_progress_interval_files"]
    for count, (name, expected) in enumerate(manifest["files"].items(), 1):
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Unsafe checkpoint path")
        item = original / relative
        if file_sha(item) != expected:
            raise ValueError("Checkpoint file changed: " + name)
        output = destination / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, output)
        if count == 1 or count % interval == 0 or count == len(manifest["files"]):
            print(json.dumps({"stage": "checkpoint_copy_progress",
                              "verified_files": count,
                              "total_files": len(manifest["files"])}), flush=True)
    shutil.copy2(matches[0], destination / "input_manifest.json")
    verification = {
        "all_files_verified": True,
        "manifest_sha256": specification["manifest_sha256"],
        "verified_files": len(manifest["files"]),
    }
    (destination / "verification.json").write_text(json.dumps(verification) + "\\n")
    print(json.dumps({
        "artifact_copy_finished": True,
        "manifest_sha256": specification["manifest_sha256"],
        "source": str(original), "output": str(destination),
    }), flush=True)
""".replace("[KIND]", "[" + repr(kind) + "]")
    source.write_text(code)
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    return kind
