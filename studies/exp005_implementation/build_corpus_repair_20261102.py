"""Prepare one CPU rebuild of the 2,148 immutable saved training examples."""

import argparse
import ast
import copy
import json
import subprocess
import sys
from pathlib import Path

import jupytext
import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts/corpus_repair_20261102"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402
from data_pipeline import digest, file_sha, save_json  # noqa: E402

KIND = "corpus_repair"
SOURCE = EXP / f"{EXP.name}_{KIND}.py"
ASSET = EXP / "assets/corpus_repair_config_20261102.yaml"
PLAN = ART / "plan.json"


def definitions(path, names=None):
    text = path.read_text()
    return "\n\n".join(
        ast.get_source_segment(text, node)
        for node in ast.parse(text).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
        and (names is None or node.name in names)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-v2", action="store_true")
    args = parser.parse_args()
    if (ART / "run.json").exists():
        job = json.loads((ART / "run.json").read_text())
        assert args.prepare_v2 and job["version"] == 1
        assert job["phase"] == "stopped_retry_not_authorized"
        backup = ART / "v1"
        backup.mkdir(exist_ok=True)
        for path in (
            SOURCE,
            SOURCE.with_suffix(".ipynb"),
            ASSET,
            PLAN,
            ART / "prepared.json",
            ART / "run.json",
            ART / "preflight.json",
        ):
            if not (backup / path.name).exists():
                (backup / path.name).write_bytes(path.read_bytes())
        for name in ("kernel-metadata.json", SOURCE.with_suffix(".ipynb").name):
            path = EXP / "kaggle" / KIND / name
            if not (backup / ("package_" + name)).exists():
                (backup / ("package_" + name)).write_bytes(path.read_bytes())
    else:
        assert not args.prepare_v2
    ART.mkdir(parents=True, exist_ok=True)
    cfg = execution.config()
    protected = {str(p.relative_to(ROOT)): file_sha(p) for p in EXP.glob(f"{EXP.name}_*.py")}
    protected.update(
        {str(p.relative_to(ROOT)): file_sha(p) for p in EXP.glob(f"{EXP.name}_*.ipynb")}
    )
    protected.pop(str(SOURCE.relative_to(ROOT)), None)
    protected.pop(str(SOURCE.with_suffix(".ipynb").relative_to(ROOT)), None)
    policy = cfg["training"]["corpus_input"]
    assert policy["version"] == 1
    token_policy = cfg["runtime"]["kaggle"]["data_worker_003"]["tokenizer_input"]
    plan = {
        "authorization": "2026-11-02 user: Kaggle上で教師2,148例を再構築・全件検証してください",
        "source": {
            "kernel": policy["kernel"],
            "version": 1,
            "manifest_sha256": policy["manifest_sha256"],
            "input_dirs": policy["input_dirs"],
        },
        "tokenizer": token_policy,
        "training_model": cfg["training"]["kaggle_model"],
        "revision": cfg["external_data"]["revision"],
        "issues": 5219,
        "example_counts": {"train": 2047, "dev": 101},
        "max_tokens": cfg["teacher"]["max_tokens"],
        "progress_every": 100,
        "dependencies": {"tokenizers": "0.23.1", "Jinja2": "3.1.6"},
        "output_path": "artifacts/training_corpus",
        "training_started": False,
        "implementation_sha256": {
            p: file_sha(EXP / p)
            for p in (
                "corpus_repair.py",
                "data_pipeline.py",
                "corpus_training_input.py",
                "training.py",
                "tokenizer_input.py",
            )
        },
    }
    assert plan["max_tokens"] == 8192
    runtime = copy.deepcopy(cfg["runtime"]["kaggle"]["corpus_training_input"])
    runtime.update(
        kernel_id="kentookumura/exp005-corpus-label-repair",
        kernel_sources=[policy["kernel"]],
        dataset_sources=[token_policy["dataset"]],
        enable_gpu=False,
        enable_internet=True,
        machine_shape=None,
        bootstrap_dependency_files=[
            {"source": str(ASSET.relative_to(ROOT)), "destination": "config.yaml"}
        ],
    )
    if KIND not in cfg["experiment"]["notebooks"]:
        cfg["experiment"]["notebooks"].append(KIND)
    cfg["runtime"]["kaggle"][KIND] = runtime
    ASSET.write_text(
        yaml.safe_dump(
            {"corpus_repair": {"plan": plan, "plan_sha256": digest(plan)}}, sort_keys=False
        )
    )
    imports = """# %% [markdown]
# # exp005: rebuild and verify all saved teacher labels
# CPU only. Preserve accepted examples, their order, repository splits and edit text.
# No task execution, model loading, training, comparison or submission.
#
# ## 1. Imports and fixed runtime dependencies

# %%
from __future__ import annotations
import hashlib
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
import yaml

if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("The complete corpus rebuild must run on Kaggle")
    ENTRY = yaml.safe_load(Path("config.yaml").read_text())["corpus_repair"]
    PLAN = ENTRY["plan"]
    print(json.dumps({"stage":"repair_start", "resource":"CPU", "training":False}), flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
        *[f"{name}=={version}" for name,version in PLAN["dependencies"].items()]], check=True)
    assert all(importlib.metadata.version(n) == v for n,v in PLAN["dependencies"].items())

# %% [markdown]
# ## 2. Hash validation and exact current-edit supervision

# %%
"""
    sections = [
        imports,
        definitions(
            EXP / "data_pipeline.py",
            {
                "digest",
                "file_sha",
                "save_json",
                "call_message",
                "render_current_edit",
                "validate_edit_supervision",
            },
        ),
        definitions(EXP / "training.py", {"validate_rows", "verify_input_manifest"}),
        definitions(EXP / "corpus_training_input.py", {"validate_training_examples"}),
        definitions(EXP / "tokenizer_input.py"),
        "# %% [markdown]\n# ## 3. Recover saved calls and verify rebuilt outputs\n\n# %%\n",
        definitions(EXP / "corpus_repair.py"),
        """
# %% [markdown]
# ## 4. Locate the pinned corpus and verify all tokenizer files

# %%
if __name__ == "__main__":
    assert digest(PLAN) == ENTRY["plan_sha256"]
    matches = {Path(p).resolve() for p in PLAN["source"]["input_dirs"]
        if (Path(p)/"input_manifest.json").is_file()
        and file_sha(Path(p)/"input_manifest.json") == PLAN["source"]["manifest_sha256"]}
    if len(matches) != 1:
        raise ValueError("Pinned source corpus missing or ambiguous")
    SOURCE = matches.pop()
    matches = {Path(p).resolve() for p in PLAN["tokenizer"]["input_dirs"]
        if (Path(p)/"tokenizer_manifest.json").is_file()
        and file_sha(Path(p)/"tokenizer_manifest.json") == PLAN["tokenizer"]["manifest_sha256"]}
    if len(matches) != 1:
        raise ValueError("Pinned tokenizer input missing or ambiguous")
    TOKENIZER_ROOT = matches.pop()
    TOKENIZER_MANIFEST = json.loads((TOKENIZER_ROOT/"tokenizer_manifest.json").read_text())
    TOKENIZER_CONFIG = {
        "training": {"kaggle_model": PLAN["training_model"]},
        "runtime": {
            "model_dir": "/kaggle/input/models/" + PLAN["tokenizer"]["serving_model"].lower(),
            "kaggle": {"corpus_repair": {"tokenizer_input": PLAN["tokenizer"]}},
        },
    }
    _, SERVING, TOKENIZER_PROOF = verified_teacher_tokenizer_input(
        TOKENIZER_CONFIG, "corpus_repair", Path("/tmp/exp005-corpus-repair-tokenizers")
    )
    TOKENIZER = RepairTokenizer(SERVING)
    print(json.dumps({"stage":"tokenizer_verified", "files":len(TOKENIZER_MANIFEST["files"]),
        "available_disk_bytes":shutil.disk_usage("/kaggle/working").free}), flush=True)

# %% [markdown]
# ## 5. Rebuild all train/dev examples and read them back for independent verification

# %%
if __name__ == "__main__":
    PROOF = rebuild_saved_corpus(SOURCE, PLAN["output_path"], TOKENIZER, PLAN)
    PROOF["tokenizer_manifest_sha256"] = file_sha(TOKENIZER_ROOT/"tokenizer_manifest.json")
    PROOF["tokenizer_files_verified"] = len(TOKENIZER_MANIFEST["files"])
    PROOF["dependency_versions"] = PLAN["dependencies"]
    save_json(Path("artifacts/corpus_repair_verification.json"), PROOF)

# %% [markdown]
# ## 6. Saved receipt; model training has not started

# %%
if __name__ == "__main__":
    print(json.dumps({"stage":"corpus_repair_verified", **PROOF}), flush=True)
""",
    ]
    SOURCE.write_text("\n\n".join(sections))
    subprocess.run(
        ["uv", "run", "ruff", "check", "--select", "I,F401", "--fix", str(SOURCE)], check=True
    )
    subprocess.run(["uv", "run", "ruff", "format", str(SOURCE)], check=True)
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    assert all(file_sha(ROOT / p) == sha for p, sha in protected.items())
    execution.write_config(cfg)
    save_json(PLAN, plan)
    save_json(
        ART / "prepared.json",
        {
            "protected_files": protected,
            "plan_sha256": digest(plan),
            "source_sha256": file_sha(SOURCE),
            "config_sha256": file_sha(ASSET),
        },
    )
    print(json.dumps({"source": str(SOURCE), "plan_sha256": digest(plan), "examples": 2148}))


if __name__ == "__main__":
    main()
