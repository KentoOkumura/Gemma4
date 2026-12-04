"""Pin the compatible wheels and rebuild the canonical training notebook only."""

import json
from pathlib import Path

import jupytext
import yaml
from build_experiment import build_train

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
OUT = EXP / "artifacts/boto_compatibility_review_20261030"


def main():
    evidence = json.loads((OUT / "evidence.json").read_text())
    config = yaml.safe_load((OUT / "before_config.yaml").read_text())
    current = yaml.safe_load((EXP / "config.yaml").read_text())
    wheels = {
        name: {key: entry[key] for key in ("version", "file", "sha256")}
        for name, entry in evidence["wheels"].items()
    }
    config["training"]["dependency_supplement"] = dict(
        wheels=wheels, required_versions=evidence["required_versions"]
    )
    config["runtime"]["kaggle"]["train"]["bootstrap_files"].extend(
        entry["file"] for entry in wheels.values()
    )
    assert current in (yaml.safe_load((OUT / "before_config.yaml").read_text()), config)
    (EXP / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    build_train()
    source = EXP / f"{EXP.name}_train.py"
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    print("Added SHA-pinned compatible SDK wheels; regenerated train only")


if __name__ == "__main__":
    main()
