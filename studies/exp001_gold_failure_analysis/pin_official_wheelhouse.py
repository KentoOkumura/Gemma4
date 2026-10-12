"""Find the immutable official dataset version matching the original run."""

import hashlib
import json
from pathlib import Path

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi
from requests.exceptions import HTTPError

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
api = KaggleApi()
api.authenticate()
slug = "metric/gemma-4-developer-agent-wheelhouse"
status = json.loads(api.dataset_status(slug, format="json(current_version_number)"))
latest = status["current_version_number"]
expected = config["runtime"]["official_wheels"]
for version in range(latest, 0, -1):
    output = EXP / f"artifacts/official_wheel_versions/{version}"
    output.mkdir(parents=True, exist_ok=True)
    observed = {}
    for name in expected:
        try:
            api.dataset_download_file(f"{slug}/{version}", name, path=str(output), quiet=True)
        except HTTPError as error:
            if error.response.status_code != 404:
                raise
            observed[name] = "missing"
            continue
        observed[name] = hashlib.sha256((output / name).read_bytes()).hexdigest()
    print(
        json.dumps({"version": version, "sha256": observed, "matches": observed == expected}),
        flush=True,
    )
    if observed == expected:
        for kind in ("inference", "audit"):
            sources = config["runtime"]["kaggle"][kind]["dataset_sources"]
            config["runtime"]["kaggle"][kind]["dataset_sources"] = [
                f"{slug}/{version}" if item.startswith(slug) else item for item in sources
            ]
        config["runtime"]["official_wheelhouse_version"] = version
        config_path.write_text(
            yaml.safe_dump(config, sort_keys=False, allow_unicode=True, width=1000)
        )
        print(f"Pinned matching official dataset version {version}")
        break
else:
    raise RuntimeError("No official dataset version matches the original wheel hashes")
