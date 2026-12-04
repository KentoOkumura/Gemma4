"""Prepare a v9 continuation; dispatch once only after preservation and quota gates pass."""

import argparse
import ast
import base64
import copy
import hashlib
import io
import json
import os
import re
import sys
import zipfile

import build_training_checkpoint_20261031 as preservation
import run_training_20261030 as first
import training_retry_control_20261030 as retry
import yaml

sys.path.insert(0, str(first.ROOT))
from scripts import prepare_kaggle_notebooks as packaging  # noqa: E402

DIRECTORY = first.ART / "training_resume_v9_20261031"
PREPARED = DIRECTORY / "prepared.json"
RESUME_KERNEL = "kentookumura/exp005-training-checkpoint-v9"
RESUME_PATH = (
    "/kaggle/input/notebooks/kentookumura/exp005-training-checkpoint-v9/"
    "artifacts/training_checkpoint/checkpoint-95"
)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def continuation_config(base, receipt, source_contract):
    """Only the resume location and its immutable input may change before quota refresh."""
    expected = {
        "all_files_verified": True,
        "source_version": 9,
        "checkpoint": "checkpoint-95",
        "optimizer_steps": 95,
        "total_optimizer_steps": 128,
        "sampler_position": 1520,
        "scheduler_last_epoch": 95,
        "rng_ranks_verified": 4,
        "optimizer_parameters": 360,
        "trainable_parameters": 54476800,
        "files_verified": 26,
        "epoch_complete": False,
    }
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError("Incomplete or inconsistent preservation receipt")
    if receipt["source_kernel"] != "kentookumura/exp005-external-rebench-edit-sft-train":
        raise ValueError("Wrong source kernel")
    scientific = copy.deepcopy(base["training"])
    if scientific.pop("resume_from", None):
        raise ValueError("Base already points to a different continuation")
    scientific.pop("job_deadline_unix", None)
    scientific["real_example_count"] = 2047
    if scientific != source_contract["contract"]["training"]:
        raise ValueError("Scientific training contract changed")
    if (
        digest(source_contract["contract"]) != source_contract["sha256"]
        or source_contract["sha256"] != receipt["contract_sha256"]
    ):
        raise ValueError("Checkpoint contract digest mismatch")
    candidate = copy.deepcopy(base)
    candidate["training"]["resume_from"] = RESUME_PATH
    sources = candidate["runtime"]["kaggle"]["train"]["kernel_sources"]
    if RESUME_KERNEL in sources:
        raise ValueError("Duplicate checkpoint input")
    sources.append(RESUME_KERNEL)
    return candidate


def verified_inputs():
    run = first.load(preservation.DIRECTORY / "run.json")
    receipt_path = preservation.DIRECTORY / "verification.json"
    manifest_path = preservation.DIRECTORY / "preservation_manifest.json"
    receipt, manifest = first.load(receipt_path), first.load(manifest_path)
    assert run["phase"] == "verified" and run["kernel"] == RESUME_KERNEL and run["version"] == 1
    assert run["observation"]["version_status"]["status"] == "COMPLETE"
    assert run["receipt_sha256"] == first.sha(receipt_path)
    assert receipt["manifest_sha256"] == first.sha(manifest_path)
    plan = first.load(preservation.PLAN)
    assert receipt["plan_sha256"] == digest(plan)
    assert set(manifest["files"]) == {
        name.removeprefix("artifacts/training/") for name in plan["files"]
    }
    for name, spec in manifest["files"].items():
        original = plan["files"]["artifacts/training/" + name]
        assert spec["bytes"] == original["bytes"]
        assert re.fullmatch(r"[0-9a-f]{64}", spec["sha256"])
        if original.get("sha256"):
            assert spec["sha256"] == original["sha256"]
    return run, receipt


def prepare():
    assert not PREPARED.exists(), "Prepared continuation already exists; inspect instead"
    run, receipt = verified_inputs()
    source_contract = first.load(preservation.DIRECTORY / "evidence/exp005_contract.json")
    base = first.execution.config()
    candidate = continuation_config(base, receipt, source_contract)
    assert first.sha(first.SOURCE) == source_contract["contract"]["source_sha256"]
    old = first.load(retry.paths(9)[0])
    metadata = copy.deepcopy(old["metadata"])
    metadata["kernel_sources"].append(RESUME_KERNEL)
    assert metadata["kernel_sources"] == candidate["runtime"]["kaggle"]["train"]["kernel_sources"]
    assert not packaging.metadata_validation_errors(metadata)
    runtime = candidate["runtime"]["kaggle"]["train"]
    support = packaging.collect_support_files(
        first.EXP,
        False,
        runtime["bootstrap_files"],
        runtime.get("bootstrap_dependency_files"),
        runtime.get("include_experiment_sources", True),
    )
    support["config.yaml"] = yaml.safe_dump(candidate, allow_unicode=True, sort_keys=False).encode()
    package = DIRECTORY / "package"
    package.mkdir(parents=True, exist_ok=False)
    (DIRECTORY / "candidate_config.yaml").write_bytes(support["config.yaml"])
    packaging.write_kaggle_notebook(
        first.SOURCE.with_suffix(".ipynb"), package / metadata["code_file"], support
    )
    packaging.write_json(package / "kernel-metadata.json", metadata)
    proof = {
        "at_jst": first.now(),
        "phase": "prepared_not_dispatched",
        "base_config_sha256": first.sha(first.EXP / "config.yaml"),
        "candidate_config_sha256": first.sha(DIRECTORY / "candidate_config.yaml"),
        "source_sha256": first.sha(first.SOURCE),
        "notebook_sha256": first.sha(first.SOURCE.with_suffix(".ipynb")),
        "package_sha256": first.sha(package / metadata["code_file"]),
        "metadata": metadata,
        "preserved_kernel": run["kernel"],
        "preserved_version": 1,
        "receipt_sha256": run["receipt_sha256"],
        "manifest_sha256": receipt["manifest_sha256"],
        "resume_from": RESUME_PATH,
        "optimizer_steps_completed": 95,
        "optimizer_steps_remaining": 33,
        "total_optimizer_steps": 128,
        "authorization": retry.AUTHORIZATION,
        "launch_requires_fresh_positive_gpu_quota": True,
        "launch_requires_latest_source_and_preservation_versions": True,
        "automation_status": "PAUSED",
    }
    first.execution.save(PREPARED, proof)
    print(json.dumps(proof, ensure_ascii=False))


def current_quota():
    raw = first.subprocess.run(
        ["uv", "run", "kaggle", "quota", "--format", "json"],
        cwd=first.ROOT,
        env=first.execution.ENV,
        capture_output=True,
        text=True,
        check=True,
        timeout=90,
    ).stdout
    return json.loads(raw[raw.index("[") :])


def verify():
    proof = first.load(PREPARED)
    assert proof["phase"] == "prepared_not_dispatched"
    package = DIRECTORY / "package"
    metadata = first.load(package / "kernel-metadata.json")
    assert metadata == proof["metadata"]
    assert not packaging.metadata_validation_errors(metadata)
    notebook = first.load(package / metadata["code_file"])
    assert first.sha(package / metadata["code_file"]) == proof["package_sha256"]
    assert notebook["cells"][1:] == first.load(first.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    candidate = yaml.safe_load((DIRECTORY / "candidate_config.yaml").read_text())
    runtime = candidate["runtime"]["kaggle"]["train"]
    expected = packaging.collect_support_files(
        first.EXP,
        False,
        runtime["bootstrap_files"],
        runtime.get("bootstrap_dependency_files"),
        runtime.get("include_experiment_sources", True),
    )
    expected["config.yaml"] = (DIRECTORY / "candidate_config.yaml").read_bytes()
    with zipfile.ZipFile(
        io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))
    ) as archive:
        assert (
            set(archive.namelist()) == set(expected) == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        )
        for name, content in expected.items():
            assert archive.read(name) == content
            assert constants["_KAGGLE_SUPPORT_MANIFEST"][name] == {
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
    checks = {}
    for kind, marker in (
        ("test", "passed"),
        ("check", "files already formatted"),
        ("validate", "experiment validation passed (strict)"),
    ):
        path = first.ART / f"training_resume_{kind}_20261031.log"
        text = path.read_text()
        assert marker in text and "FAILED" not in text and " failed" not in text
        checks[kind] = {"path": str(path), "sha256": first.sha(path)}
    proof.update(
        verified_at_jst=first.now(),
        checks=checks,
        controller_sha256=first.sha(__file__),
        all_embedded_files_verified=True,
    )
    first.execution.save(PREPARED, proof)
    print(json.dumps({"verified": True, "files": len(expected), "at_jst": first.now()}))


def launch():
    state_path, preflight_path = retry.paths(10)
    with first.execution.execution_lock(first.ART / "execution.lock"):
        assert not state_path.exists(), "Dispatch already attempted; inspect without repeating"
        proof = first.load(PREPARED)
        assert proof["controller_sha256"] == first.sha(__file__)
        assert proof["all_embedded_files_verified"]
        for check in proof["checks"].values():
            assert first.sha(check["path"]) == check["sha256"]
        for path, key in (
            (first.EXP / "config.yaml", "base_config_sha256"),
            (DIRECTORY / "candidate_config.yaml", "candidate_config_sha256"),
            (first.SOURCE, "source_sha256"),
            (first.SOURCE.with_suffix(".ipynb"), "notebook_sha256"),
        ):
            assert first.sha(path) == proof[key], f"Prepared input changed: {path.name}"
        run, receipt = verified_inputs()
        assert receipt["manifest_sha256"] == proof["manifest_sha256"]
        assert run["receipt_sha256"] == proof["receipt_sha256"]
        for job in (first.load(retry.paths(9)[0]), run):
            remote = first.read_with_deadline(lambda job=job: first.inspect(job), 90)
            assert remote["matches_latest_version"]
            assert remote["version_status"]["status"] == "COMPLETE"
        quota = current_quota()
        gpu = next(value for value in quota if value["resource"] == "GPU")
        first.execution.save(
            DIRECTORY / "launch_gate.json", {"at_jst": first.now(), "quota": quota}
        )
        if float(gpu["remaining"].removesuffix("h")) <= 0:
            print(json.dumps({"phase": "awaiting_gpu_quota", "gpu": gpu}))
            return
        api = retry.KaggleApi()
        api.authenticate()
        pages = first.read_with_deadline(
            lambda: api.competition_list_pages("gemma-4-developer-agent"), 90
        )
        guidance = next(page.content for page in pages if "accelerator" in page.name.lower())
        assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
        candidate = yaml.safe_load((DIRECTORY / "candidate_config.yaml").read_text())
        corpus = first.read_with_deadline(
            lambda: first.inspect(
                {
                    "kind": "corpus_training_input",
                    "kernel": candidate["training"]["corpus_input"]["kernel"],
                    "version": 1,
                }
            ),
            90,
        )
        assert corpus["matches_latest_version"] and corpus["version_status"]["status"] == "COMPLETE"
        datasets = {}
        for identifier in (
            "kentookumura/exp005-training-wheels",
            "kentookumura/exp005-training-vision-wheels",
        ):
            rows = first.read_with_deadline(
                lambda identifier=identifier: api.dataset_list(
                    mine=True, search=identifier.split("/")[1]
                ),
                60,
            )
            row = next(item for item in rows if item and item.ref == identifier)
            status = first.read_with_deadline(
                lambda identifier=identifier: api.dataset_status(identifier), 60
            )
            assert row.is_private and row.current_version_number == 1 and status == "ready"
            datasets[identifier] = {"version": 1, "private": True, "status": status}
        candidate["runtime"]["gpu_session_limit_seconds"] = first.execution.quota_seconds(
            quota,
            2,
            candidate["runtime"]["notebook_time_limit_hours"] * 3600,
            candidate["training"]["deadline_margin_minutes"] * 60,
        )
        first.execution.write_config(candidate)
        first.execution.make("validate-exp")
        first.execution.make(
            "prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook train --no-src --run-on-push"
        )
        metadata, package = retry.inspect_package(candidate)
        assert metadata == proof["metadata"]
        preflight = {
            **proof,
            "version": 10,
            "at_jst": first.now(),
            "config_sha256": first.sha(first.EXP / "config.yaml"),
            "package": package,
            "quota": quota,
            "quota_multiplier": 2,
            "official_guidance": guidance,
            "corpus": corpus,
            "datasets": datasets,
            "gpu_session_limit_seconds": candidate["runtime"]["gpu_session_limit_seconds"],
            "dependency_supplement": candidate["training"]["dependency_supplement"],
            "training_examples": 2047,
            "dev_examples": 101,
            "active_variants": 1,
            "model_configs": 1,
            "training_runs": 1,
            "folds": 1,
            "cross_validation": False,
            "booster_count": 0,
            "control_retraining": False,
            "resume_state_verified": receipt,
        }
        first.execution.save(preflight_path, preflight)
        job = {
            "at_jst": first.now(),
            "kind": "train",
            "kernel": metadata["id"],
            "version": 10,
            "phase": "dispatching",
            "launcher_pid": os.getpid(),
            "authorization": retry.AUTHORIZATION,
            "metadata": metadata,
            "package": package,
            "preflight": str(preflight_path),
            "resume_optimizer_steps": 95,
            "automation_status": "PAUSED",
        }
        first.execution.save(state_path, job)
        pushed = first.execution.make("push-kaggle-notebook", "NOTEBOOK=train")
        match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
        assert match and int(match[1]) == 10, "Unknown dispatch; inspect without repeating"
        job.update(phase="running", pushed_at_jst=first.now())
        first.execution.save(state_path, job)
        first.read_with_deadline(
            lambda: first.execution.verify_remote_metadata("train", metadata, 10), 90
        )
        job["remote_metadata_verified"] = True
        first.execution.save(state_path, job)
    retry.observe(10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "verify", "launch"])
    args = parser.parse_args()
    globals()[args.action]()
