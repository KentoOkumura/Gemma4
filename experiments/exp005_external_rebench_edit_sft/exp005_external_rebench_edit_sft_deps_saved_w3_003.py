# %% [markdown]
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
    specification = config["external_data"]["checkpoint_copies"]["deps_saved_w3_003"]
    matches = [
        path
        for path in Path("/kaggle/input").rglob("input_manifest.json")
        if file_sha(path) == specification["manifest_sha256"]
    ]
    if not matches:
        raise ValueError("The completed source checkpoint is not attached")
    original = matches[0].parent
    manifest = json.loads(matches[0].read_text())
    destination = Path.cwd() / "artifacts/checkpoint"
    destination.mkdir(parents=True, exist_ok=True)
    for name, expected in manifest["files"].items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Unsafe checkpoint path")
        item = original / relative
        if file_sha(item) != expected:
            raise ValueError("Checkpoint file changed: " + name)
        output = destination / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, output)
    shutil.copy2(matches[0], destination / "input_manifest.json")
    verification = {
        "all_files_verified": True,
        "manifest_sha256": specification["manifest_sha256"],
        "verified_files": len(manifest["files"]),
    }
    (destination / "verification.json").write_text(json.dumps(verification) + "\n")
    print(
        json.dumps(
            {
                "artifact_copy_finished": True,
                "manifest_sha256": specification["manifest_sha256"],
                "source": str(original),
                "output": str(destination),
            }
        ),
        flush=True,
    )
