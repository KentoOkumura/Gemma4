"""Validate the exact fixed-input verification package before its initial push."""

# ruff: noqa: I001
import ast
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import yaml

import build_hydrus_verification_20261030 as setup
from data_pipeline import digest, file_sha


def main():
    exp, art = setup.EXP, setup.ART
    prepared = json.loads((art / "hydrus_verification_prepared_20261030.json").read_text())
    plan = json.loads(setup.PLAN.read_text())
    assert prepared["plan_sha256"] == digest(plan)
    assert all(file_sha(Path(p)) == sha for p, sha in prepared["protected_files"].items())
    package = exp / "kaggle" / setup.KIND
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    body_path = package / metadata["code_file"]
    body = json.loads(body_path.read_text())
    source = exp / f"{exp.name}_{setup.KIND}.py"
    assert body["cells"][1:] == json.loads(source.with_suffix(".ipynb").read_text())["cells"]
    assert file_sha(source) == prepared["source_sha256"]
    frozen_path = exp / "assets/corpus_verify_hydrus_config_20261030.yaml"
    frozen = yaml.safe_load(frozen_path.read_text())
    assert file_sha(frozen_path) == prepared["config_sha256"]
    assert frozen["output_verification"] == {"plan": plan, "plan_sha256": digest(plan)}
    runtime = frozen["runtime"]["kaggle"][setup.KIND]
    for key in ("model_sources", "dataset_sources", "kernel_sources", "docker_image"):
        assert metadata[key] == runtime[key]
    assert metadata["id"] == runtime["kernel_id"]
    assert metadata["is_private"] and not metadata["enable_gpu"]
    assert not metadata["enable_internet"] and not metadata.get("machine_shape")
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(body["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    support = constants["_KAGGLE_SUPPORT_MANIFEST"]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == set(support)
        for name, expected in support.items():
            raw = z.read(name)
            assert len(raw) == expected["bytes"]
            assert hashlib.sha256(raw).hexdigest() == expected["sha256"]
        assert z.read("config.yaml") == frozen_path.read_bytes()
    tests = {}
    for target in ("check-exp", "test-exp", "validate-exp"):
        path = art / f"hydrus_verification_{target}_20261030.log"
        text = path.read_text()
        assert "FAILED" not in text and "Traceback" not in text
        if target == "test-exp":
            match = re.search(r"\b(\d+) passed", text)
            assert match and " failed" not in text
            tests["targeted_tests_passed"] = int(match[1])
        elif target == "check-exp":
            assert "273 files already formatted" in text
        else:
            assert "experiment validation passed (strict)" in text
        tests[target] = {"path": str(path), "sha256": file_sha(path), "passed": True}
    proof = {
        "package_sha256": file_sha(body_path),
        "metadata_sha256": file_sha(package / "kernel-metadata.json"),
        "source_sha256": file_sha(source),
        "config_sha256": file_sha(frozen_path),
        "plan_sha256": digest(plan),
        "tests": tests,
        "bootstrap_files_verified": len(support),
        "all_embedded_files_verified": True,
        "notebook_matches_source": True,
        "pushed": False,
    }
    setup.execution.save(art / "hydrus_verification_package_checked_20261030.json", proof)
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
