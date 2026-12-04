"""Prepare and record the approved full run of the unchanged v6 candidate."""

import argparse
import hashlib
import json
import re
import runpy
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"
RUN = "inference_v8_full_generation_v6"
DEST = EXP / "artifacts/deployment/inference_v8"
SOURCE = EXP / f"{EXP.name}_inference.py"
NB = runpy.run_path(str(SOURCE), run_name="full_generation_preflight")
PULLED = Path("/tmp/kaggle-pull/exp004-inference-v8")
LOG = Path("/tmp/exp004-inference-v8-live.log")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("action", choices=["prepare", "package", "launch", "progress"])
args = parser.parse_args()
now = datetime.now(UTC).isoformat()
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
assert config["comparison"]["revision"] == "v6"
assert config["comparison"]["active_variant"] == "budget_control_local_edit"
assert config["runtime"]["resume_dir"] is None
with zipfile.ZipFile(EXP / "assets/execution_call_repair_diagnostic_v1_source.zip") as archive:
    previous = yaml.safe_load(archive.read("config.yaml"))
    for key in ("agent", "candidate", "control", "validation", "model"):
        assert config[key] == previous[key], key
    for name in (
        f"{EXP.name}_inference.py", "raw_call_capture.py", "skill/SKILL.md",
        "skill/scripts/control.py", "skill/assets/editor.py", "assets/parent_config.yaml",
    ):
        assert archive.read(name) == (EXP / name).read_bytes(), name
    assert NB["common_contract"](config) == NB["common_contract"](previous)

if args.action == "prepare":
    assert RUN not in metrics["evidence"]["execution_runs"], "Run already launched"
    quota_raw = subprocess.run(
        ["uv", "run", "--no-sync", "kaggle", "quota", "--format", "json"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout
    quota = json.loads(quota_raw)
    gpu = next(item for item in quota if item["resource"] == "GPU")
    remaining = float(gpu["remaining"].removesuffix("h"))
    accelerator = EXP / "artifacts/accelerators_before_full_v6.txt"
    assert "twice the rate" in accelerator.read_text()
    cap = min(int(remaining * 3600 / 2), config["runtime"]["notebook_time_limit_hours"] * 3600)
    assert cap > config["runtime"]["session_stop_margin_seconds"]
    config["runtime"]["session_budget_seconds"] = cap
    config["runtime"]["raw_call_diagnostic"]["enabled"] = False
    config["runtime"]["output_dir"] = "artifacts/full_generation_v6"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
    quota_path = EXP / "artifacts/quota_before_full_v6.json"
    save_json(quota_path, {"observed_at": now, "resources": quota})
    historical = json.loads((EXP / "artifacts/kaggle_inference_v3/artifacts/budget_control_local_edit/manifest.json").read_text())
    ids = historical["contract"]["task_ids"]
    assert len(ids) == len(set(ids)) == config["validation"]["denominator"] == 129
    tasks = [SimpleNamespace(instance_id=key) for key in ids]
    assert NB["select_generation_tasks"](config, tasks) is tasks
    assert NB["render_variant_files"](config, EXP) == NB["render_variant_files"](previous, EXP)
    metrics["evidence"]["execution_resource_before_v8"] = {
        "observed_at": now, "quota_file": str(quota_path.relative_to(EXP)), "quota": quota,
        "resource": "NvidiaL4", "l4_quota_multiplier": 2,
        "accelerator_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
        "accelerator_evidence": str(accelerator.relative_to(EXP)),
        "accelerator_evidence_sha256": sha(accelerator),
        "quota_refresh_timezone": "not supplied by API", "session_budget_seconds": cap,
        "session_stop_margin_seconds": config["runtime"]["session_stop_margin_seconds"],
        "generation_revision": "v6", "task_count": 129, "candidate_variants": 1,
        "additional_control_sessions": 0, "resume_input": None,
        "agent_files_identical_to_v7": True, "common_contract_identical_to_v7": True,
        "diagnostic_mode": False, "output_dir": config["runtime"]["output_dir"],
    }
    save_json(metrics_path, metrics)
    print(json.dumps({"prepared": True, "tasks": 129, "quota": quota, "session_cap_seconds": cap}))

elif args.action == "package":
    assert not config["runtime"]["raw_call_diagnostic"]["enabled"]
    package = EXP / "kaggle/inference"
    local = json.loads((package / "kernel-metadata.json").read_text())
    assert local["id"] == KERNEL and local["machine_shape"] == "NvidiaL4"
    assert local["enable_gpu"] and local["is_private"] and local["run_on_push"]
    assert not local["enable_internet"] and not local["enable_tpu"]
    assert local["competition_sources"] == ["gemma-4-developer-agent"]
    assert sha(package / "config.yaml") == sha(config_path)
    files = NB["render_variant_files"](config, EXP)
    agent_dir, agent_zip = NB["package_agent"](config, EXP / "artifacts/full_v6_agent_package", base_dir=EXP)
    proof = {
        "checked_at": now, "metadata": local, "config_sha256": sha(config_path),
        "source_sha256": sha(SOURCE), "package_notebook_sha256": sha(package / local["code_file"]),
        "submission_sha256": sha(agent_zip),
        "agent_file_sha256": {name: sha(agent_dir / name) for name in files},
        "agent_files_identical_to_v7": True,
    }
    names = ["config.yaml", SOURCE.name, "compare_runs.py", "prepare_notebooks.py", "raw_call_capture.py", "skill/SKILL.md", "skill/scripts/control.py", "skill/assets/editor.py", "assets/parent_config.yaml"]
    archive_path = EXP / "assets/execution_full_generation_v6_source.zip"
    if not archive_path.exists():
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in names:
                archive.write(EXP / name, name)
    with zipfile.ZipFile(archive_path) as archive:
        assert all(archive.read(name) == (EXP / name).read_bytes() for name in names)
    proof.update(source_archive=str(archive_path.relative_to(EXP)), source_archive_sha256=sha(archive_path))
    save_json(DEST / "package_preflight.json", proof)
    print(json.dumps({"package_verified": True, "archive": proof["source_archive"], "agent_files": len(files)}))

elif args.action == "launch":
    from kaggle import api

    package = EXP / "kaggle/inference"
    local = json.loads((package / "kernel-metadata.json").read_text())
    remote = json.loads((PULLED / "kernel-metadata.json").read_text())
    def cells(path):
        return [(cell["cell_type"], "".join(cell["source"])) for cell in json.loads(path.read_text())["cells"]]
    assert cells(package / local["code_file"]) == cells(PULLED / remote["code_file"])
    for key in ("id", "machine_shape", "enable_gpu", "enable_internet", "is_private", "competition_sources", "model_sources", "docker_image"):
        assert local[key] == remote[key], key
    assert remote["id_no"] == 138611789
    assert sha(config_path) == sha(package / "config.yaml")
    proof = json.loads((DEST / "package_preflight.json").read_text())
    for source in (PULLED / remote["code_file"], PULLED / "kernel-metadata.json", config_path):
        (DEST / source.name).write_bytes(source.read_bytes())
    run = {
        "kernel_id": KERNEL, "kernel_id_no": remote["id_no"], "kernel_version": 8,
        "generation_revision": "v6", "url": f"https://www.kaggle.com/code/{KERNEL}",
        "observed_at": now, "worker_status": str(api.kernels_status(KERNEL).status).split(".")[-1],
        "resource": "NvidiaL4", "internet_enabled": False, "task_count": 129,
        "output_dir": "artifacts/full_generation_v6/budget_control_local_edit",
        "resume_input": None, "additional_control_generation": False,
        "pulled_source_cells_match": True, "pulled_metadata_match": True,
        "source_sha256": proof["source_sha256"], "config_sha256": proof["config_sha256"],
        "package_notebook_sha256": proof["package_notebook_sha256"],
        "pulled_notebook_sha256": sha(PULLED / remote["code_file"]),
        "agent_file_sha256": proof["agent_file_sha256"],
        "candidate_submission_sha256": proof["submission_sha256"],
        "source_archive": proof["source_archive"], "source_archive_sha256": proof["source_archive_sha256"],
        "deployment_evidence": str(DEST.relative_to(EXP)),
        "model_generation_started": False, "notebook_runtime_seconds": None,
    }
    metrics["status"] = "running"
    metrics["evidence"]["execution_runs"][RUN] = run
    save_json(metrics_path, metrics)
    print(json.dumps({"launch_verified": True, "worker_status": run["worker_status"], "version": 8}))

else:
    text = LOG.read_text()
    gpus = []
    for line in text.splitlines():
        if line.startswith('{"gpus":'):
            try:
                gpus = json.loads(line)["gpus"]
            except ValueError:
                pass
    started = list(dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", text)))
    proof = {"observed_at": now, "gpus": gpus, "started_task_ids": started,
             "official_compile_observed": bool(started), "model_generation_started": bool(started)}
    if gpus:
        assert len(gpus) == 4 and all(gpu["name"] == "NVIDIA L4" for gpu in gpus)
        metrics["evidence"].setdefault("kaggle", {}).update(resource="NvidiaL4", gpus=gpus, kernel_id=KERNEL, kernel_version=8)
    metrics["evidence"]["execution_runs"][RUN].update(proof)
    save_json(DEST / "startup_observations.json", proof)
    save_json(metrics_path, metrics)
    print(json.dumps(proof))
