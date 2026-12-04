"""Pin compatible binary inputs and build the authorized training repair."""

import json
from pathlib import Path

import jupytext
import yaml
from build_experiment import build_train

EXP = Path("experiments/exp005_external_rebench_edit_sft")
OUT = EXP / "artifacts/vision_compatibility_review_20261030"
IDENTIFIER = "kentookumura/exp005-training-vision-wheels"


def main():
    evidence = json.loads((OUT / "evidence.json").read_text())
    before = yaml.safe_load((OUT / "before_config.yaml").read_text())
    config = yaml.safe_load((OUT / "before_config.yaml").read_text())
    policy = config["training"]["dependency_supplement"]
    for name in ("torchvision", "torchaudio"):
        policy["wheels"][name] = {key: evidence[name][key] for key in ("file", "sha256", "version")}
        policy["wheels"][name]["input_dir"] = "/kaggle/input/datasets/" + IDENTIFIER
        policy["required_versions"][name] = evidence[name]["version"]
    policy["import_versions"] = {"torchvision": "0.28.0+cu130", "torchaudio": "2.11.0+cu130"}
    config["training"]["vision_runtime"] = {"cuda_version": "13.0"}
    config["runtime"]["kaggle"]["train"]["dataset_sources"].append(IDENTIFIER)
    current = yaml.safe_load((EXP / "config.yaml").read_text())
    assert current in (before, config), "Unexpected config change"
    (EXP / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    build_train()
    source = EXP / f"{EXP.name}_train.py"
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    print("Pinned torchvision/torchaudio CUDA 13 wheels; training conditions unchanged")


if __name__ == "__main__":
    main()
