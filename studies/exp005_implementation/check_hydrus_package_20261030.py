"""Check every embedded support file and the three-task package before dispatch."""

# ruff: noqa: I001
import ast
import base64
import hashlib
import io
import json
import zipfile

import yaml

import build_hydrus_teacher_20261030 as setup
from data_pipeline import file_sha


def main():
    exp, art = setup.EXP, setup.ART
    plan = json.loads(setup.PLAN_PATH.read_text())
    entry, partition = setup.build_plan()
    assert entry["plan_sha256"] == plan["entry"]["plan_sha256"]
    assert partition == plan["partition"]
    package = exp / "kaggle" / setup.KIND
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    body_path = package / metadata["code_file"]
    body = json.loads(body_path.read_text())
    source = exp / f"{exp.name}_{setup.KIND}.py"
    canonical = json.loads(source.with_suffix(".ipynb").read_text())
    assert body["cells"][1:] == canonical["cells"]
    assert file_sha(source) == plan["source_sha256"]
    frozen_path = exp / "assets/data_hydrus_config_20261030.yaml"
    frozen = yaml.safe_load(frozen_path.read_text())
    assert file_sha(frozen_path) == plan["config_sha256"]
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
        assert z.read(source.name) == source.read_bytes()
        assert z.read("config.yaml") == frozen_path.read_bytes()
        policy = frozen["external_data"]["hydrus_offline_vocabulary"]
        for name in (
            policy["plugin"],
            policy["directory"] + "/manifest.json",
            policy["directory"] + "/hydra-core.jsonld",
        ):
            assert z.read(name) == (exp / name).read_bytes()
    proof = {
        "package_sha256": file_sha(body_path),
        "metadata_sha256": file_sha(package / "kernel-metadata.json"),
        "source_sha256": file_sha(source),
        "config_sha256": file_sha(frozen_path),
        "verification_sha256": entry["verification_sha256"],
        "task_ids": partition["groups"][0]["task_ids"],
        "bootstrap_files_verified": len(support),
        "all_embedded_files_verified": True,
        "notebook_matches_source": True,
        "pushed": False,
    }
    setup.execution.save(art / "hydrus_teacher_package_checked_20261030.json", proof)
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
