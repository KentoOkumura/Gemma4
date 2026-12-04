"""Small local summaries for the authorized v11 comparison preparation."""

import ast
import hashlib
import json
from pathlib import Path

import yaml

EXP = Path("experiments/exp005_external_rebench_edit_sft")
config = yaml.safe_load((EXP / "config.yaml").read_text())
print(
    json.dumps(
        {
            "comparison": config["comparison"],
            "corpus_input": config["training"]["corpus_input"],
            "inference": config["runtime"]["kaggle"]["inference"],
            "repairs": config["external_data"].get("verified_environment_repairs"),
            "training_package": {
                k: v
                for k, v in config["runtime"]["kaggle"]["train"].items()
                if "bootstrap" in k or "include" in k
            },
        },
        indent=2,
    )
)
for name in ("adapter_manifest.json", "exp005_contract.json"):
    path = EXP / "artifacts/training_v11_completion_evidence_20261030" / name
    print(name, hashlib.sha256(path.read_bytes()).hexdigest())
for name in (
    "environment.py",
    "dependency_inputs.py",
    "exp005_external_rebench_edit_sft_inference.py",
):
    tree = ast.parse((EXP / name).read_text())
    print(name, [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))])
