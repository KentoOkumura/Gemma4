# %% [markdown]
# # exp006: copy the evaluated agent ZIP for official submission
# Preserve the exact archive from inference version 1. This CPU notebook creates
# the submission output without rerunning model generation or public evaluation.
#
# ## Contents
# 1. Imports and evaluated archive verification
# 2. Configuration and exact output copy
# 3. Execution evidence

# %%
from __future__ import annotations

import hashlib
import io
import json
import os
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml


def verified_archive(config):
    settings = config["runtime"]["submission_packaging"]
    payload = Path(settings["archive"]).read_bytes()
    if hashlib.sha256(payload).hexdigest() != settings["archive_sha256"]:
        raise ValueError("Evaluated agent ZIP changed")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or archive.testzip() is not None:
            raise ValueError("Evaluated agent ZIP has duplicate or corrupt members")
        file_sha256 = {
            name: hashlib.sha256(archive.read(name)).hexdigest() for name in sorted(names)
        }
    if file_sha256 != config["reference"]["file_sha256"]:
        raise ValueError("Evaluated agent ZIP members changed")
    return payload, file_sha256


# %% [markdown]
# ## 2. Configuration and exact output copy
# The bootstrap supplies the immutable archive, config, and source. On Kaggle,
# copy the ZIP to the working root. Local smoke writes only under artifacts.

# %%
if __name__ == "__main__":
    STARTED = time.perf_counter()
    CONFIG_PATH = Path("config.yaml")
    CONFIG = yaml.safe_load(CONFIG_PATH.read_text())
    SETTINGS = CONFIG["runtime"]["submission_packaging"]
    KAGGLE = Path.cwd() == Path("/kaggle/working")
    if not KAGGLE and os.environ.get("EXPERIMENT_ALLOW_LOCAL") != "1":
        raise RuntimeError("Run on Kaggle or use the explicit local smoke entry")
    OUTPUT_NAME = SETTINGS["output_file"]
    if Path(OUTPUT_NAME).name != OUTPUT_NAME or not OUTPUT_NAME.endswith(".zip"):
        raise ValueError("Submission output must be a ZIP filename at the working root")
    OUTPUT = Path("artifacts") if KAGGLE else Path("artifacts/submission_smoke")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ZIP_PATH = Path(OUTPUT_NAME) if KAGGLE else OUTPUT / OUTPUT_NAME
    PAYLOAD, FILE_SHA256 = verified_archive(CONFIG)
    ZIP_PATH.write_bytes(PAYLOAD)
    ZIP_SHA256 = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    if ZIP_SHA256 != SETTINGS["archive_sha256"]:
        raise ValueError("Saved submission ZIP differs from the evaluated original")

# %% [markdown]
# ## 3. Execution evidence
# Packaging duration is distinct from Notebook runtime and submission scoring.

# %%
if __name__ == "__main__":
    MANIFEST = {
        "experiment": CONFIG["experiment"]["name"],
        "finished_at": datetime.now(UTC).isoformat(),
        "submission_file": OUTPUT_NAME,
        "submission_sha256": ZIP_SHA256,
        "file_sha256": FILE_SHA256,
        "evaluated_kernel": SETTINGS["evaluated_kernel"],
        "evaluated_kernel_version": SETTINGS["evaluated_kernel_version"],
        "source_sha256": hashlib.sha256(
            Path("exp006_budget_aware_official_tools_submission.py").read_bytes()
        ).hexdigest(),
        "config_sha256": hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest(),
        "packaging_elapsed_seconds": time.perf_counter() - STARTED,
        "notebook_runtime_seconds": None,
        "model_generation_run": False,
        "task_evaluation_run": False,
        "execution_finished": True,
    }
    (OUTPUT / "submission_manifest.json").write_text(
        json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(MANIFEST, ensure_ascii=False, indent=2), flush=True)
