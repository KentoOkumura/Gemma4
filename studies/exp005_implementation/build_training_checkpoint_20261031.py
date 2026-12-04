"""Prepare a CPU preservation run while leaving the scientific training contract fixed."""

import copy
import json

import jupytext
import run_training_20261030 as first
import yaml

KIND = "training_checkpoint_v9"
DIRECTORY = first.ART / "training_checkpoint_v9_20261031"
PLAN = DIRECTORY / "plan.json"
PREPARED = DIRECTORY / "prepared.json"
SOURCE = first.EXP / f"{first.EXP.name}_{KIND}.py"
ASSET = first.EXP / "assets/training_checkpoint_v9_config_20261031.yaml"


def main():
    assert not PLAN.exists() and not PREPARED.exists(), (
        "Already prepared; inspect existing evidence"
    )
    inventory = first.load(DIRECTORY / "inventory.json")
    assert inventory["remote"]["matches_latest_version"]
    assert inventory["remote"]["version_status"]["status"] == "COMPLETE"
    config = first.execution.config()
    fixed_training = copy.deepcopy(config["training"])
    fixed_train_runtime = copy.deepcopy(config["runtime"]["kaggle"]["train"])
    first_update = first.load(DIRECTORY / "evidence/first_update.json")
    plan = {
        key: inventory[key]
        for key in (
            "kernel",
            "version",
            "checkpoint",
            "optimizer_steps",
            "total_optimizer_steps",
            "contract_sha256",
            "files",
            "bytes",
        )
    }
    plan.update(
        contract_file_sha256=inventory["files"][
            "artifacts/training/checkpoint-95/exp005_contract.json"
        ]["sha256"],
        trainable_parameters=first_update["trainable_parameters"],
        lora_tensors=360,
        world_size=config["training"]["profiles"][config["training"]["profile"]]["world_size"],
        maximum_record_bytes=128 * 1024 * 1024,
        authorization=(
            "2026-10-30 success-until-complete authorization; verify and preserve "
            "partial checkpoint before continuation"
        ),
    )
    for group in ("optimizer_0", "pytorch_model_fsdp_0"):
        metadata = DIRECTORY / "evidence/checkpoint-95" / group / ".metadata"
        assert metadata.is_file()
        plan["files"][f"artifacts/training/checkpoint-95/{group}/.metadata"]["sha256"] = first.sha(
            metadata
        )
    plan_sha = first.hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["corpus_training_input"])
    runtime.update(
        kernel_id="kentookumura/exp005-training-checkpoint-v9",
        kernel_sources=[plan["kernel"]],
        bootstrap_dependency_files=[
            {"source": str(ASSET.relative_to(first.ROOT)), "destination": "config.yaml"}
        ],
    )
    assert (
        not runtime["enable_gpu"] and not runtime["enable_tpu"] and not runtime["enable_internet"]
    )
    assert not runtime["model_sources"] and not runtime["dataset_sources"]
    assert KIND not in config["experiment"]["notebooks"]
    config["experiment"]["notebooks"].append(KIND)
    config["runtime"]["kaggle"][KIND] = runtime
    frozen = copy.deepcopy(config)
    frozen["training_checkpoint_preservation"] = {"plan": plan, "plan_sha256": plan_sha}
    ASSET.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    assert (
        config["training"] == fixed_training
        and config["runtime"]["kaggle"]["train"] == fixed_train_runtime
    )
    first.execution.write_config(config)
    first.execution.save(PLAN, plan)
    first.execution.save(
        PREPARED,
        {
            "at_jst": first.now(),
            "plan_sha256": plan_sha,
            "source_sha256": first.sha(SOURCE),
            "notebook_sha256": first.sha(SOURCE.with_suffix(".ipynb")),
            "asset_sha256": first.sha(ASSET),
            "training_source_sha256": first.sha(first.SOURCE),
            "training_config": fixed_training,
            "train_runtime": fixed_train_runtime,
        },
    )
    print(
        json.dumps(
            {
                "kind": KIND,
                "source_version": 9,
                "steps": 95,
                "files": len(plan["files"]),
                "bytes": plan["bytes"],
                "plan_sha256": plan_sha,
            }
        )
    )


if __name__ == "__main__":
    main()
