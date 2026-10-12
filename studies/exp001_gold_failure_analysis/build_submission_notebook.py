"""Build a CPU-only notebook that reproduces the verified baseline agent ZIP."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
text = (EXP / "exp001_budget_fit_baseline_rescore.py").read_text()
tree = ast.parse(text)
helpers = "\n\n\n".join(
    ast.get_source_segment(text, node)
    for node in tree.body
    if isinstance(node, ast.FunctionDef) and node.name in {"render_agent_files", "package_agent"}
)
source = """# %% [markdown]
# # exp001: package the verified agent for submission on CPU
# This notebook only creates the original four-file agent ZIP. Official scoring
# runs the submitted agent separately. Public tasks and evaluation caches are
# not read, so replaced competition inputs do not affect the packaged agent.
#
# ## Contents
# 1. Imports and fixed packaging helpers
# 2. Create the identical ZIP
# 3. Verify and record the output

# %%
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

"""
source += helpers
source += """


# %% [markdown]
# ## 2. Create the identical ZIP from config
# CPU and offline execution are sufficient. No model server or task evaluation
# is started. The source and config are included in the notebook bootstrap.

# %%
if __name__ == "__main__":
    STARTED = time.perf_counter()
    CONFIG_PATH = Path("config.yaml")
    CONFIG = yaml.safe_load(CONFIG_PATH.read_text())
    KAGGLE = Path.cwd() == Path("/kaggle/working")
    if not KAGGLE and os.environ.get("EXPERIMENT_ALLOW_LOCAL") != "1":
        raise RuntimeError("Run on Kaggle or use the explicit local smoke entry")
    OUTPUT = Path("artifacts") if KAGGLE else Path("artifacts/submission_smoke")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    AGENT_DIR, ZIP_PATH = package_agent(CONFIG, OUTPUT)

# %% [markdown]
# ## 3. Verify every file and the entire ZIP, then record actual execution
# Fail if anything differs from the previously evaluated submission. Expose
# submission.zip at the Kaggle working root for the competition submission API.

# %%
if __name__ == "__main__":
    SETTINGS = CONFIG["runtime"]["submission_packaging"]
    ZIP_SHA256 = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    if ZIP_SHA256 != SETTINGS["expected_zip_sha256"]:
        raise ValueError("Submission ZIP differs from the evaluated baseline")
    with zipfile.ZipFile(ZIP_PATH) as archive:
        FILE_SHA256 = {
            name: hashlib.sha256(archive.read(name)).hexdigest()
            for name in sorted(archive.namelist())
        }
    if FILE_SHA256 != CONFIG["reference"]["file_sha256"]:
        raise ValueError("Submission file contents differ from the evaluated baseline")
    if KAGGLE:
        ROOT_ZIP = Path(SETTINGS["output_file"])
        shutil.copyfile(ZIP_PATH, ROOT_ZIP)
        if hashlib.sha256(ROOT_ZIP.read_bytes()).hexdigest() != ZIP_SHA256:
            raise ValueError("Root submission ZIP differs from the verified output")
    MANIFEST = {
        "experiment": CONFIG["experiment"]["name"],
        "finished_at": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "submission_file": SETTINGS["output_file"],
        "submission_sha256": ZIP_SHA256,
        "file_sha256": FILE_SHA256,
        "source_sha256": hashlib.sha256(
            Path("exp001_budget_fit_baseline_submission.py").read_bytes()
        ).hexdigest(),
        "config_sha256": hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest(),
        "notebook_runtime_seconds": time.perf_counter() - STARTED,
        "model_generation_run": False,
        "task_evaluation_run": False,
        "execution_finished": True,
    }
    (OUTPUT / "submission_manifest.json").write_text(
        json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\\n"
    )
    print(json.dumps(MANIFEST, ensure_ascii=False, indent=2), flush=True)
"""
path = EXP / "exp001_budget_fit_baseline_submission.py"
path.write_text(source)
print(path.relative_to(ROOT))
