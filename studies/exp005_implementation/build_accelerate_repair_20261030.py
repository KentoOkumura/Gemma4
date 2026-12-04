"""Pin the inspected dependency repair and regenerate only train; never dispatch."""

import hashlib
import importlib.util
import json
from pathlib import Path

import jupytext
import yaml
from build_experiment import build_train

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"


def main():
    spec = importlib.util.spec_from_file_location("repair_training", EXP / "training.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = (EXP / "assets/accelerate_1_15_0_bnb.py.txt").read_bytes()
    inspection = json.loads((ART / "accelerate_import_review_20261030/evidence.json").read_text())
    expected = inspection["files"]["accelerate/utils/bnb.py"]
    assert hashlib.sha256(raw).hexdigest() == expected
    repaired = module.repair_accelerate_bnb_imports(raw.decode()).encode()
    rule = dict(
        version="1.15.0",
        source_sha256=expected,
        repaired_sha256=hashlib.sha256(repaired).hexdigest(),
    )
    path = EXP / "config.yaml"
    config = yaml.safe_load(path.read_text())
    baseline = yaml.safe_load(
        (ART / "training_config_before_accelerate_repair_20261030.yaml").read_text()
    )
    config["training"].pop("dependency_repairs", None)
    assert config == baseline, "Unexpected configuration change"
    config["training"]["dependency_repairs"] = {"accelerate_bnb_import": rule}
    path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    build_train()
    source = EXP / f"{EXP.name}_train.py"
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    (ART / "accelerate_import_review_20261030/bnb_repaired.py").write_bytes(repaired)
    print(json.dumps(rule))


if __name__ == "__main__":
    main()
