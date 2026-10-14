# %% [markdown]
# # exp003: package the original v19 agent for official submission
# The evaluated eleven-file ZIP is copied without changing its contents or ZIP
# metadata. Official scoring executes the agent separately on hidden tasks.
# This CPU notebook does not read public tasks, patches, or evaluation caches.
#
# ## Contents
# 1. Imports and original archive verification
# 2. Configuration and exact output copy
# 3. Execution evidence

# %%
from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml


def verified_archive(config):
    reference = config["reference"]
    payload = Path(reference["archive"]).read_bytes()
    if hashlib.sha256(payload).hexdigest() != reference["archive_sha256"]:
        raise ValueError("Original v19 ZIP changed")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or archive.testzip() is not None:
            raise ValueError("Original v19 ZIP has duplicate or corrupt members")
        file_sha256 = {
            name: hashlib.sha256(archive.read(name)).hexdigest() for name in sorted(names)
        }
    if file_sha256 != reference["file_sha256"]:
        raise ValueError("Original v19 ZIP members changed")
    return payload, file_sha256


# %% [markdown]
# ## 2. Configuration and exact output copy
# The bootstrap provides the config, source, and immutable archive. CPU and
# offline execution suffice. Local smoke writes only under artifacts; on Kaggle,
# submission.zip is exposed at the working root for the submission API.

# %%
if __name__ == "__main__":
    STARTED = time.perf_counter()
    CONFIG_PATH = Path("config.yaml")
    CONFIG = yaml.safe_load(CONFIG_PATH.read_text())
    KAGGLE = Path.cwd() == Path("/kaggle/working")
    if not KAGGLE and os.environ.get("EXPERIMENT_ALLOW_LOCAL") != "1":
        raise RuntimeError("Run on Kaggle or use the explicit local smoke entry")
    OUTPUT_NAME = CONFIG["runtime"]["submission_packaging"]["output_file"]
    if Path(OUTPUT_NAME).name != OUTPUT_NAME or not OUTPUT_NAME.endswith(".zip"):
        raise ValueError("Submission output must be a ZIP filename at the working root")
    OUTPUT = Path("artifacts") if KAGGLE else Path("artifacts/submission_smoke")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ZIP_PATH = Path(OUTPUT_NAME) if KAGGLE else OUTPUT / OUTPUT_NAME
    PAYLOAD, FILE_SHA256 = verified_archive(CONFIG)
    ZIP_PATH.write_bytes(PAYLOAD)
    ZIP_SHA256 = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    if ZIP_SHA256 != CONFIG["reference"]["archive_sha256"]:
        raise ValueError("Saved submission ZIP differs from the verified original")

# %% [markdown]
# ## 3. Execution evidence
# Record the exact archive, member, config, and source hashes. Packaging success
# is distinct from model evaluation and does not predict the hidden score.

# %%
if __name__ == "__main__":
    MANIFEST = {
        "experiment": CONFIG["experiment"]["name"],
        "finished_at": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "submission_file": OUTPUT_NAME,
        "submission_sha256": ZIP_SHA256,
        "file_sha256": FILE_SHA256,
        "source_sha256": hashlib.sha256(
            Path("exp003_v19_reference_reproduction_submission.py").read_bytes()
        ).hexdigest(),
        "config_sha256": hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest(),
        "notebook_runtime_seconds": time.perf_counter() - STARTED,
        "model_generation_run": False,
        "task_evaluation_run": False,
        "execution_finished": True,
    }
    (OUTPUT / "submission_manifest.json").write_text(
        json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(MANIFEST, ensure_ascii=False, indent=2), flush=True)
