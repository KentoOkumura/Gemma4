"""Save verified pending repair; this script never pushes a Notebook."""

import ast
import base64
import io
import json
import re
import zipfile

import run_training_20261030 as first

EXP, ART = first.EXP, first.ART
OUT = ART / "vision_mount_repair_20261030"


def main():
    before = first.yaml.safe_load((OUT / "before_config.yaml").read_text())
    expected = json.loads(json.dumps(before))
    for name in ("torchvision", "torchaudio"):
        entry = expected["training"]["dependency_supplement"]["wheels"][name]
        entry["input_dirs"] = [entry.pop("input_dir"), "/kaggle/input/exp005-training-vision-wheels"]
    config = first.execution.config()
    assert config == expected, "Only input-layout resolution may change"
    checks = {}
    for name in ("test-exp", "check-exp", "validate-exp"):
        path = ART / f"vision_mount_repair_{name}_20261030.log"
        text = path.read_text()
        assert " failed" not in text and "ERROR" not in text
        marker = {"test-exp": " passed", "check-exp": "files already formatted", "validate-exp": "experiment validation passed (strict)"}[name]
        assert marker in text
        checks[name] = dict(path=str(path), sha256=first.sha(path))
    metadata = first.load(first.PACKAGE / "kernel-metadata.json")
    assert metadata == first.load(ART / "training_v5_run_20261030.json")["metadata"]
    notebook = first.load(first.PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == first.load(first.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse("".join(notebook["cells"][0]["source"])).body
                 if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                 and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}}
    expected_files = {"project.yml", *config["runtime"]["kaggle"]["train"]["bootstrap_files"]}
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as archive:
        assert set(archive.namelist()) == expected_files == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        for name, entry in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = archive.read(name)
            assert first.hashlib.sha256(raw).hexdigest() == entry["sha256"]
            assert raw == (first.ROOT / name if name == "project.yml" else EXP / name).read_bytes()
    passed = int(re.search(r"(\d+) passed", (ART / "vision_mount_repair_test-exp_20261030.log").read_text())[1])
    proof = dict(prepared_at_jst=first.now(), prior_failed_version=5,
                 repair="Resolve one wheel across explicit hierarchical and flat Kaggle input paths; preserve SHA, metadata, installed-version and ABI checks",
                 actual_mount_path_unverified=True, native_operations_verified_on_kaggle=False,
                 config_sha256=first.sha(EXP / "config.yaml"), source_sha256=first.sha(first.SOURCE),
                 notebook_sha256=first.sha(first.SOURCE.with_suffix(".ipynb")),
                 package_sha256=first.sha(first.PACKAGE / metadata["code_file"]),
                 package_embedded_files_verified=sorted(expected_files), checks=checks, passed_tests=passed,
                 next_version=6, dispatched=False, further_retry_authorized=False)
    first.execution.save(OUT / "prepared.json", proof)
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
