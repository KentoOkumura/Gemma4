# %% [markdown]
# # Consolidate immutable dependency checkpoints
# Copy complete saved parts on Kaggle CPU. Preserve every original manifest byte.
# ## Contents
# 1. Imports and configuration
# 2. Source and capacity checks
# 3. Copy and verify every file
# 4. Save verification evidence

# %% [markdown]
# ## 1. Imports and configuration

# %%
import hashlib
import json
import shutil
from pathlib import Path

import yaml

GROUP_ID = "deps_merge_016"


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_relative(name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Unsafe checkpoint path")
    return path


# %% [markdown]
# ## 2. Source and capacity checks


# %%
def copy_group(config, kind, input_root, destination):
    plan = config["external_data"]["dependency_consolidation"]
    group = next(g for g in plan["groups"] if g["kind"] == kind)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    candidates = {}
    for path in Path(input_root).rglob("input_manifest.json"):
        candidates.setdefault(file_sha(path), path)
    originals, total_bytes = [], 0
    for part in group["parts"]:
        sha = part["manifest_sha256"]
        if sha not in candidates:
            raise ValueError("An immutable source manifest is not attached")
        original = candidates[sha]
        manifest = json.loads(original.read_text())
        if (
            manifest["revision"] != plan["revision"]
            or manifest["preparation_source_sha256"] != plan["preparation_source_sha256"]
            or manifest["source_manifest_sha256"] != plan["source_manifest_sha256"]
        ):
            raise ValueError("Attached checkpoint has a different preparation contract")
        items = {"input_manifest.json": sha, **manifest["files"]}
        if len(items) != len(manifest["files"]) + 1:
            raise ValueError("Source manifest contains itself")
        for name in items:
            path = original.parent / safe_relative(name)
            if not path.resolve().is_relative_to(original.parent.resolve()):
                raise ValueError("Checkpoint file escapes the source directory")
            total_bytes += path.stat().st_size
        originals.append((sha, original.parent, items))
    maximum = config["runtime"]["dependency_consolidation_max_bytes"]
    reserve = config["external_data"]["dependency_min_disk_free_bytes"]
    if total_bytes > maximum or total_bytes + reserve > shutil.disk_usage(destination).free:
        raise RuntimeError("Insufficient bounded output capacity for complete checkpoint group")
    print(
        json.dumps(
            {
                "stage": "consolidation_started",
                "group": kind,
                "source_parts": len(originals),
                "total_bytes": total_bytes,
            }
        ),
        flush=True,
    )

    # Copy and verify every file.
    files = {}
    interval = config["runtime"]["checkpoint_progress_interval_files"]
    for sha, original, items in originals:
        for name, expected in items.items():
            relative = Path("parts") / sha / safe_relative(name)
            source, target = original / name, destination / relative
            if file_sha(source) != expected:
                raise ValueError("Original checkpoint file hash mismatch: " + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            if file_sha(target) != expected:
                raise ValueError("Copied checkpoint file hash mismatch: " + name)
            files[str(relative)] = expected
            if len(files) == 1 or len(files) % interval == 0:
                print(
                    json.dumps({"stage": "checkpoint_copy_progress", "verified_files": len(files)}),
                    flush=True,
                )

    # Save verification evidence.
    manifest = {
        "plan_sha256": plan["plan_sha256"],
        "source_manifests": [sha for sha, _, _ in originals],
        "files": files,
        "output_bytes": total_bytes,
    }
    path = destination / "input_manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    proof = {
        "all_files_verified": True,
        "verified_files": len(files),
        "manifest_sha256": file_sha(path),
        "output_bytes": total_bytes,
    }
    (destination / "verification.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps({"artifact_copy_finished": True, **proof}), flush=True)
    return proof


# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Dependency consolidation runs only on Kaggle CPU")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    copy_group(CONFIG, GROUP_ID, "/kaggle/input", Path.cwd() / "artifacts/checkpoint")
