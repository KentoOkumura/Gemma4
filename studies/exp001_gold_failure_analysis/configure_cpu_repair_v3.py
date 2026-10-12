"""Configure the approved two-environment test execution and tokenizer fixes."""

import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
path = EXP / "config.yaml"
config = yaml.safe_load(path.read_text())
repair = config["runtime"]["evaluation_environment"]
repair["revision"] = "repaired_v3"
repair["dependency_profiles"]["rich_218"] = {
    "replace_requirements": {"pygments": "Pygments==2.18.0"}
}
for id in ("rich_3296", "rich_3469"):
    repair["task_dependency_profiles"][id] = "rich_218"
task = next(
    json.loads(line)
    for line in (ROOT / "data/raw/tasks.jsonl").read_text().splitlines()
    if json.loads(line)["instance_id"] == "fastapi_14186"
)
probe = json.loads(
    (EXP / "artifacts/remaining_failure_analysis_v6/pydantic_matrix_probe.json").read_text()
)
repair["pydantic_matrix_tasks"] = {
    "fastapi_14186": {
        "profiles": ["pydantic_v1", "default"],
        "test_patch_sha256": hashlib.sha256(task["test_patch"].encode()).hexdigest(),
        "conditional_skips": {
            item["node"].rsplit("::", 1)[0].replace(".", "/")
            + ".py::"
            + item["node"].rsplit("::", 1)[1]: item["reason"]
            for item in probe["removed_complementary_skips"]
        },
    }
}
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print("Configured five isolated dependencies and the approved Pydantic v1/v2 test execution")
