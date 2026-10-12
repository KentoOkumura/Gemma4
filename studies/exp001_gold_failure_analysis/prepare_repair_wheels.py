"""Build an offline, hashed test dependency input from explicit experiment pins."""

import hashlib
import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
config = yaml.safe_load((EXP / "config.yaml").read_text())
repair = config["runtime"]["evaluation_environment"]
output = EXP / "artifacts/repair_wheelhouse"
output.mkdir(parents=True, exist_ok=True)
nb = runpy.run_path(str(EXP / "exp001_budget_fit_baseline_inference.py"), run_name="wheel_build")
profile_settings = nb["dependency_profile_settings"](config)
# PyPI supplies this Python-3.12-compatible release as an sdist. Build the exact
# pinned source into a wheel locally, then use only wheels in the offline input.
if any("flasgger==0.9.7.1" in s["requirements"] for s in profile_settings.values()):
    (output / "flasgger-0.9.5-py2.py3-none-any.whl").unlink(missing_ok=True)
    if not list(output.glob("flasgger-0.9.7.1-*.whl")):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                "--no-deps",
                "--wheel-dir",
                str(output),
                "flasgger==0.9.7.1",
            ],
            check=True,
        )
profiles = {}
hashes = {}
for name, settings in profile_settings.items():
    destination = EXP / "artifacts/evaluation_profile_build" / name
    shutil.rmtree(destination, ignore_errors=True)
    destination.mkdir(parents=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "download",
            "--find-links",
            str(output),
            "--dest",
            str(destination),
            "--python-version",
            "3.12",
            "--platform",
            "manylinux2014_x86_64",
            "--implementation",
            "cp",
            "--abi",
            "cp312",
            "--only-binary=:all:",
            *settings["requirements"],
        ],
        check=True,
    )
    files = []
    for wheel in sorted(destination.glob("*.whl")):
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        if wheel.name in hashes and hashes[wheel.name] != digest:
            raise ValueError(f"Dependency wheel bytes differ between profiles: {wheel.name}")
        hashes[wheel.name] = digest
        shutil.copy2(wheel, output / wheel.name)
        files.append(wheel.name)
    profiles[name] = {"requirements": settings["requirements"], "files": files}
(output / "wheel_manifest.json").write_text(
    json.dumps(
        {"requirements": repair["requirements"], "sha256": hashes, "profiles": profiles}, indent=2
    )
    + "\n"
)
(output / "dataset-metadata.json").write_text(
    json.dumps(
        {
            "id": "kentookumura/gemma4-exp001-evaluation-wheels",
            "title": "Gemma4 exp001 evaluation wheels",
            "licenses": [{"name": "Other"}],
        },
        indent=2,
    )
    + "\n"
)
print(
    json.dumps(
        {
            "wheel_count": len(hashes),
            "manifest_sha256": hashlib.sha256(
                (output / "wheel_manifest.json").read_bytes()
            ).hexdigest(),
        }
    )
)
