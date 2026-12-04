"""Create the CPU verification notebook and its private input catalog."""
# ruff: noqa: I001 -- run_comparison sets the experiment import path first.

import argparse
import ast
import copy
import json
import shutil
import time

import jupytext
import requests
import run_comparison_20261031 as run
import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

from dataset_registration import create_private_dataset
from prepare_comparison_preservation_20261101 import DIRECTORY, KIND, KERNEL

DATASET = "kentookumura/exp005-comparison-v1-catalog-20261101"
ASSET = DIRECTORY / "config.yaml"
SOURCE = run.EXP / f"{run.EXP.name}_{KIND}.py"


def definitions(module, names=None):
    source = (run.EXP / module).read_text()
    return "\n\n".join(
        ast.get_source_segment(source, node)
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
        and (names is None or node.name in names)
    )


def build():
    assert not (DIRECTORY / "run.json").exists()
    config = run.execution.config()
    backup = DIRECTORY / "before_config.yaml"
    if not backup.exists():
        shutil.copyfile(run.EXP / "config.yaml", backup)
    plan = run.load(DIRECTORY / "plan.json")
    plan.update(maximum_file_bytes=4 * 1024**3, download_workers=8)
    run.execution.save(DIRECTORY / "plan.json", plan)
    dataset = DIRECTORY / "dataset"
    dataset.mkdir(exist_ok=True, mode=0o700)
    shutil.copyfile(DIRECTORY / "catalog.json", dataset / "comparison_urls.json")
    (dataset / "comparison_urls.json").chmod(0o600)
    run.execution.save(
        dataset / "dataset-metadata.json",
        dict(
            id=DATASET, title="exp005 comparison v1 catalog 20261101", licenses=[dict(name="other")]
        ),
    )
    policy = dict(
        plan=plan,
        catalog_sha256=run.sha(dataset / "comparison_urls.json"),
        catalog_dirs=[
            f"/kaggle/input/datasets/{DATASET}",
            "/kaggle/input/" + DATASET.split("/")[1],
        ],
    )
    ASSET.write_text(yaml.safe_dump(dict(comparison_preservation=policy), sort_keys=False))
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["training_checkpoint_v9"])
    runtime.update(
        kernel_id=KERNEL,
        kernel_sources=[],
        dataset_sources=[DATASET],
        enable_internet=True,
        bootstrap_dependency_files=[
            dict(source=str(ASSET.relative_to(run.ROOT)), destination="config.yaml")
        ],
    )
    if KIND not in config["experiment"]["notebooks"]:
        config["experiment"]["notebooks"].append(KIND)
    config["runtime"]["kaggle"][KIND] = runtime
    run.execution.write_config(config)
    text = """# %% [markdown]
# # Verify and preserve comparison v1 on Kaggle CPU
#
# Verify all sealed files plus the exact partial readout and server log.
# Preserve the original contract and 147 task results. Do not run any generation.

# %% [markdown]
# ## 1. Imports and safe file operations
# %%
import hashlib
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
import requests
import yaml

"""
    text += definitions(
        "comparison_resume.py",
        {"comparison_safe_file", "comparison_file_digest", "comparison_saved_records"},
    )
    text += "\n\n" + definitions("evaluation.py", {"comparison_files", "seal_comparison"})
    text += "\n\n# %% [markdown]\n# ## 2. Bounded retrieval and full file verification\n# %%\n"
    text += definitions("comparison_preservation.py")
    text += """

# %% [markdown]
# ## 3. Verify the private catalog and original version
# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full preservation must run on Kaggle")
    POLICY = yaml.safe_load(Path("config.yaml").read_text())["comparison_preservation"]
    CANDIDATES = {Path(root).resolve() / "comparison_urls.json"
                  for root in POLICY["catalog_dirs"]
                  if (Path(root) / "comparison_urls.json").is_file()}
    MATCHES = [path for path in CANDIDATES
               if comparison_file_digest(path) == POLICY["catalog_sha256"]]
    if len(MATCHES) != 1:
        raise ValueError("Private output catalog missing or changed")
    CATALOG = json.loads(MATCHES[0].read_text())
    PLAN = POLICY["plan"]
    print(json.dumps({"stage": "comparison_catalog_verified", "files": len(CATALOG),
                      "source_version": PLAN["source_version"]}), flush=True)

# %% [markdown]
# ## 4. Copy all pinned output files and verify saved task identities
# %%
if __name__ == "__main__":
    PROOF = preserve_comparison(Path("artifacts/comparison_preservation"), PLAN, CATALOG)

# %% [markdown]
# ## 5. Save verification receipt for inference v2
# %%
if __name__ == "__main__":
    print(json.dumps({"stage": "comparison_preservation_complete", "all_files_verified": True,
                      "source_files": PROOF["source_files_verified"],
                      "records": {key: len(value) for key,value in PROOF["records"].items()},
                      "manifest_sha256": PROOF["manifest_sha256"]}), flush=True)
"""
    SOURCE.write_text(text)
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    print(json.dumps(dict(kind=KIND, dataset=DATASET, source_files=len(plan["files"]))))


def register():
    path = DIRECTORY / "dataset_registration.json"
    api = KaggleApi()
    api.authenticate()
    state = run.load(path) if path.exists() else dict(dataset=DATASET, create_calls=0)
    rows = run.read_with_deadline(
        lambda: api.dataset_list(mine=True, search=DATASET.split("/")[1]), 90
    )
    exists = any(row and row.ref == DATASET for row in rows)
    if not exists and not state.get("acknowledged"):
        assert state["create_calls"] == 0, "Uncertain creation; inspect instead of recreating"
        state.update(create_calls=1, at_jst=run.now(), is_private=True)
        run.execution.save(path, state)
        result = create_private_dataset(api, DIRECTORY / "dataset")
        state["acknowledged"] = result["status"].lower() == "ok"
        run.execution.save(path, state)
    for _ in range(6):
        try:
            status = run.read_with_deadline(lambda: api.dataset_status(DATASET), 90)
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code not in {
                403,
                404,
                429,
                500,
                502,
                503,
                504,
            }:
                raise
            state["last_status_http"] = error.response.status_code
            run.execution.save(path, state)
            time.sleep(5)
            continue
        if status == "ready":
            rows = api.dataset_list(mine=True, search=DATASET.split("/")[1])
            row = next(row for row in rows if row and row.ref == DATASET)
            assert row.is_private and row.current_version_number == 1
            state.update(ready=True, version=1, verified_at_jst=run.now())
            run.execution.save(path, state)
            print(json.dumps(state))
            return
        if status in {"error", "failed"}:
            raise RuntimeError("Catalog registration failed")
        time.sleep(5)
    raise RuntimeError("Catalog not yet ready; observe without recreating")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build", "register", "sync"])
    action = parser.parse_args().action
    if action == "build":
        build()
    elif action == "register":
        register()
    else:
        jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
