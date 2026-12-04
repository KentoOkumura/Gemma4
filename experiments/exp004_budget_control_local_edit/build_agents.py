"""Build both pinned agent ZIPs locally without model inference or submission."""

from __future__ import annotations

import copy
import json
import runpy
from pathlib import Path

import yaml


def build(exp):
    exp = Path(exp)
    nb = runpy.run_path(str(exp / f"{exp.name}_inference.py"), run_name="agent_packaging")
    config = yaml.safe_load((exp / "config.yaml").read_text())
    manifests = {}
    for name in config["comparison"]["variants"]:
        variant = copy.deepcopy(config)
        variant["comparison"]["active_variant"] = name
        output = exp / "artifacts/packages" / name
        output.mkdir(parents=True, exist_ok=True)
        directory, archive = nb["package_agent"](variant, output, base_dir=exp)
        files = nb["render_variant_files"](variant, exp)
        manifests[name] = {
            "submission_sha256": nb["sha256_file"](archive),
            "file_sha256": {n: nb["sha256_file"](directory / n) for n in files},
        }
        nb["atomic_json"](output / "package_manifest.json", manifests[name])
    original = (exp / "assets/g4edit_reference.py.txt").read_text()
    migrated = (exp / "skill/assets/editor.py").read_text()
    import difflib

    changes = "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            migrated.splitlines(keepends=True),
            fromfile="v19/g4edit.py",
            tofile="skill/assets/editor.py",
        )
    )
    (exp / "artifacts/packages/editor_port.diff").write_text(changes)
    nb["atomic_json"](exp / "artifacts/packages/manifests.json", manifests)
    print(json.dumps(manifests, indent=2))


if __name__ == "__main__":
    build(Path(__file__).resolve().parent)
