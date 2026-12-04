"""Verify exact tokenizer files copied from the pinned training/serving models."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


def tokenizer_file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def verified_teacher_tokenizer_input(config, kind, destination):
    """Resolve transport paths without changing the scientific config or tokenizer bytes."""
    policy = config["runtime"]["kaggle"][kind]["tokenizer_input"]
    expected_models = {
        "training": config["training"]["kaggle_model"],
        "serving": policy["serving_model"],
    }
    serving_path = "/kaggle/input/models/" + expected_models["serving"].lower()
    if config["runtime"]["model_dir"].lower() != serving_path:
        raise ValueError("tokenizer_input_serving_model_mismatch")
    candidates = [Path(value) / "tokenizer_manifest.json" for value in policy["input_dirs"]]
    manifests = {path.resolve() for path in candidates if path.is_file()}
    if len(manifests) != 1:
        raise ValueError("tokenizer_input_missing_or_ambiguous")
    manifest_path = manifests.pop()
    if tokenizer_file_sha(manifest_path) != policy["manifest_sha256"]:
        raise ValueError("tokenizer_input_manifest_sha_mismatch")
    manifest = json.loads(manifest_path.read_text())
    if manifest["schema_version"] != 1 or manifest["models"] != expected_models:
        raise ValueError("tokenizer_input_model_version_mismatch")
    names = {"config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja"}
    expected = {f"{role}/{name}" for role in expected_models for name in names}
    if set(manifest["files"]) != expected:
        raise ValueError("tokenizer_input_file_set_mismatch")
    root = manifest_path.parent
    verified = {}
    # Check every source before creating tokenizer directories or invoking Transformers.
    for relative, entry in manifest["files"].items():
        source = root / relative.replace("/", "__")
        if source.is_symlink() or not source.is_file() or source.resolve().parent != root:
            raise ValueError("tokenizer_input_unsafe_or_missing_file")
        if source.stat().st_size != entry["bytes"] or tokenizer_file_sha(source) != entry["sha256"]:
            raise ValueError("tokenizer_input_file_mismatch:" + relative)
        verified[relative] = source
    destination = Path(destination)
    for relative, source in verified.items():
        target = destination / relative
        if target.is_symlink() or any(p.is_symlink() for p in target.parents):
            raise ValueError("tokenizer_input_unsafe_destination")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if (
                not target.is_file()
                or tokenizer_file_sha(target) != manifest["files"][relative]["sha256"]
            ):
                raise ValueError("tokenizer_input_destination_conflict")
        else:
            shutil.copyfile(source, target)
        if tokenizer_file_sha(target) != manifest["files"][relative]["sha256"]:
            raise ValueError("tokenizer_input_copy_mismatch")
    proof = {
        "stage": "teacher_tokenizer_input_verified",
        "models": expected_models,
        "manifest_sha256": policy["manifest_sha256"],
        "files": manifest["files"],
        "verified_file_count": len(verified),
        "model_weights_loaded": False,
    }
    print(json.dumps({key: value for key, value in proof.items() if key != "files"}), flush=True)
    return destination / "training", destination / "serving", proof
