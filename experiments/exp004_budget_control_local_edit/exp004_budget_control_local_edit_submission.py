# %% [markdown]
# # exp004: package the evaluated agent for official submission
# Copy the exact evaluated eight-file agent ZIP pinned in config.yaml. The official
# scoring service runs this agent on hidden tasks. The development-only parser
# guard, recording plugins, public patches, and evaluation caches are not in it.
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
import platform
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml


def verified_archive(config):
    reference = config["runtime"]["submission_packaging"]
    payload = Path(reference["archive"]).read_bytes()
    if hashlib.sha256(payload).hexdigest() != reference["archive_sha256"]:
        raise ValueError("Evaluated agent ZIP changed")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or archive.testzip() is not None:
            raise ValueError("Evaluated agent ZIP has duplicate or corrupt members")
        file_sha256 = {
            name: hashlib.sha256(archive.read(name)).hexdigest() for name in sorted(names)
        }
    if file_sha256 != reference["file_sha256"]:
        raise ValueError("Evaluated agent ZIP members changed")
    return payload, file_sha256


# %% [markdown]
# ## 2. Configuration and exact output copy
# CPU and offline execution suffice. No competition input is read. The bootstrap
# provides the immutable archive, config, and source. On Kaggle the output ZIP is
# written to the working root; explicit local smoke writes under artifacts.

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
    if ZIP_SHA256 != CONFIG["runtime"]["submission_packaging"]["archive_sha256"]:
        raise ValueError("Saved submission ZIP differs from the evaluated original")

# %% [markdown]
# ## 3. Execution evidence
# Packaging completion is distinct from model evaluation and scoring. The
# measured duration covers this packaging code, not the full Notebook session.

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
            Path("exp004_budget_control_local_edit_submission.py").read_bytes()
        ).hexdigest(),
        "config_sha256": hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest(),
        "packaging_elapsed_seconds": time.perf_counter() - STARTED,
        "notebook_runtime_seconds": None,
        "model_generation_run": False,
        "task_evaluation_run": False,
        "parser_guard_in_submission": False,
        "execution_finished": True,
    }
    (OUTPUT / "submission_manifest.json").write_text(
        json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(MANIFEST, ensure_ascii=False, indent=2), flush=True)
