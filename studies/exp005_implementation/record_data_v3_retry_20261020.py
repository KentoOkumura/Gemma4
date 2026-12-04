"""Record the one-shot data v3 launch and the observed remote startup evidence."""

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    path = execution.ARTIFACTS / "data_v3_retry_20261020.json"
    evidence = json.loads(path.read_text())
    state = json.loads((execution.ARTIFACTS / "teacher_preparation_state.json").read_text())
    assert state["phase"] == "teacher_notebook_started"
    assert state["data"]["version"] == 3 and state["data"]["phase"] == "running"
    assert state["jobs"] == evidence["consolidation_jobs"]
    metrics = json.loads((EXP / "metrics.json").read_text())
    active = metrics["evidence"]["execution"]
    assert active["runner"]["state"] == "teacher_started_controller_finished"
    assert max(row["version"] for row in active["jobs"]["data"].values()) == 3
    assert active["jobs"]["data"]["1"]["outcome"] == "failed"
    assert active["jobs"]["data"]["2"]["outcome"] == "failed"
    assert not Path(f"/proc/{active['runner']['process_id']}").exists()
    observation = json.loads(
        (execution.ARTIFACTS / "data_v3_retry_observation_20261020.json").read_text()
    )
    assert observation["observation"]["latest_version"] == 3
    remote_status = observation["observation"]["version_status"]["status"]
    assert remote_status in {"RUNNING", "QUEUED"}, remote_status
    metadata = state["data"]["metadata"]
    receipt = execution.ARTIFACTS / "kaggle_metadata/data-v3/kernel-metadata.json"
    assert not execution.metadata_mismatches(metadata, json.loads(receipt.read_text()))
    input_count = sum(
        len(metadata[key])
        for key in ("kernel_sources", "dataset_sources", "model_sources", "competition_sources")
    )
    assert input_count == 38 and len(set(metadata["kernel_sources"])) == 32
    assert metadata["is_private"] and not metadata["enable_gpu"]
    assert not metadata["enable_internet"] and not metadata["enable_tpu"]
    log = observation["log_observation"]
    log_text = Path(log["path"]).read_text(errors="replace")
    assert "PapermillExecutionError" not in log_text
    wheel_events = []
    for line in log_text.splitlines():
        if '"stage": "official_wheels_verified"' in line:
            wheel_events.append(json.loads(line[line.index("{"):]))
    wheels_verified = any(
        row.get("verified_files") == 41
        and row.get("manifest_sha256") == evidence["preserved_manifest_sha256"]
        for row in wheel_events
    )
    started = active["jobs"]["data"]["3"]["at"]
    local_start = datetime.fromisoformat(started).astimezone(ZoneInfo("Asia/Tokyo"))
    evidence.update({
        "checked_at": observation["at"],
        "data_repush_performed": True,
        "data_started_at": started,
        "data_started_at_jst": local_start.isoformat(),
        "data": state["data"],
        "input_count": input_count,
        "remote_metadata_receipt": str(receipt),
        "remote_observation": observation,
        "remote_status": remote_status,
        "log_observation": log,
        "official_wheels_verified_in_v3_log": wheels_verified,
        "teacher_examples_confirmed": False,
        "controller": active["runner"],
        "controller_exited_normally": True,
        "consolidation_jobs_unchanged": True,
        "recurring_monitor": "PAUSED",
    })
    execution.save(path, evidence)
    execution.record({
        "execution.data_v3_retry_20261020": {
            "evidence": str(path),
            "authorized_at": evidence["authorized_at"],
            "data_started_at": started,
            "kernel": metadata["id"],
            "version": 3,
            "remote_status": remote_status,
            "checked_at": observation["at"],
            "official_wheels_verified_in_v3_log": wheels_verified,
            "teacher_examples_confirmed": False,
            "controller_exited_normally": True,
            "recurring_monitor": "PAUSED",
        },
    })
    if wheels_verified:
        status_description = "固定wheelの全ファイル検証ログを確認し、教師生成件数はまだ未確認。"
    elif '"stage": "locating_official_wheels"' in log_text:
        status_description = "修正版の起動・入力検索ログを確認したが、全ファイル検証と教師生成件数はまだ未確認。"
    else:
        status_description = "Kaggleの受付とRUNNING表示を確認したが、課題処理・教師生成の進捗はまだ未確認。"
    current = (
        "- ユーザー承認により修正版data v3を一度再実行した。"
        + status_description
        + "起動用のローカル処理は正常終了し、定期監視はPAUSED。"
        "[再実行証拠](artifacts/data_v3_retry_20261020.json)を参照する。"
    )
    notes_path = EXP / "SESSION_NOTES.md"
    notes = re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )",
        lambda match: match.group(1) + current + "\n",
        notes_path.read_text(),
        count=1,
        flags=re.S,
    )
    entry = (
        "### 2026-10-20 教師生成data v3の承認済み再実行\n\n"
        f"- {local_start:%H:%M:%S} JST、ユーザーの「再実行してください」に従い、"
        "修正版をv3として一度pushした。旧v2のERRORと検査済みソースSHAを照合後に実行した。\n"
        "- 保存済み31本のstateとv1・v2の失敗履歴を保持。private CPU・internet無効・全38入力の"
        "remote metadataを照合した。起動用コントローラは正常終了し、定期監視は再開していない。\n"
        f"- {status_description}追加retryは別途ユーザー承認が必要。"
        "詳細は[再実行証拠](artifacts/data_v3_retry_20261020.json)を参照する。\n\n"
    )
    assert "### 2026-10-20 教師生成data v3の承認済み再実行" not in notes
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = notes.replace(
        "- 検査済みdata v3を一度再実行する承認を確認する。"
        "[失敗と修復の証拠](artifacts/data_v2_failure_repair_20261020.json)を参照する。",
        "- data v3の課題別検証と教師生成件数・保存出力を確認する。"
        "[再実行証拠](artifacts/data_v3_retry_20261020.json)を参照する。",
        1,
    )
    notes_path.write_text(notes)
    readme_path = EXP / "README.md"
    readme_path.write_text(re.sub(
        r"^- 次:.*$",
        "- 次: data v3の課題別検証と教師生成件数・保存出力を確認する。定期監視はPAUSED。"
        "[実行記録](SESSION_NOTES.md)を参照する。",
        readme_path.read_text(), count=1, flags=re.M,
    ))
    result_path = EXP / "result.md"
    result_path.write_text(
        result_path.read_text().replace(
            "修正版のKaggle実行は未実施。",
            "ユーザー承認により修正版data v3を一度再実行した。"
            + status_description
            + "最新状態は[再実行証拠](artifacts/data_v3_retry_20261020.json)を参照する。",
            1,
        ).replace(
            "検査済みdata v3の一度の再実行承認を確認する。",
            "data v3の課題別検証と教師生成件数・保存出力を確認する。",
            1,
        )
    )
    print(json.dumps({
        "evidence": str(path),
        "started_at_jst": evidence["data_started_at_jst"],
        "remote_status": remote_status,
        "input_count": input_count,
        "log_bytes": log["bytes"],
        "official_wheels_verified_in_v3_log": wheels_verified,
    }, indent=2))
