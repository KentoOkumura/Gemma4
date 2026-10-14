# %% [markdown]
# # exp003_v19_reference_reproduction: checkpoint input check
# CPU only. Locate the uploaded checkpoint and verify the saved files before resume.
# No model loading, dependency installation, or task evaluation.
#
# ## Contents
# 1. Imports
# 2. Checkpoint verification helpers
# 3. Configuration and mounted inputs
# 4. Verify checkpoint and save evidence

# %% [markdown]
# ## 1. Imports
# %%
import hashlib
import json
from pathlib import Path

import yaml


# %% [markdown]
# ## 2. Checkpoint verification helpers
# %%
def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_checkpoint(input_root, expected):
    candidates = [
        path.parent
        for path in Path(input_root).rglob("manifest.json")
        if sha256(path) == expected["manifest_sha256"]
        and (path.parent / "checkpoint_sha256.json").is_file()
    ]
    if len(candidates) != 1:
        raise ValueError(f"Expected one matching checkpoint, found {candidates}")
    checkpoint = candidates[0].resolve()
    seal_path = checkpoint / "checkpoint_sha256.json"
    if sha256(seal_path) != expected["seal_sha256"]:
        raise ValueError("Checkpoint seal changed")
    sealed = json.loads(seal_path.read_text())
    for relative, digest in sealed.items():
        path = (checkpoint / relative).resolve()
        if not path.is_relative_to(checkpoint) or not path.is_file():
            raise ValueError(f"Unsafe or missing checkpoint file: {relative}")
        if sha256(path) != digest:
            raise ValueError(f"Checkpoint file changed: {relative}")
    return {
        "passed": True,
        "checkpoint_dir": str(checkpoint),
        "checkpoint_files_verified": len(sealed),
        "manifest_sha256": sha256(checkpoint / "manifest.json"),
        "seal_sha256": sha256(seal_path),
    }


# %% [markdown]
# ## 3. Configuration and mounted inputs
# %%
if __name__ == "__main__":
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    INPUT_ROOT = Path("/kaggle/input")
    DIRECTORIES = sorted(str(p) for p in INPUT_ROOT.iterdir())
    RESUME_EXISTS = Path(CONFIG["runtime"]["resume_dir"]).is_dir()
    print(json.dumps({"input_directories": DIRECTORIES}), flush=True)
    print(json.dumps({"configured_resume_exists": RESUME_EXISTS}), flush=True)

# %% [markdown]
# ## 4. Verify checkpoint and save evidence
# %%
if __name__ == "__main__":
    EVIDENCE = check_checkpoint(INPUT_ROOT, CONFIG["runtime"]["kaggle"]["input_check"])
    Path("input_check.json").write_text(json.dumps(EVIDENCE, indent=2) + "\n")
    print(json.dumps(EVIDENCE), flush=True)
