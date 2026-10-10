# %% [markdown]
# # exp002_issue_reproduction_verification: attached wheelhouse input check
# CPU only. Confirm actual mounted paths and fixed archive hashes before GPU startup.
# This does not install packages, start a model, or evaluate tasks.
#
# ## Contents
# 1. Imports
# 2. Input path helper
# 3. Configuration and attached inputs
# 4. Verify required archive contents
# 5. Save the input-check evidence

# %% [markdown]
# ## 1. Imports
# %%
import hashlib
import json
from pathlib import Path

import yaml


# %% [markdown]
# ## 2. Input path helper
# The same input resolver as the inference notebook.
# %%
def resolve_wheelhouse(config, input_root=Path("/kaggle/input")):
    """Find the attached wheelhouse across Kaggle's input mount layouts."""
    required = list(config["runtime"]["official_wheels"])
    configured = Path(config["runtime"]["wheelhouse_dir"])
    if all((configured / name).is_file() for name in required):
        return configured
    candidates = {
        path.parent.resolve()
        for path in Path(input_root).rglob(required[0])
        if all((path.parent / name).is_file() for name in required)
    }
    if len(candidates) != 1:
        raise FileNotFoundError(
            f"Expected one attached official wheelhouse, found {sorted(map(str, candidates))}"
        )
    resolved = candidates.pop()
    print(json.dumps({"wheelhouse_path": str(resolved)}), flush=True)
    return resolved


# %% [markdown]
# ## 3. Configuration and attached inputs
# %%
CONFIG = yaml.safe_load(Path("config.yaml").read_text())
INPUT_ROOT = Path("/kaggle/input")
print(json.dumps({"input_directories": sorted(str(p) for p in INPUT_ROOT.iterdir())}), flush=True)
WHEELHOUSE = resolve_wheelhouse(CONFIG)
print(json.dumps({"wheelhouse_path": str(WHEELHOUSE)}), flush=True)

# %% [markdown]
# ## 4. Verify required archive contents
# %%
HASHES = {}
for NAME, EXPECTED in CONFIG["runtime"]["official_wheels"].items():
    HASHES[NAME] = hashlib.sha256((WHEELHOUSE / NAME).read_bytes()).hexdigest()
    if HASHES[NAME] != EXPECTED:
        raise ValueError(f"Official wheel content changed: {NAME}")

# %% [markdown]
# ## 5. Save the input-check evidence
# %%
EVIDENCE = {"passed": True, "wheelhouse_path": str(WHEELHOUSE), "file_sha256": HASHES}
Path("input_check.json").write_text(json.dumps(EVIDENCE, indent=2) + "\n")
print(json.dumps(EVIDENCE), flush=True)
