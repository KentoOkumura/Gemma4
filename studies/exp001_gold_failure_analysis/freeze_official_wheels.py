"""Store original mutable harness wheels alongside the private repair input."""

import hashlib
import json
import shutil
from pathlib import Path

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
original = json.loads((EXP / "artifacts/kaggle_v2/artifacts/manifest.json").read_text())
expected = {
    name: sha
    for name, sha in original["contract"]["wheelhouse"]["files"].items()
    if name.endswith(".whl")
}
api = KaggleApi()
api.authenticate()
version = 29
output = EXP / f"artifacts/official_wheel_versions/{version}"
output.mkdir(parents=True, exist_ok=True)
overrides = {}
for name in (
    "adk_eval_core-0.1.0-py3-none-any.whl",
    "adk_submission-0.2.13-py3-none-any.whl",
    "swegemma-0.2.10-py3-none-any.whl",
    "google_adk-1.36.1-py3-none-any.whl",
):
    path = output / name
    if not path.exists():
        api.dataset_download_file(
            f"metric/gemma-4-developer-agent-wheelhouse/{version}",
            name,
            path=str(output),
            quiet=True,
        )
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
        raise ValueError(f"Original wheel content mismatch: {name}")
    shutil.copy2(path, EXP / f"artifacts/repair_wheelhouse/official__{name}")
    overrides[name] = expected[name]
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
config["runtime"]["original_wheel_sha256"] = expected
config["runtime"]["official_override_wheels"] = overrides
for kind in ("audit", "inference"):
    config["runtime"]["kaggle"][kind]["dataset_sources"] = [
        item.removesuffix("/29") for item in config["runtime"]["kaggle"][kind]["dataset_sources"]
    ]
config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True, width=1000))
print(json.dumps({"original_wheel_count": len(expected), "overrides": overrides}))
