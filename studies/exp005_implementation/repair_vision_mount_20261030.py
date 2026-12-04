"""Repair explicit input layouts after v5 failed; this script never dispatches."""

import json
import shutil
from pathlib import Path

import jupytext
import yaml
from build_experiment import build_train

EXP = Path("experiments/exp005_external_rebench_edit_sft")
ART = EXP / "artifacts"
OUT = ART / "vision_mount_repair_20261030"


def main():
    job = json.loads((ART / "training_v5_run_20261030.json").read_text())
    assert job["version"] == 5 and job["phase"] == "failed_retry_not_authorized"
    assert "FileNotFoundError" in job["log_tail"] and "torchvision-0.28.0" in job["log_tail"]
    OUT.mkdir(exist_ok=True)
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    if not (OUT / "before_config.yaml").exists():
        for name in ("config.yaml", f"{EXP.name}_train.py", f"{EXP.name}_train.ipynb"):
            shutil.copyfile(EXP / name, OUT / ("before_" + name))
    for name in ("torchvision", "torchaudio"):
        entry = config["training"]["dependency_supplement"]["wheels"][name]
        entry.pop("input_dir", None)
        entry["input_dirs"] = ["/kaggle/input/datasets/kentookumura/exp005-training-vision-wheels", "/kaggle/input/exp005-training-vision-wheels"]
    (EXP / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    build_train()
    source = EXP / f"{EXP.name}_train.py"
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    print("Prepared explicit-layout repair; no retry dispatched")


if __name__ == "__main__":
    main()
