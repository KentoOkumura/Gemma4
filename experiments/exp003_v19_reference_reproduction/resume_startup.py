# %% [markdown]
# ## Resume input discovery before the unchanged inference cells
# This startup block resolves only the checkpoint location. The complete original
# inference source below remains byte-identical and keeps its strict manifest check.
# Both deployment sources and the checkpoint content are verified before installing
# dependencies or loading the model. The original config is retained as evidence.

# %%
def prepare_resume_input(package_dir, input_root):
    import hashlib
    import json
    import re
    from pathlib import Path

    import yaml

    package_dir = Path(package_dir)
    config_path = package_dir / "config.yaml"
    config = yaml.safe_load(config_path.read_text())
    settings = config["runtime"]["kaggle"]["resume"]
    original = package_dir / "exp003_v19_reference_reproduction_inference.py"
    deployment = package_dir / "exp003_v19_reference_reproduction_resume.py"
    original_bytes = original.read_bytes()
    original_sha = hashlib.sha256(original_bytes).hexdigest()
    if original_sha != settings["inference_source_sha256"]:
        raise ValueError("Original inference source changed")
    deployment_bytes = deployment.read_bytes()
    restored, count = re.subn(
        rb"(?ms)^# BEGIN CHECKPOINT STARTUP\n.*?^# END CHECKPOINT STARTUP\n",
        b"",
        deployment_bytes,
    )
    if count != 1 or restored != original_bytes:
        raise ValueError("Resume notebook changed original inference cells")

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    candidates = [
        path.parent.resolve()
        for path in Path(input_root).rglob("manifest.json")
        if path.is_file() and digest(path) == settings["manifest_sha256"]
    ]
    candidates = sorted(set(candidates))
    if len(candidates) != 1:
        roots = sorted(str(p) for p in Path(input_root).iterdir())
        raise ValueError(f"Expected one matching checkpoint: {candidates}; inputs={roots}")
    previous = candidates[0]
    seal_path = previous / "checkpoint_sha256.json"
    if not seal_path.is_file() or digest(seal_path) != settings["seal_sha256"]:
        raise ValueError("Checkpoint seal changed or missing")
    sealed = json.loads(seal_path.read_text())
    for name, expected in sealed.items():
        relative = Path(name)
        path = (previous / relative).resolve()
        if relative.is_absolute() or ".." in relative.parts or not path.is_relative_to(previous):
            raise ValueError(f"Unsafe checkpoint path: {name}")
        if not path.is_file() or digest(path) != expected:
            raise ValueError(f"Checkpoint content changed or missing: {name}")
    proof = {
        "passed": True,
        "configured_resume_dir": config["runtime"]["resume_dir"],
        "resolved_resume_dir": str(previous),
        "manifest_sha256": settings["manifest_sha256"],
        "seal_sha256": settings["seal_sha256"],
        "checkpoint_files_verified": len(sealed),
        "inference_source_sha256": original_sha,
        "deployment_source_sha256": hashlib.sha256(deployment_bytes).hexdigest(),
        "inference_cells_byte_identical": True,
    }
    # Only resume_dir differs; the original inference normalizes it to None when
    # checking the contract. Its source/config/model/package/runtime checks remain.
    saved_config = package_dir / "resume_original_config.yaml"
    if saved_config.exists() and saved_config.read_bytes() != config_path.read_bytes():
        raise ValueError("Refusing to overwrite the original resume config")
    saved_config.write_bytes(config_path.read_bytes())
    config["runtime"]["resume_dir"] = str(previous)
    config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    (package_dir / "resume_input_check.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps(proof), flush=True)
    return proof


if __name__ == "__main__":
    from pathlib import Path

    prepare_resume_input(Path.cwd(), Path("/kaggle/input"))
