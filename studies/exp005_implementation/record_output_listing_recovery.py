"""Record the first recovery from output-listing rate limiting under the execution lock."""

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    destination = execution.ARTIFACTS / "output_listing_recovery_20261020.json"
    assert not destination.exists(), "Recovery already recorded; do not repeat a restart"
    metrics = json.loads((experiment / "metrics.json").read_text())
    current = metrics["evidence"]["execution"]
    old_pid = current["runner"]["process_id"]
    assert not Path(f"/proc/{old_pid}").exists()
    assert current["runner"]["state"] == "stopped"
    events = [
        json.loads(line)
        for line in (execution.ARTIFACTS / "execution_events.jsonl").read_text().splitlines()
    ]
    matching = [
        row for row in events
        if row["stage"] == "execution_stopped"
        and "429" in row.get("error", "")
        and "ListKernelSessionOutput" in row.get("error", "")
    ]
    assert len(matching) == 1
    remote_path = execution.ARTIFACTS / "teacher_rate_limit_remote_20261020.json"
    remote_report = json.loads(remote_path.read_text())
    remote = remote_report["observations"]
    observed_jst = datetime.fromisoformat(remote_report["checked_at_utc"]).astimezone(
        ZoneInfo("Asia/Tokyo")
    ).strftime("%H:%M:%S")
    assert len(remote) == 4
    assert all(row["version_status"]["status"] == "COMPLETE" for row in remote)
    assert all(row["matches_latest_version"] and row["version"] == 1 for row in remote)
    state = json.loads((execution.ARTIFACTS / "teacher_preparation_state.json").read_text())
    source_names = ["kaggle_outputs.py", "run_teacher_preparation.py"]
    evidence = {
        "at": datetime.now(UTC).isoformat(),
        "stopped_event": matching[0],
        "prior_same_cause_stop_count": len(matching),
        "old_process_id": old_pid,
        "old_process_absent": True,
        "execution_lock_acquired": True,
        "verified_groups_before_resume": sum(j["phase"] == "verified" for j in state["jobs"].values()),
        "remote_complete_unverified": [
            {"kind": row["kind"], "version": row["version"]} for row in remote
        ],
        "remote_observation": str(remote_path),
        "listing_policy": execution.config()["runtime"]["kaggle_output_listing"],
        "fix": "Throttle each output-list page; honor Retry-After; bounded exponential retries on the same page; pin output version",
        "source_sha256": {
            name: hashlib.sha256((experiment / name).read_bytes()).hexdigest()
            for name in source_names
        },
        "validation": {"check_exp": "passed", "targeted_tests_passed": 19, "tests_deselected": 123},
        "restart": "One authorized controller resume; reuse current versions without repush",
        "recurring_monitor": "PAUSED",
    }
    execution.save(destination, evidence)
    execution.record({
        "execution.recovery_events.output_listing_429_20261020": evidence,
        "execution.stop_reason": None,
    })
    notes_path = experiment / "SESSION_NOTES.md"
    notes = notes_path.read_text()
    current_text = (
        "- 出力一覧APIの429で停止した継続処理を修正済み。保存済みの現versionを検証して"
        "教師データ生成への継続を再開する。正本はmetricsのexecution.recovery_events."
        "output_listing_429_20261020と[修復証拠](artifacts/output_listing_recovery_20261020.json)。"
        "定期監視はPAUSED。\n"
    )
    notes = re.sub(r"(## 現在の作業\n\n).*?(?=\n## )", r"\g<1>" + current_text,
                   notes, count=1, flags=re.S)
    entry = (
        "### 2026-10-20 出力一覧APIの要求過多による停止と修正\n\n"
        "- 09:32:54 JST、継続処理がListKernelSessionOutputのHTTP 429で終了した。"
        "停止時の保存検証は8/31本。旧PIDの消滅とOSロック解放を確認した。\n"
        f"- {observed_jst} JSTのversion指定APIで007・010・011・012 v1はいずれもCOMPLETE、"
        "公開出力ありと確認した。Kaggle上のコピー処理は終了しており、ローカルの保存確認と"
        "次の起動が止まっていた。既存versionを再pushしない。\n"
        "- 出力一覧ページを連続要求していた箇所へ呼出間隔と上限付き再試行を追加した。"
        "Retry-Afterがあればその時間を守り、同じページを再照会する。認証エラーは再試行せず、"
        "継続する429も上限後は停止する。取得対象はmanifestとverificationだけで、"
        "大きなwheel本体は取得しない。出力のversionも固定した。\n"
        "- check-expと対象test-expの19件が通過（123件は対象外）。同じ原因での停止履歴は"
        "今回の1件のみ。既存の再開承認に従い継続処理を一度再開する。定期監視はPAUSEDを維持。\n"
        "- 正本: [修復証拠](artifacts/output_listing_recovery_20261020.json)、"
        "[停止後のKaggle照会](artifacts/teacher_rate_limit_remote_20261020.json)、metrics。\n\n"
    )
    notes_path.write_text(notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1))
    readme_path = experiment / "README.md"
    readme = readme_path.read_text()
    readme_path.write_text(re.sub(
        r"^- 次:.*$", "- 次: 出力一覧APIの制限対策後に保存検証と教師生成への継続を再開する。"
        "[実行記録](SESSION_NOTES.md)を参照する。", readme, count=1, flags=re.M
    ))
print(destination)
