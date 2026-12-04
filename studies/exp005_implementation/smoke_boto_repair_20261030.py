"""Test real SDK imports in a temporary target without training or AWS communication."""

import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
OUT = EXP / "artifacts/boto_compatibility_review_20261030"
TMP = Path("/tmp/exp005-boto-import-20261030")


def main():
    evidence = json.loads((OUT / "evidence.json").read_text())
    fixed = json.loads((EXP / "artifacts/training_wheels_manifest_20261030.json").read_text())[
        "files"
    ]
    TMP.mkdir(exist_ok=True)
    wheel_dir = TMP / "wheels"
    wheel_dir.mkdir(exist_ok=True)
    wheels = [EXP / entry["file"] for entry in evidence["wheels"].values()]
    verified = {}
    for package in ("botocore", "jmespath", "python_dateutil", "six", "urllib3"):
        filename = next(
            name for name in fixed if name.startswith(package + "-") and name.endswith(".whl")
        )
        version = filename.split("-")[1]
        with urllib.request.urlopen(
            f"https://pypi.org/pypi/{package}/{version}/json", timeout=60
        ) as response:
            metadata = json.load(response)
        entry = next(item for item in metadata["urls"] if item["filename"] == filename)
        assert entry["digests"]["sha256"] == fixed[filename]
        assert entry["size"] < 20_000_000
        path = wheel_dir / filename
        if not path.exists():
            with urllib.request.urlopen(entry["url"], timeout=90) as response:
                raw = response.read(20_000_001)
            assert len(raw) == entry["size"] and hashlib.sha256(raw).hexdigest() == fixed[filename]
            path.write_bytes(raw)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == fixed[filename]
        verified[filename] = fixed[filename]
        wheels.append(path)
    target = TMP / "site"
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--python",
            sys.executable,
            "--target",
            str(target),
            "--no-index",
            "--no-deps",
            "--reinstall",
            *map(str, wheels),
        ],
        check=True,
    )
    script = TMP / "check_import.py"
    script.write_text(
        "import json, socket, sys\n"
        f"sys.path.insert(0, {str(target)!r})\nsys.path.insert(0, {str(EXP)!r})\n"
        "def blocked(*a, **k): raise AssertionError('SDK import attempted network access')\n"
        "socket.socket.connect = blocked\nsocket.create_connection = blocked\n"
        "import yaml, training\nfrom pathlib import Path\n"
        "config = yaml.safe_load(Path('config.yaml').read_text())\n"
        "proof = training.verify_training_supplement_imports(config)\n"
        "from boto3.docs.utils import get_resource_ignore_params\n"
        "import boto3.session, boto3.s3.transfer, botocore.docs.utils, s3transfer\n"
        "print(json.dumps({'proof': proof, 'network_connections': 0, 'real_sdk_imports': True}))\n"
    )
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=EXP,
        check=True,
        capture_output=True,
        text=True,
        env=dict(os.environ, AWS_EC2_METADATA_DISABLED="true"),
    )
    report = dict(
        verified_original_wheels=verified,
        python=sys.version,
        result=json.loads(result.stdout),
        training_executed=False,
        full_accelerate_stack_tested=False,
    )
    (OUT / "real_sdk_import.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
