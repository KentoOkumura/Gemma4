"""Prepare a private checkpoint and verify same-revision continuation of v14."""

import copy
import hashlib
import json
import runpy
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
SOURCE = EXP / f"{EXP.name}_inference.py"
OLD = EXP / "artifacts/kaggle_inference_v14/artifacts/full_generation_v8/budget_control_local_edit"
DEST = EXP / "artifacts/deployment/full_generation_v8_resume_v14"
DATASET = "kentookumura/gemma4-exp004-resume-v14"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def main():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    with zipfile.ZipFile(EXP / "assets/execution_seven_minute_v8_source.zip") as executed:
        previous = yaml.safe_load(executed.read("config.yaml"))
        for name in executed.namelist():
            if name != "config.yaml":
                assert executed.read(name) == (EXP / name).read_bytes(), name
    # Only resume inputs may differ from the original full run.
    normalized = copy.deepcopy(config)
    normalized["runtime"]["resume_dir"] = None
    normalized["runtime"].pop("resume_checkpoint", None)
    infer = normalized["runtime"]["kaggle"]["inference"]
    infer["dataset_sources"] = [s for s in infer["dataset_sources"] if DATASET not in s]
    infer["bootstrap_files"] = [
        p for p in infer["bootstrap_files"] if p != "assets/resume_dataset_v14_sha256.json"
    ]
    assert normalized == previous
    nb = runpy.run_path(str(SOURCE))
    audit = json.loads(
        (EXP / "artifacts/kaggle_inference_v14/download_full_audit.json").read_text()
    )
    assert audit["full_checkpoint_verified"] and audit["all_finished_result_rows_identical"]
    inventory = nb["validate_checkpoint"](OLD)
    manifest = json.loads((OLD / "manifest.json").read_text())
    rows = json.loads((OLD / "task_results.json").read_text())
    tasks = [SimpleNamespace(instance_id=r["instance_id"], repo=r["repo"]) for r in rows]
    records = [nb["primary_record"](OLD, task) for task in tasks]
    assert sum(r["state"] == "finished" for r in records) == 124
    assert [r["instance_id"] for r in records if r["state"] == "interrupted"] == ["rich_3067"]
    pending = [r["instance_id"] for r in records if r["state"] == "unattempted"]
    assert len(pending) == 4 and pending[0] == "rich_3006"
    assert sha(SOURCE) == manifest["contract"]["source_sha256"]
    agent_hashes = {
        name: hashlib.sha256(text.encode()).hexdigest()
        for name, text in nb["render_variant_files"](config, EXP).items()
    }
    assert agent_hashes == manifest["contract"]["agent_file_sha256"]
    assert nb["common_contract"](config)["generation_limits"] == {
        "max_time_minutes": 7,
        "max_tool_calls": 28,
        "max_turns": 80,
        "timeout_seconds": 240,
    }
    stage = EXP / "artifacts/resume_dataset_v14"
    stage.mkdir(parents=True, exist_ok=True)
    archive = stage / "full_generation_v8_v14.zip"
    names = sorted(audit["files_sha256"])
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in names:
            assert sha(OLD / name) == audit["files_sha256"][name], name
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, (OLD / name).read_bytes())
    inventory_path = EXP / "assets/resume_dataset_v14_sha256.json"
    save(inventory_path, {name: sha(OLD / name) for name in names})
    save(
        stage / "dataset-metadata.json",
        {
            "title": "Gemma4 exp004 resume v14",
            "id": DATASET,
            "licenses": [{"name": "other"}],
            "description": (
                "Private exp004 checkpoint from kernel version 14: 124 finished first attempts "
                "and one interrupted first attempt. Continue only the 4 unattempted tasks. "
                "All checkpoint files are SHA-256 verified before use."
            ),
        },
    )
    config["runtime"]["resume_dir"] = "resume/full_generation_v8_v14"
    checkpoint = {
        "archive": None,
        "archive_sha256": sha(archive),
        "manifest_sha256": sha(OLD / "manifest.json"),
        "source_sha256": manifest["contract"]["source_sha256"],
        "config_sha256": manifest["contract"]["config_sha256"],
        "kernel_version": 14,
        "preserved_finished_tasks": 124,
        "preserved_interrupted_tasks": 1,
        "reason": (
            "Authorized same-v8 continuation after the Notebook timeout; "
            "preserve all 125 first attempts "
            "including rich_3067 interruption"
        ),
        "dataset_dir": "/kaggle/input/datasets/" + DATASET,
        "file_inventory": str(inventory_path.relative_to(EXP)),
        "file_inventory_sha256": sha(inventory_path),
    }
    config["runtime"]["resume_checkpoint"] = checkpoint
    infer = config["runtime"]["kaggle"]["inference"]
    if DATASET + "/1" not in infer["dataset_sources"]:
        infer["dataset_sources"].append(DATASET + "/1")
    if checkpoint["file_inventory"] not in infer["bootstrap_files"]:
        infer["bootstrap_files"].append(checkpoint["file_inventory"])
    contract_config = copy.deepcopy(config)
    contract_config["runtime"]["resume_dir"] = None
    contract_config["runtime"].pop("kaggle", None)
    contract_config["runtime"].pop("session_budget_seconds", None)
    current = copy.deepcopy(manifest["contract"])
    current["config_sha256"] = nb["content_sha"](contract_config)
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        base = Path(directory)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(base / "input")
        local = copy.deepcopy(config)
        local["runtime"]["resume_checkpoint"]["dataset_dir"] = str(base / "input")
        restored = nb["restore_resume_archive"](local, EXP)
        target = base / "new"
        target.mkdir()
        nb["initialize_checkpoint"](target, current, restored, checkpoint)
        assert nb["validate_checkpoint"](target) == inventory
        assert [nb["primary_record"](target, t) for t in tasks] == records
    (EXP / "config.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000)
    )
    proof = {
        "observed_at": datetime.now(UTC).isoformat(),
        "resume_kernel_version": 14,
        "preserved_finished_tasks": 124,
        "preserved_interrupted_task_ids": ["rich_3067"],
        "pending_task_ids": pending,
        "verified_checkpoint_files": len(inventory),
        "dataset_files": len(names),
        "archive_sha256": sha(archive),
        "archive_bytes": archive.stat().st_size,
        "all_first_attempts_identical_after_restore": True,
        "source_and_agent_bytes_identical_to_v14": True,
        "agent_file_sha256": agent_hashes,
        "source_sha256": sha(SOURCE),
        "config_sha256": sha(EXP / "config.yaml"),
        "manifest_sha256": checkpoint["manifest_sha256"],
        "independent_session_limit": None,
        "only_resume_configuration_changed": True,
    }
    save(DEST / "restore_preflight.json", proof)
    print(json.dumps(proof, ensure_ascii=False))


if __name__ == "__main__":
    main()
