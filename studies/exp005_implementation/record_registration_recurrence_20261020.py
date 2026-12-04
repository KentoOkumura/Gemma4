"""Record the repeated registration failure without restarting any process."""

import json
import re
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/exp005_external_rebench_edit_sft"
ARTIFACTS = EXPERIMENT / "artifacts"


def main():
    observation_path = ARTIFACTS / "monitor_observation_20261019T1649.json"
    observation = json.loads(observation_path.read_text())
    recovery_path = ARTIFACTS / "dataset_registration_recovery_20261020.json"
    recovery = json.loads(recovery_path.read_text())
    assert recovery["restart_attempts"] == 1
    assert observation["processes"][0].get("exists") is False
    assert not observation["lock_owners"]
    assert observation["execution_state"]["stage"] == "execution_stopped"
    assert "Expecting value: line 1 column 1" in observation["execution_state"]["error"]
    assert observation["saved_processed_issues"] == 5219
    assert all(
        worker["phase"] == "finished"
        and worker["manifest_sha256"] == worker["preservation_receipt"]["manifest_sha256"]
        for worker in observation["workers"].values()
    )
    observation.update(
        remote_dataset_list=Path("/tmp/exp005-wheels-list-20261019T1649.txt").read_text().strip(),
        remote_dataset_status=Path("/tmp/exp005-wheels-status-20261019T1649.txt").read_text().strip(),
        same_registration_failure_recurred=True,
        restarted_this_check=False,
        next_action="Investigate the Dataset registration response; no additional retry without new user approval.",
    )
    observation_path.write_text(json.dumps(observation, ensure_ascii=False, indent=2) + "\n")
    recurrence = {
        "observed_at_utc": datetime.now(UTC).isoformat(),
        "failed_at_utc": observation["execution_state"]["at"],
        "process_id": observation["runner"]["process_id"],
        "process_exited": True,
        "os_lock_held": False,
        "error": "Dataset create response JSON parsing failed again: Expecting value: line 1 column 1 (char 0)",
        "failure_recorded_successfully": True,
        "dataset_registration_confirmed": False,
        "dataset_receipt_present": False,
        "owner_dataset_list": observation["remote_dataset_list"],
        "remote_status_query": observation["remote_dataset_status"],
        "restart_attempts": 1,
        "additional_restart_performed": False,
        "new_approval_required_for_retry": True,
        "saved_processed_issues": 5219,
        "all_current_manifest_receipts_match": True,
        "evidence": "artifacts/monitor_observation_20261019T1649.json",
    }
    recovery["recurrence"] = recurrence
    recovery["next_action"] = observation["next_action"]
    recovery_path.write_text(json.dumps(recovery, ensure_ascii=False, indent=2) + "\n")
    evidence = {
        "execution.recovery_events.dataset_registration_20261020": recovery,
        "execution.monitor_observations.20261019T1649": recurrence,
        "execution.progress_notifications.dataset_registration_repeated_failure": recurrence,
    }
    arguments = []
    for key, value in evidence.items():
        arguments.extend(["--evidence", key + "=" + json.dumps(value, ensure_ascii=False)])
    subprocess.run(
        ["make", "record-exp", "EXP=exp005_external_rebench_edit_sft", "EXTRA_ARGS=" + shlex.join(arguments)],
        cwd=ROOT,
        check=True,
    )
    current = (
        "Dataset登録が同じ応答JSONエラーで再停止した。保存済み出力を保持し、"
        "原因調査と再実行のユーザー判断を待つ。同じ原因での自動再起動は行わない。"
    )
    notes = EXPERIMENT / "SESSION_NOTES.md"
    text = re.sub(
        r"## 現在の作業\n.*?(?=\n## )",
        "## 現在の作業\n\n- " + current + "\n",
        notes.read_text(),
        count=1,
        flags=re.S,
    )
    entry = (
        "2026-10-20 02:08 JST再停止: 一度再開したPID10001のDataset登録も、"
        "`Expecting value: line 1 column 1 (char 0)`で終了した。PID終了とOSロック解放を確認。"
        "今回は停止理由をmetricsへ正常に保存でき、引数上限の二次エラーは再発していない。"
        "所有Dataset一覧は対象なし、状態照会は403、登録受付receiptもないため登録成功は未確認。"
        "追加の再起動・Notebook pushは行っていない。全5workerの最新版はCOMPLETEで、"
        "保存manifestとreceiptのSHAが一致し、引き継ぎ805件を一度含めた5,219件を保持している。"
        "次はKaggleのDataset登録応答の原因調査と、原因解消後の再実行に対するユーザー判断。"
        "[再停止の証拠](artifacts/monitor_observation_20261019T1649.json)とmetricsの"
        "`execution.monitor_observations.20261019T1649`を参照する。"
    )
    if entry not in text:
        text = text.replace("## 次のアクション\n", "## 次のアクション\n\n" + entry + "\n", 1)
    notes.write_text(text)
    readme = EXPERIMENT / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$",
        "- 次: " + current + "[実行記録](SESSION_NOTES.md#次のアクション)を参照する。",
        readme.read_text(),
        count=1,
        flags=re.M,
    ))
    print(json.dumps(recurrence, ensure_ascii=False))


if __name__ == "__main__":
    main()
