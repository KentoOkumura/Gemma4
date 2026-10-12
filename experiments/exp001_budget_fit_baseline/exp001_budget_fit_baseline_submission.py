# %% [markdown]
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


def render_agent_files(config):
    agent = config["agent"]
    sampling = agent["sampling"]
    thinking = sampling["thinking_config"]
    evaluation = agent["evaluation"]
    files = {
        "agent.yaml": (
            f"name: {agent['name']}\nmodel: {config['model']['name']}\n"
            "instruction: !include prompts/system.md\ntools:\n"
            + "".join(f"  - {tool}\n" for tool in agent["tools"])
            + "generate_content_config: !include configs/sampling.yaml\n"
        ),
        "configs/sampling.yaml": (
            f"temperature: {sampling['temperature']}\ntop_p: {sampling['top_p']}\n"
            f"max_output_tokens: {sampling['max_output_tokens']}\nthinking_config:\n"
            f"  thinking_budget: {thinking['thinking_budget']}\n"
            f"  include_thoughts: {str(thinking['include_thoughts']).lower()}\n"
        ),
        "eval_config.yaml": "evaluation:\n"
        + "".join(
            f"  {key}: {evaluation[key]}\n"
            for key in ("timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns")
        ),
        "prompts/system.md": agent["instruction"],
    }
    actual = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()}
    if actual != config["reference"]["file_sha256"]:
        raise ValueError("Agent files differ from archived Budget-Fit; contract change required")
    return files


def package_agent(config, output):
    files = render_agent_files(config)
    output = Path(output)
    agent_dir = output / "agent"
    if agent_dir.exists():
        shutil.rmtree(agent_dir)
    for name, text in files.items():
        path = agent_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    zip_path = output / "submission.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            # Stable ZIP metadata; the content hashes remain the primary proof.
            info = zipfile.ZipInfo(name, date_time=(2026, 10, 9, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name].encode())
    with zipfile.ZipFile(zip_path) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != set(files):
            raise ValueError("Agent ZIP failed content/CRC validation")
    return agent_dir, zip_path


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
        json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(MANIFEST, ensure_ascii=False, indent=2), flush=True)
