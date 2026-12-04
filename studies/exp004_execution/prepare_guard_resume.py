"""Preserve all v9 first attempts and prepare the parser-remedy resume locally."""

import ast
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

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
SOURCE = EXP / f"{EXP.name}_inference.py"
OLD = EXP / "artifacts/kaggle_inference_v9/artifacts/full_generation_v6/budget_control_local_edit"
NB = runpy.run_path(str(SOURCE), run_name="parser_guard_resume_preflight")
config = yaml.safe_load((EXP / "config.yaml").read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with zipfile.ZipFile(EXP / "assets/execution_full_generation_v6_resume_source.zip") as executed:
    previous_config = yaml.safe_load(executed.read("config.yaml"))
    for name in ("agent", "candidate", "control", "validation", "model"):
        assert config[name] == previous_config[name], name
    for name in ("raw_call_capture.py", "skill/SKILL.md", "skill/scripts/control.py", "skill/assets/editor.py", "assets/parent_config.yaml"):
        assert executed.read(name) == (EXP / name).read_bytes(), name
    assert NB["common_contract"](config) == NB["common_contract"](previous_config)

    def functions(raw):
        return {
            node.name: ast.dump(node) for node in ast.parse(raw).body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }

    before, after = functions(executed.read(SOURCE.name)), functions(SOURCE.read_bytes())
    assert before.keys() == after.keys()
    changed = sorted(name for name in before if before[name] != after[name])
    assert changed == ["configure_raw_capture", "initialize_checkpoint", "verify_raw_capture_started"], changed

audit = json.loads((OLD.parents[2] / "download_full_audit.json").read_text())
assert audit["full_checkpoint_downloaded"] and audit["kernel_version"] == 9
inventory = NB["validate_checkpoint"](OLD)
assert len(inventory) == audit["sealed_files_verified"]
manifest = json.loads((OLD / "manifest.json").read_text())
rows = json.loads((OLD / "task_results.json").read_text())
tasks = [SimpleNamespace(instance_id=row["instance_id"], repo=row["repo"]) for row in rows]
pending = [task.instance_id for task in tasks if NB["primary_record"](OLD, task)["state"] == "unattempted"]
assert len(pending) == 112 and pending[0] == "requests_7205"
assert sum(NB["primary_record"](OLD, task)["state"] == "finished" for task in tasks) == 17
names = set(inventory) | {"manifest.json", "checkpoint_sha256.json", "reused_environment_audit.json"}
names.update(str(path.relative_to(OLD)) for path in (OLD / "sessions").rglob("*") if path.is_file())
archive = EXP / "artifacts/resume_full_v6_v9.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
    for name in sorted(names):
        info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        bundle.writestr(info, (OLD / name).read_bytes())
guard = config["runtime"]["server_failure_capture"]["parser_progress_guard"]
config["runtime"]["resume_dir"] = "resume/full_generation_v6_v9"
config["runtime"]["resume_checkpoint"] = {
    "archive": "resume/full_generation_v6_v9.zip", "archive_sha256": sha(archive),
    "manifest_sha256": sha(OLD / "manifest.json"),
    "source_sha256": manifest["contract"]["source_sha256"],
    "config_sha256": manifest["contract"]["config_sha256"],
    "kernel_version": 9, "preserved_finished_tasks": 17,
    "reason": "Authorized parser nonprogress remedy; preserve all 17 first attempts",
    "parser_progress_guard": guard,
}
config["runtime"]["kaggle"]["inference"]["bootstrap_dependency_files"] = [{
    "source": str(archive.relative_to(ROOT)), "destination": "resume/full_generation_v6_v9.zip",
}]
(EXP / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
contract_config = copy.deepcopy(config)
contract_config["runtime"]["resume_dir"] = None
contract_config["runtime"].pop("kaggle", None)
contract_config["runtime"].pop("session_budget_seconds", None)
current = copy.deepcopy(manifest["contract"])
current.update(source_sha256=sha(SOURCE), config_sha256=NB["content_sha"](contract_config), parser_progress_guard=guard)
with tempfile.TemporaryDirectory(dir="/tmp") as directory:
    base = Path(directory)
    path = base / config["runtime"]["resume_checkpoint"]["archive"]
    path.parent.mkdir(parents=True)
    path.write_bytes(archive.read_bytes())
    restored = NB["restore_resume_archive"](config, base)
    target = base / "new"
    target.mkdir()
    NB["initialize_checkpoint"](target, current, restored, config["runtime"]["resume_checkpoint"])
    assert NB["validate_checkpoint"](target) == inventory
    assert [NB["primary_record"](target, task) for task in tasks] == [NB["primary_record"](OLD, task) for task in tasks]
proof = {
    "observed_at": datetime.now(UTC).isoformat(), "new_kaggle_run_started": False,
    "resume_kernel_version": 9, "preserved_finished_tasks": 17, "pending_tasks": len(pending),
    "next_task": pending[0], "verified_checkpoint_files": len(inventory),
    "resume_archive_sha256": sha(archive), "resume_archive_bytes": archive.stat().st_size,
    "resume_manifest_sha256": sha(OLD / "manifest.json"),
    "all_first_attempts_identical_after_restore": True, "agent_bytes_identical_to_v9": True,
    "generation_grading_functions_unchanged": True, "changed_notebook_functions": changed,
    "parser_progress_guard": guard, "source_sha256": sha(SOURCE),
    "contract_config_sha256": current["config_sha256"], "config_file_sha256": sha(EXP / "config.yaml"),
}
(EXP / "artifacts/parser_guard_resume_preflight.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(proof, ensure_ascii=False))
