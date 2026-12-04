"""Resolve a verified saved checkpoint before installing or loading the training runtime."""

import hashlib
import json
from pathlib import Path, PurePosixPath


def sha_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def checked_file(root, relative):
    name = PurePosixPath(relative)
    if name.is_absolute() or ".." in name.parts:
        raise ValueError("Unsafe checkpoint manifest path")
    path = root / relative
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Missing checkpoint file or path escape: {relative}")
    return path


def resolve_verified_input(policy, input_root):
    input_root = Path(input_root)
    checkpoint_name = PurePosixPath(policy["checkpoint"])
    if checkpoint_name.is_absolute() or ".." in checkpoint_name.parts:
        raise ValueError("Unsafe checkpoint directory")
    print(
        json.dumps({"stage": "training_resume_input_search", "root": str(input_root)}), flush=True
    )
    matches = {}
    for manifest in input_root.rglob("preservation_manifest.json"):
        if sha_file(manifest) == policy["manifest_sha256"]:
            matches[str(manifest.parent.resolve())] = manifest.parent.resolve()
    if len(matches) != 1:
        mounted = sorted(p.name for p in input_root.iterdir()) if input_root.exists() else []
        raise ValueError(
            f"Expected one verified checkpoint input, found {len(matches)}; mounts={mounted}"
        )
    root = next(iter(matches.values()))
    receipt_path = checked_file(root, "verification.json")
    if sha_file(receipt_path) != policy["receipt_sha256"]:
        raise ValueError("Checkpoint verification receipt changed")
    receipt = json.loads(receipt_path.read_text())
    for key, expected in policy["receipt"].items():
        if receipt.get(key) != expected:
            raise ValueError(f"Checkpoint verification mismatch: {key}")
    manifest = json.loads((root / "preservation_manifest.json").read_text())
    if manifest["files"] != policy["files"]:
        raise ValueError("Checkpoint file inventory changed")
    for index, (relative, expected) in enumerate(sorted(policy["files"].items()), start=1):
        path = checked_file(root, relative)
        if path.stat().st_size != expected["bytes"] or sha_file(path) != expected["sha256"]:
            raise ValueError(f"Checkpoint file integrity mismatch: {relative}")
        print(
            json.dumps(
                {
                    "stage": "training_resume_input_file_verified",
                    "file": relative,
                    "files": index,
                    "expected": len(policy["files"]),
                }
            ),
            flush=True,
        )
    checkpoint = root / policy["checkpoint"]
    contract = json.loads(checked_file(checkpoint, "exp005_contract.json").read_text())
    contract_sha = hashlib.sha256(
        json.dumps(contract["contract"], sort_keys=True).encode()
    ).hexdigest()
    if contract_sha != contract["sha256"] or contract_sha != policy["contract_sha256"]:
        raise ValueError("Checkpoint training contract changed")
    progress = json.loads(checked_file(checkpoint, "exp005_progress.json").read_text())
    trainer = json.loads(checked_file(checkpoint, "trainer_state.json").read_text())
    if (
        progress["optimizer_steps"] != policy["optimizer_steps"]
        or trainer["global_step"] != policy["optimizer_steps"]
        or trainer["max_steps"] != policy["total_optimizer_steps"]
        or progress["sampler_position"] != policy["sampler_position"]
    ):
        raise ValueError("Checkpoint training position changed")
    return checkpoint


def link_checkpoint(checkpoint, target):
    """Keep the resume path stable across Kaggle's input mount layouts."""
    checkpoint, target = Path(checkpoint), Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        if not target.is_symlink() or target.resolve() != checkpoint.resolve():
            raise ValueError("Refusing to replace a different resume input")
    else:
        target.symlink_to(checkpoint, target_is_directory=True)


def prepare_resume_input(config_path="config.yaml", input_root="/kaggle/input"):
    import yaml

    config = yaml.safe_load(Path(config_path).read_text())
    policy = config["runtime"]["training_resume_input"]
    checkpoint = resolve_verified_input(policy, input_root)
    target = Path(config["training"]["resume_from"])
    if target != Path("/tmp/exp005-training-resume") / policy["checkpoint"]:
        raise ValueError("Unexpected checkpoint alias destination")
    link_checkpoint(checkpoint, target)
    proof = {
        "stage": "training_resume_checkpoint_input_verified",
        "input_checkpoint": str(checkpoint),
        "resume_from": str(target),
        "manifest_sha256": policy["manifest_sha256"],
        "contract_sha256": policy["contract_sha256"],
        "files_verified": len(policy["files"]),
        "optimizer_steps_saved": policy["optimizer_steps"],
        "total_optimizer_steps": policy["total_optimizer_steps"],
        "sampler_position": policy["sampler_position"],
    }
    print(json.dumps(proof), flush=True)
    return proof
