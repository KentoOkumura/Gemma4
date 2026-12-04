"""Launch and observe one pinned CPU preservation job; never download its large files."""

import argparse
import ast
import base64
import hashlib
import io
import json
import os
import re
import zipfile

import build_training_checkpoint_20261031 as setup
import requests
import run_audits_20261026 as runner
import run_training_20261030 as first
import verify_training_completion_20261030 as completion
from kaggle.api.kaggle_api_extended import KaggleApi
from retry_teacher_worker003_v4_20261023 import read_process

STATE = setup.DIRECTORY / "run.json"
PACKAGE = first.EXP / "kaggle" / setup.KIND


def check_prepared():
    proof, plan = first.load(setup.PREPARED), first.load(setup.PLAN)
    assert (
        hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
        == proof["plan_sha256"]
    )
    for path, key in (
        (setup.SOURCE, "source_sha256"),
        (setup.SOURCE.with_suffix(".ipynb"), "notebook_sha256"),
        (setup.ASSET, "asset_sha256"),
        (first.SOURCE, "training_source_sha256"),
    ):
        assert first.sha(path) == proof[key], f"Prepared source changed: {path.name}"
    config = first.execution.config()
    assert config["training"] == proof["training_config"]
    assert config["runtime"]["kaggle"]["train"] == proof["train_runtime"]
    return plan, proof


def check_package(metadata):
    assert metadata["id"] == "kentookumura/exp005-training-checkpoint-v9"
    assert metadata["is_private"] and not metadata["enable_gpu"] and not metadata["enable_tpu"]
    assert (
        not metadata["enable_internet"]
        and not metadata["model_sources"]
        and not metadata["dataset_sources"]
    )
    assert metadata["kernel_sources"] == ["kentookumura/exp005-external-rebench-edit-sft-train"]
    path = PACKAGE / metadata["code_file"]
    notebook = first.load(path)
    assert notebook["cells"][1:] == first.load(setup.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    with zipfile.ZipFile(
        io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))
    ) as archive:
        assert set(archive.namelist()) == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = archive.read(name)
            assert (
                len(raw) == expected["bytes"]
                and hashlib.sha256(raw).hexdigest() == expected["sha256"]
            )
        assert archive.read("config.yaml") == setup.ASSET.read_bytes()
    return {
        "package_sha256": first.sha(path),
        "metadata_sha256": first.sha(PACKAGE / "kernel-metadata.json"),
        "embedded_files_verified": len(constants["_KAGGLE_SUPPORT_MANIFEST"]),
    }


def read_small(url, name):
    try:
        with requests.get(url, stream=True, timeout=(15, 60)) as response:
            if response.status_code != 200:
                raise ValueError(f"Receipt HTTP {response.status_code}")
            raw = bytearray()
            for chunk in response.iter_content(65536):
                raw.extend(chunk)
                if len(raw) > 2 * 1024 * 1024:
                    raise ValueError("Receipt too large")
    except requests.RequestException as error:
        raise RuntimeError(type(error).__name__) from None
    path = setup.DIRECTORY / name
    path.write_bytes(raw)
    return json.loads(raw), path


def main(action):
    plan, prepared = check_prepared()
    if action == "launch":
        with first.execution.execution_lock(first.ART / "execution.lock"):
            assert not STATE.exists(), "Prior dispatch exists; inspect instead"
            parent = first.read_with_deadline(
                lambda: first.inspect({"kind": "train", "kernel": plan["kernel"], "version": 9}), 90
            )
            assert (
                parent["matches_latest_version"]
                and parent["version_status"]["status"] == "COMPLETE"
            )
            checks = {}
            for kind, marker in (
                ("test", "passed"),
                ("check", "files already formatted"),
                ("validate", "experiment validation passed (strict)"),
            ):
                path = first.ART / f"training_checkpoint_{kind}_20261031.log"
                text = path.read_text()
                assert (
                    marker in text
                    and "FAILED" not in text
                    and " failed" not in text
                    and "Traceback" not in text
                )
                checks[kind] = {"path": str(path), "sha256": first.sha(path)}
            metadata = runner.chain.prepare(setup.KIND)
            package = check_package(metadata)
            api = KaggleApi()
            api.authenticate()
            first.read_with_deadline(
                lambda: runner.chain.repair.ensure_new_kernel(api, metadata), 90
            )
            job = {
                "kind": setup.KIND,
                "kernel": metadata["id"],
                "version": 1,
                "phase": "dispatching",
                "at_jst": first.now(),
                "launcher_pid": os.getpid(),
                "authorization": plan["authorization"],
                "plan_sha256": prepared["plan_sha256"],
                "source": parent,
                "metadata": metadata,
                "package": package,
                "checks": checks,
                "automation_status": "PAUSED",
            }
            first.execution.save(STATE, job)
            result = first.execution.make("push-kaggle-notebook", "NOTEBOOK=" + setup.KIND)
            match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert match and int(match[1]) == 1, (
                "Unknown dispatch result; inspect instead of repeating"
            )
            job.update(phase="running", pushed_at_jst=first.now())
            first.execution.save(STATE, job)
            first.read_with_deadline(
                lambda: first.execution.verify_remote_metadata(setup.KIND, metadata, 1), 90
            )
            job["remote_metadata_verified"] = True
            first.execution.save(STATE, job)
    job = first.load(STATE)
    remote = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert remote["matches_latest_version"]
    job.update(observation=remote, observed_at_jst=first.now())
    status = remote["version_status"]["status"]
    if status == "COMPLETE":
        files = completion.inventory(job)
        base = "artifacts/training_checkpoint/"
        receipt, receipt_path = read_small(files[base + "verification.json"], "verification.json")
        manifest, manifest_path = read_small(
            files[base + "preservation_manifest.json"], "preservation_manifest.json"
        )
        assert receipt["all_files_verified"] and not receipt["epoch_complete"]
        assert receipt["plan_sha256"] == prepared["plan_sha256"]
        assert receipt["manifest_sha256"] == first.sha(manifest_path)
        assert receipt["source_version"] == 9 and receipt["source_kernel"] == plan["kernel"]
        expected = {
            name.removeprefix("artifacts/training/"): spec for name, spec in plan["files"].items()
        }
        assert set(manifest["files"]) == set(expected)
        for name, spec in expected.items():
            saved = manifest["files"][name]
            assert base + name in files and saved["bytes"] == spec["bytes"]
            assert re.fullmatch("[0-9a-f]{64}", saved["sha256"])
            if "sha256" in spec:
                assert saved["sha256"] == spec["sha256"]
        assert (
            receipt["files_verified"] == len(expected)
            and receipt["bytes_verified"] == plan["bytes"]
        )
        for key in ("optimizer_steps", "total_optimizer_steps", "trainable_parameters"):
            assert receipt[key] == plan[key]
        assert receipt["scheduler_last_epoch"] == 95 and receipt["rng_ranks_verified"] == 4
        assert receipt["optimizer_parameters"] == 360 and receipt["sampler_position"] == 1520
        job.update(phase="verified", receipt=receipt, receipt_sha256=first.sha(receipt_path))
    else:
        code, stdout, stderr, expired = read_process(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
        )
        log = setup.DIRECTORY / "v1.log"
        log.write_text(stdout)
        job["log"] = {
            "path": str(log),
            "sha256": first.sha(log),
            "returncode": code,
            "observation_timeout": expired,
        }
        job["phase"] = "failed" if status in {"ERROR", "CANCEL_ACKNOWLEDGED"} else "running"
    first.execution.save(STATE, job)
    print(
        json.dumps(
            {"kernel": job["kernel"], "version": 1, "phase": job["phase"], "at_jst": first.now()}
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["launch", "observe"])
    main(parser.parse_args().action)
