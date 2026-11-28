"""Derive the offline runtime contract from exp005's verified first pass."""

import gzip
import json
from pathlib import Path

import yaml
from audit import verified_control
from training_examples import sha


def main():
    root = Path(__file__).resolve().parent
    config_file = root / "config.yaml"
    config = yaml.safe_load(config_file.read_text())
    parent = root.parent / config["lineage"]["parent"]
    contract, controls = verified_control(parent, config)
    parent_cfg = yaml.safe_load((parent / "config.yaml").read_text())
    baseline = contract["config"]
    gpu = parent_cfg["runtime"]["kaggle"]["comparison_001"]
    metadata = {
        k: gpu[k]
        for k in (
            "dataset_sources",
            "kernel_sources",
            "model_sources",
            "docker_image",
            "docker_image_pinning_type",
        )
    }
    metadata["dataset_sources"] = [
        *metadata["dataset_sources"],
        "kentookumura/exp007-scored-v9-reference",
    ]
    metadata["kernel_sources"] = [
        ref
        for ref in metadata["kernel_sources"]
        if ref
        not in {
            parent_cfg["comparison"]["adapter_input"]["kernel"],
            parent_cfg["comparison"]["corpus_input"]["kernel"],
        }
    ]
    metadata["kernel_sources"].append(baseline["comparison"]["corpus_input"]["kernel"])
    src = parent / (parent.name + "_inference.py")
    if sha(src) != config["comparison"]["harness_sha256"]:
        raise ValueError("shared inference implementation changed")
    metadata.update(
        kernel_slug="exp007-scored-v9-external-inference",
        title="exp007 scored v9 external inference",
        enable_gpu=True,
        enable_internet=False,
        machine_shape="NvidiaL4",
        include_experiment_sources=False,
        bootstrap_files=[
            "config.yaml",
            "evaluate_v9.py",
            "assets/evaluation.json.gz",
            "assets/eligible_ids.json",
        ],
        bootstrap_dependency_files=[
            dict(
                source=src.relative_to(root.parents[1]).as_posix(),
                destination="baseline_harness.py",
            )
        ],
    )
    config["runtime"]["kaggle"]["inference"] = metadata
    shas = {rec["official_runner_sha256"] for rec in controls.values()}
    if len(shas) != 1:
        raise ValueError("ambiguous official runner")
    payload = {k: contract[k] for k in ("confirm_ids", "external_inputs", "model_files", "corpus")}
    payload["official_runner_sha256"] = next(iter(shas))
    payload["config"] = {
        k: baseline[k]
        for k in ("model", "agent", "training", "runtime", "external_data", "comparison")
    }
    payload["mount_settings"] = {
        g["kind"]: {
            "kernel_id": next(
                ref
                for ref in metadata["kernel_sources"]
                if ref.endswith("-" + g["kind"].replace("_", "-"))
            )
        }
        for g in baseline["external_data"]["dependency_consolidation"]["groups"]
    }
    asset = root / "assets/evaluation.json.gz"
    asset.parent.mkdir(exist_ok=True)
    asset.write_bytes(
        gzip.compress(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode(), mtime=0)
    )
    config["comparison"]["evaluation_sha256"] = sha(asset)
    ids = root / "assets/eligible_ids.json"
    if ids.exists():
        config["comparison"]["eligible_ids_sha256"] = sha(ids)
    config_file.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))


if __name__ == "__main__":
    main()
