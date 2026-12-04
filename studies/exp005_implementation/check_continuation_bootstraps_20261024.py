"""Read-only concise comparison of continued worker bootstrap conditions."""

# ruff: noqa: I001
import copy
import json
import yaml
import run_corpus_parallel_20261023 as chain
from corpus_parallel import parallel_config_digest

config = chain.repair.execution.config()
kind = "data_worker_003"
entry = config["runtime"]["kaggle"][kind]
mapping = next(x for x in entry["bootstrap_dependency_files"] if x["destination"] == "config.yaml")
frozen = yaml.safe_load((chain.repair.execution.ROOT / mapping["source"]).read_text())
original = yaml.safe_load(
    (chain.EXP / "assets/corpus_workers_001_004_config_20261023.yaml").read_text()
)
expected = copy.deepcopy(original)
expected["runtime"]["kaggle"][kind] = entry
expected["external_data"]["corpus_parallel"] = config["external_data"]["corpus_parallel"]
print(
    json.dumps(
        {
            "same": frozen == expected,
            "top_level_differences": [
                key
                for key in frozen.keys() | expected.keys()
                if frozen.get(key) != expected.get(key)
            ],
            "runtime_differences": [
                key
                for key in frozen["runtime"]
                if frozen["runtime"][key] != expected["runtime"].get(key)
            ],
            "logical_conditions_equal": parallel_config_digest(frozen)
            == parallel_config_digest(original),
        },
        ensure_ascii=False,
    )
)
