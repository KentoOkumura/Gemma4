"""Preserve the failed version and validated repair; do not dispatch a retry."""

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    artifacts = execution.ARTIFACTS
    state_path = artifacts / "environment_repair_run_20261020.json"
    state_before = state_path.read_bytes()
    state = json.loads(state_before)
    preparation, verification = state["jobs"]["env_prepare"], state["jobs"]["env_verify"]
    assert preparation["phase"] == "verified"
    assert verification["phase"] == "failed" and verification["version"] == 1
    assert verification["observation"]["latest_version"] == 1
    assert verification["observation"]["status"]["status"] == "ERROR"
    control = json.loads((artifacts / "environment_repair_continuation.json").read_text())
    assert control["phase"] == "stopped" and not Path(f"/proc/{control['pid']}").exists()
    with execution.execution_lock(Path(control["lock_path"])):
        continuation_lock_free = True
    teacher_path = artifacts / "teacher_preparation_state.json"
    teacher_before = teacher_path.read_bytes()
    teacher = json.loads(teacher_before)
    assert teacher["data"]["phase"] == "blocked" and teacher["data"]["version"] == 3
    value = execution.config()
    manifest_path = (
        artifacts / "kaggle_outputs/env_prepare-v1/artifacts/environment_repair/input_manifest.json"
    )
    manifest = json.loads(manifest_path.read_text())
    proof = json.loads(manifest_path.with_name("verification.json").read_text())
    assert sha(manifest_path) == preparation["manifest_sha256"] == proof["manifest_sha256"]
    assert proof["all_files_verified"] and proof["verified_files"] == len(manifest["files"])
    assert len(manifest["ready_tasks"]) == 4 and not manifest["failed_tasks"]
    assert value["external_data"]["environment_repair_validation"]["prepared_manifest_sha256"] == sha(manifest_path)
    failure_log = artifacts / "kaggle_env_verify_v1_failure.log"
    failure = "Original official wheel content changed or missing: adk_eval_core-0.1.0-py3-none-any.whl"
    text = failure_log.read_text()
    assert failure in text and '"verified_files": 41' in text
    assert "repair_verification_started" not in text and '"stage": "test_started"' not in text
    checks = {}
    for label, filename, success in [
        ("check_exp", "env_verify_v1_repair_check_20261020.log", "All checks passed!"),
        ("test_exp", "env_verify_v1_repair_tests_20261020.log", "207 passed"),
        ("validate_exp", "env_verify_v1_repair_validate_20261020.log", "validation passed"),
        ("package", "env_verify_v1_repair_package_validation_20261020.log", "push-ready"),
    ]:
        path = artifacts / filename
        assert success in path.read_text()
        checks[label] = {"path": str(path), "sha256": sha(path), "result": success}
    reproduction = artifacts / "env_verify_v1_regression_before_20261020.log"
    assert "4 failed" in reproduction.read_text()
    old_package = artifacts / "env_verify_v1_failure"
    package = EXP / "kaggle/env_verify"
    name = f"{EXP.name}_env_verify.ipynb"
    assert sha(old_package / name) != sha(package / name)
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    assert metadata["is_private"] and not metadata["enable_internet"]
    assert not metadata["enable_gpu"] and not metadata["enable_tpu"]
    now = datetime.now(UTC)
    report = {
        "at": now.isoformat(), "at_jst": now.astimezone(ZoneInfo("Asia/Tokyo")).isoformat(),
        "kind": "env_verify", "version": 1, "remote": verification["observation"],
        "failure": failure, "failure_log": str(failure_log), "failure_log_sha256": sha(failure_log),
        "failure_before": "pip installation and all four task tests",
        "cause": "The unchanged parent installer followed official_override_wheels to an unattached legacy Dataset after all preserved wheels passed SHA checks",
        "repair": "Only after complete preserved-manifest verification, use that directory and clear legacy runtime path overrides; retain package bytes, hashes, versions and parent installer",
        "prepared_output": {
            "version": 1, "manifest_sha256": sha(manifest_path),
            "verified_files": proof["verified_files"], "ready_tasks": manifest["ready_tasks"],
        },
        "reproduction": {"path": str(reproduction), "sha256": sha(reproduction), "failed_cases": 4},
        "checks": checks,
        "source_sha256": {
            filename: sha(EXP / filename) for filename in [
                "offline_wheels.py",
                f"{EXP.name}_data.py", f"{EXP.name}_inference.py", f"{EXP.name}_env_verify.py",
            ]
        },
        "failed_package_sha256": sha(old_package / name),
        "repaired_package_sha256": sha(package / name),
        "retry_push_performed": False,
        "continuation": {**control, "process_exists": False, "os_lock_free": continuation_lock_free},
    }
    output = artifacts / "env_verify_v1_failure_repair_20261020.json"
    execution.save(output, report)
    execution.event(
        "execution_stopped", kind="env_verify", kernel=verification["kernel"], version=1,
        error=failure, output=str(output),
    )
    execution.record({"execution.env_verify_v1_failure_repair_20261020": report}, status="failed")
    notes = EXP / "SESSION_NOTES.md"
    current = "検証用v1の入力接続不備を修正・検査済み。保存済み4課題を使う検証用v2の追加実行は承認待ち。"
    notes.write_text(re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )", r"\g<1>- " + current + "\n",
        notes.read_text(), count=1, flags=re.S,
    ))
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$", "- 次: " + current + " [実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(), count=1, flags=re.M,
    ))
    assert state_path.read_bytes() == state_before and teacher_path.read_bytes() == teacher_before
    print(json.dumps({"evidence": str(output), "tests_passed": 207, "retry_push_performed": False}))
