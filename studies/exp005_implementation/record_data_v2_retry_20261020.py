"""Record the authorized data v2 launch after the one-shot controller exits."""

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


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    path = execution.ARTIFACTS / "data_v2_retry_20261020.json"
    evidence = json.loads(path.read_text())
    state = json.loads((execution.ARTIFACTS / "teacher_preparation_state.json").read_text())
    assert state["phase"] == "teacher_notebook_started"
    assert state["data"]["version"] == 2 and state["data"]["phase"] == "running"
    assert state["jobs"] == evidence["consolidation_jobs"]
    metrics = json.loads((EXP / "metrics.json").read_text())
    active = metrics["evidence"]["execution"]
    assert active["runner"]["state"] == "teacher_started_controller_finished"
    assert max(row["version"] for row in active["jobs"]["data"].values()) == 2
    assert active["jobs"]["data"]["1"]["outcome"] == "failed"
    assert not Path(f"/proc/{active['runner']['process_id']}").exists()
    remote_path = execution.ARTIFACTS / "data_v2_retry_observation_20261020.json"
    observation = json.loads(remote_path.read_text())
    assert observation["observation"]["latest_version"] == 2
    remote_status = observation["observation"]["version_status"]["status"]
    assert remote_status in {"RUNNING", "QUEUED"}, remote_status
    metadata = state["data"]["metadata"]
    receipt = execution.ARTIFACTS / "kaggle_metadata/data-v2/kernel-metadata.json"
    assert not execution.metadata_mismatches(metadata, json.loads(receipt.read_text()))
    input_count = sum(len(metadata[key]) for key in (
        "kernel_sources", "dataset_sources", "model_sources", "competition_sources"
    ))
    assert input_count == 38 and len(set(metadata["kernel_sources"])) == 32
    assert metadata["is_private"] and not metadata["enable_gpu"]
    assert not metadata["enable_internet"] and not metadata["enable_tpu"]
    log = execution.ARTIFACTS / "kaggle_data_v2.log"
    log_text = log.read_text(errors="replace") if log.exists() else ""
    assert "PapermillExecutionError" not in log_text
    assert "Original official wheel content changed or missing:" not in log_text
    log_observation = {
        "path": str(log),
        "bytes": log.stat().st_size if log.exists() else 0,
        "sha256": hashlib.sha256(log.read_bytes()).hexdigest() if log.exists() else None,
        "tail": log_text.splitlines()[-12:],
        "teacher_examples_confirmed": False,
    }
    started = active["jobs"]["data"]["2"]["at"]
    local_start = datetime.fromisoformat(started).astimezone(ZoneInfo("Asia/Tokyo"))
    evidence.update({
        "checked_at": datetime.now(UTC).isoformat(),
        "data_repush_performed": True,
        "data_started_at": started,
        "data_started_at_jst": local_start.isoformat(),
        "data": state["data"],
        "input_count": input_count,
        "remote_metadata_receipt": str(receipt),
        "remote_observation": observation,
        "remote_status": remote_status,
        "log_observation": log_observation,
        "controller": active["runner"],
        "controller_exited_normally": True,
        "consolidation_jobs_unchanged": True,
        "recurring_monitor": "PAUSED",
    })
    execution.save(path, evidence)
    execution.record({
        "execution.data_v2_retry_20261020": {
            "evidence": str(path),
            "authorized_at": evidence["authorized_at"],
            "data_started_at": started,
            "kernel": metadata["id"],
            "version": 2,
            "input_count": input_count,
            "remote_status": remote_status,
            "remote_metadata_verified": True,
            "log": str(log),
            "teacher_examples_confirmed": False,
            "recurring_monitor": "PAUSED",
        },
        "execution.teacher_preparation.validation.data_startup_repair":
            json.loads((execution.ARTIFACTS / "data_startup_repair_20261020.json").read_text())["validation"],
        "execution.stop_reason": None,
    }, status="running")

    notes_path = EXP / "SESSION_NOTES.md"
    notes = notes_path.read_text()
    current = (
        "- ユーザー承認に従い、修復済みdata v2を一度再実行した。Kaggleのversion・入力設定を照合済み。"
        "最新の処理ログと教師例の生成状況は"
        "[再実行証拠](artifacts/data_v2_retry_20261020.json)とmetricsを参照する。"
        "起動用のローカル処理は正常終了し、定期監視はPAUSED。\n"
    )
    notes = re.sub(r"(## 現在の作業\n\n).*?(?=\n## )",
                   lambda match: match.group(1) + current, notes, count=1, flags=re.S)
    entry = (
        "### 2026-10-20 教師データ生成data v2の承認済み再実行\n\n"
        "- ユーザーの「再実行してください」により、修復済みdata v2を一度だけ実行する承認を記録した。\n"
        f"- {local_start:%H:%M:%S} JSTにv2のpush受付を確認。固定依存パッケージの保存出力と"
        "統合31本を接続し、private・CPU・internet無効、全入力38件のremote metadataを照合した。\n"
        "- 保存済み31本の検証を再確認し、そのstateとv1の失敗履歴を保持した。"
        "起動用のローカル処理は正常終了し、定期監視はPAUSEDを維持する。\n"
        "- version指定の状態照会と起動ログは"
        "[再実行証拠](artifacts/data_v2_retry_20261020.json)を参照する。"
        "RUNNING表示だけでは課題処理や教師生成の進捗を確認したとは扱わない。\n\n"
    )
    assert "### 2026-10-20 教師データ生成data v2の承認済み再実行" not in notes
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = re.sub(
        r"^- 固定版公式wheelのKaggle上での復元・保存検証後、data v2.*$",
        "- data v2の課題別環境検証と教師生成のログ・出力を確認する。"
        "[再実行証拠](artifacts/data_v2_retry_20261020.json)と"
        "[継続処理の状態](artifacts/teacher_preparation_state.json)を参照する。"
        "同じ対象の追加retryは別途ユーザー承認が必要。",
        notes, count=1, flags=re.M,
    )
    notes_path.write_text(notes)
    readme_path = EXP / "README.md"
    readme = re.sub(
        r"^- 次:.*$",
        "- 次: data v2の課題別検証と教師生成件数・保存出力を確認する。定期監視はPAUSED。"
        "[実行記録](SESSION_NOTES.md)を参照する。",
        readme_path.read_text(), count=1, flags=re.M,
    )
    readme_path.write_text(readme)
    result_path = EXP / "result.md"
    result = result_path.read_text().replace(
        "詳細は[失敗証拠](artifacts/data_v1_failure_20261020.json)と[実行記録](SESSION_NOTES.md)。",
        "詳細は[失敗証拠](artifacts/data_v1_failure_20261020.json)と[実行記録](SESSION_NOTES.md)。"
        "固定版パッケージをKaggle上で復元・保存検証後、ユーザー承認によりdata v2を一度再実行した。"
        "最新状況は[再実行証拠](artifacts/data_v2_retry_20261020.json)を参照する。",
        1,
    ).replace(
        "固定版パッケージの復元と保存検証を確認して教師生成の再実行承認を得る。",
        "data v2の課題別検証と教師生成件数・保存出力を確認する。",
        1,
    )
    result_path.write_text(result)
    print(json.dumps({
        "evidence": str(path),
        "started_at_jst": evidence["data_started_at_jst"],
        "remote_status": remote_status,
        "input_count": input_count,
        "log_bytes": log_observation["bytes"],
    }, indent=2))
