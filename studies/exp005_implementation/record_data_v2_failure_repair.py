"""Record data v2 failure and validated input resolution without another push."""

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    artifacts = execution.ARTIFACTS
    output = artifacts / "data_v2_failure_repair_20261020.json"
    assert not output.exists(), "Failure/repair already recorded"
    metrics = json.loads((EXP / "metrics.json").read_text())
    current = metrics["evidence"]["execution"]
    assert max(row["version"] for row in current["jobs"]["data"].values()) == 2
    assert not Path(f"/proc/{current['runner']['process_id']}").exists()
    state_path = artifacts / "teacher_preparation_state.json"
    state = json.loads(state_path.read_text())
    assert state["data"]["version"] == 2
    retry = json.loads((artifacts / "data_v2_retry_20261020.json").read_text())
    assert state["jobs"] == retry["consolidation_jobs"]
    remote = json.loads((artifacts / "data_v2_retry_observation_20261020.json").read_text())
    assert remote["observation"]["latest_version"] == 2
    assert remote["observation"]["version_status"]["status"] == "ERROR"
    log = artifacts / "kaggle_data_v2_failure.log"
    failure = "Original official wheel content changed or missing: anthropic-1.4.0-py3-none-any.whl"
    assert failure in log.read_text()
    check = artifacts / "data_v2_input_repair_check.log"
    tests = artifacts / "data_v2_input_repair_tests.log"
    package_check = artifacts / "data_v2_input_repair_package_validation.log"
    assert "All checks passed!" in check.read_text()
    test_result = re.search(r"(\d+) passed(?:, (\d+) skipped)?", tests.read_text())
    assert test_result and "FAILED" not in tests.read_text()
    assert "Kaggle metadata is push-ready" in package_check.read_text()
    value = execution.config()
    preserved = artifacts / "kaggle_outputs/official_wheels-v1/artifacts/official_wheels"
    manifest_path = preserved / "input_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    assert sha(manifest_path) == value["runtime"]["official_wheel_preservation"]["manifest_sha256"]
    assert manifest["files"] == value["runtime"]["original_wheel_sha256"]
    at = datetime.now(UTC)
    report = {
        "at": at.isoformat(),
        "at_jst": at.astimezone(ZoneInfo("Asia/Tokyo")).isoformat(),
        "data": {
            "kernel": state["data"]["metadata"]["id"],
            "version": 2,
            "remote_status": "ERROR",
            "failed_before": "pip install; external input reconstruction; teacher generation",
        },
        "failure": failure,
        "remote_observation": remote,
        "failure_log": str(log),
        "failure_log_sha256": sha(log),
        "diagnosis": {
            "observed": "The configured fixed path did not supply the expected anthropic wheel",
            "limitation": "v2 used one exception for missing files and SHA mismatches; the actual mounted path was not logged",
            "preserved_output": "official_wheels v1 verified all 41 files; its manifest matches the unchanged original SHA map",
        },
        "repair": {
            "input_selection": "Resolve the pinned manifest under Kaggle inputs and verify every wheel before the unchanged parent installer",
            "manifest_sha256": sha(manifest_path),
            "preserved_files": len(manifest["files"]),
            "original_package_hashes_unchanged": True,
            "parent_installer_and_evaluation_unchanged": True,
            "new_diagnostics": "Log configured and resolved directories, verified file count, and distinguish missing files from SHA mismatch",
            "source_sha256": {
                name: sha(EXP / name) for name in (
                    "offline_wheels.py",
                    "exp005_external_rebench_edit_sft_data.py",
                    "exp005_external_rebench_edit_sft_inference.py",
                    "config.yaml",
                    "tests/test_data_startup.py",
                )
            },
        },
        "validation": {
            "check_exp": "passed",
            "test_exp_passed": int(test_result.group(1)),
            "test_exp_skipped": int(test_result.group(2) or 0),
            "package_validation": "passed",
            "logs": [str(check), str(tests), str(package_check)],
            "kaggle_fixed_code_execution": "not yet run",
        },
        "consolidation_jobs_unchanged": True,
        "teacher_examples_generated": False,
        "proposed_retry_version": 3,
        "retry_authorized": False,
        "push_performed": False,
        "recurring_monitor": "PAUSED",
    }
    execution.save(output, report)
    state["data"].update(phase="failed", remote_status="ERROR", failure_evidence=str(output))
    state["phase"] = "awaiting_data_retry_approval"
    execution.save(state_path, state)
    execution.record({
        "execution.jobs.data.2.outcome": "failed",
        "execution.jobs.data.2.failure_evidence": str(output),
        "execution.data_v2_failure_repair_20261020": report,
        "execution.teacher_preparation.data": state["data"],
        "execution.stop_reason": failure,
        "execution.runner.state": "awaiting_data_retry_approval",
    }, status="failed")
    notes_path = EXP / "SESSION_NOTES.md"
    notes = notes_path.read_text()
    current_note = (
        "- data v2は教師生成前の公式wheel確認で失敗した。保存manifestのSHAによる入力特定、"
        "全ファイル照合と原因別ログを追加し、対象実験の検査と次のpackage準備を終えた。"
        "data v3の追加pushはユーザー承認待ち。"
        "[失敗と修復の証拠](artifacts/data_v2_failure_repair_20261020.json)を参照。定期監視はPAUSED。\n"
    )
    notes = re.sub(r"(## 現在の作業\n\n).*?(?=\n## )",
                   lambda match: match.group(1) + current_note, notes, count=1, flags=re.S)
    entry = (
        "### 2026-10-20 data v2の入力確認失敗と参照方法の修復\n\n"
        "- " + at.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%H:%M JST")
        + "、ユーザーの失敗連絡を受け、version指定APIでdata v2のERRORを照合した。"
        "anthropic wheelの確認で停止し、pip実行・課題処理・教師生成には到達していない。\n"
        "- 保存側のofficial_wheels v1では41件のSHAが検証済み。v2のログはファイル欠損と"
        "SHA不一致を同じ例外にしており、実際のmount先も記録されていなかった。"
        "固定パスを前提にした参照を修正し、既知manifest SHAで入力を特定して全wheelを検証する。"
        "親のインストール・評価関数、パッケージ版とSHA、教師・分割条件は変更しない。\n"
        "- 異なるmount先、改変、欠損、検証失敗とNotebook実行コードの一致を検査した。"
        "検査件数と証拠は[失敗・修復記録](artifacts/data_v2_failure_repair_20261020.json)を正とする。"
        "Kaggle上での修正版は未実行。保存用Notebookやdataの追加pushは行っていない。\n\n"
    )
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = re.sub(
        r"^- data v2の課題別環境検証.*$",
        "- 検査済みdata v3を一度再実行する承認を確認する。"
        "[失敗と修復の証拠](artifacts/data_v2_failure_repair_20261020.json)を参照する。",
        notes, count=1, flags=re.M,
    )
    notes_path.write_text(notes)
    readme_path = EXP / "README.md"
    readme_path.write_text(re.sub(
        r"^- 次:.*$",
        "- 次: 入力参照を修正・検査したdata v3の一度の再実行承認を確認する。"
        "定期監視はPAUSED。[実行記録](SESSION_NOTES.md)を参照する。",
        readme_path.read_text(), count=1, flags=re.M,
    ))
    result_path = EXP / "result.md"
    result = result_path.read_text()
    point = (
        "- data v2も教師生成前の公式wheel確認で失敗した。保存済み41ファイルのmanifestを基準に"
        "入力を特定するよう修正し、親のインストール・評価処理と固定SHAを維持した。"
        "修正版のKaggle実行は未実施。"
        "[失敗と修復の証拠](artifacts/data_v2_failure_repair_20261020.json)を参照する。\n"
    )
    result = result.replace("## 実行証拠\n\n", "## 実行証拠\n\n" + point + "\n", 1)
    result = result.replace(
        "data v2の課題別検証と教師生成件数・保存出力を確認する。",
        "検査済みdata v3の一度の再実行承認を確認する。",
        1,
    )
    result_path.write_text(result)
    print(json.dumps({
        "evidence": str(output),
        "version": 2,
        "status": "failed",
        "validation": report["validation"],
        "additional_push": False,
    }, indent=2))
