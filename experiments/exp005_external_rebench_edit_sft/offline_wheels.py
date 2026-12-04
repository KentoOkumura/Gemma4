"""Select the fixed official wheel bytes independently of Kaggle mount aliases."""

import hashlib
import json
from pathlib import Path


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def select_official_wheels(config):
    runtime = config["runtime"]
    wheelhouse = Path(runtime["wheelhouse_dir"])
    expected = runtime.get("original_wheel_sha256", runtime["official_wheels"])
    preservation = runtime.get("official_wheel_preservation", {})
    manifest_sha = preservation.get("manifest_sha256")
    if manifest_sha:
        input_root = Path(preservation["input_root"])
        print(
            json.dumps(
                {
                    "stage": "locating_official_wheels",
                    "configured_directory": str(wheelhouse),
                    "configured_directory_exists": wheelhouse.is_dir(),
                    "manifest_sha256": manifest_sha,
                }
            ),
            flush=True,
        )
        configured_manifest = wheelhouse / "input_manifest.json"
        if configured_manifest.is_file() and sha256_file(configured_manifest) == manifest_sha:
            manifest_path = configured_manifest
        else:
            manifest_path = next(
                (
                    path
                    for path in sorted(input_root.rglob("input_manifest.json"))
                    if path.is_file() and sha256_file(path) == manifest_sha
                ),
                None,
            )
        if manifest_path is None:
            raise FileNotFoundError(
                f"Preserved official wheel manifest {manifest_sha} is not attached under "
                f"{input_root}; configured directory: {wheelhouse}"
            )
        wheelhouse = manifest_path.parent
        manifest = json.loads(manifest_path.read_text())
        proof = json.loads((wheelhouse / "verification.json").read_text())
        if (
            manifest["files"] != expected
            or manifest["version"] != runtime["official_wheelhouse_version"]
            or proof["manifest_sha256"] != manifest_sha
            or proof["all_files_verified"] is not True
            or proof["verified_files"] != len(expected)
        ):
            raise ValueError("Preserved official wheel manifest or verification differs")
        print(
            json.dumps(
                {
                    "stage": "official_wheel_manifest_resolved",
                    "directory": str(wheelhouse),
                    "manifest_sha256": manifest_sha,
                }
            ),
            flush=True,
        )
    selected = {}
    for name, expected_sha in expected.items():
        if Path(name).name != name or not name.endswith(".whl"):
            raise ValueError("Unsafe official wheel filename: " + name)
        path = wheelhouse / name
        if not manifest_sha and name in runtime.get("official_override_wheels", {}):
            path = Path(runtime["evaluation_environment"]["wheelhouse_dir"]) / f"official__{name}"
        if not path.is_file():
            raise FileNotFoundError("Required official wheel is missing: " + str(path))
        actual_sha = sha256_file(path)
        if actual_sha != expected_sha:
            raise ValueError(
                f"Official wheel SHA mismatch: {path}; "
                f"expected={expected_sha}; observed={actual_sha}"
            )
        selected[name] = path
    print(
        json.dumps(
            {
                "stage": "official_wheels_verified",
                "verified_files": len(selected),
                "manifest_sha256": manifest_sha,
            }
        ),
        flush=True,
    )
    return selected


def prepare_official_wheel_input(config):
    """Keep the parent's installer unchanged while resolving its fixed input."""
    runtime = config["runtime"]
    if runtime.get("official_wheel_preservation", {}).get("manifest_sha256"):
        selected = select_official_wheels(config)
        if not selected:
            raise ValueError("Preserved official wheel manifest is empty")
        runtime["wheelhouse_dir"] = str(next(iter(selected.values())).parent)
        # The complete preservation manifest already contains the original bytes
        # of every override wheel. Do not redirect the unchanged parent installer
        # back to its legacy Dataset after validating this input.
        runtime["official_override_wheels"] = {}
