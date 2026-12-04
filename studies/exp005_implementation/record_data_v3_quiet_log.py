"""Record bounded progress observations without declaring the remote computation stopped."""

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
    path = execution.ARTIFACTS / "data_v3_quiet_log_diagnosis_20261020.json"
    report = json.loads(path.read_text())
    times = json.loads((execution.ARTIFACTS / "data_v3_log_times_20261020.json").read_text())
    plan = json.loads((execution.ARTIFACTS / "dependency_consolidation_plan.json").read_text())
    report["log_event_evidence"] = str(
        execution.ARTIFACTS / "data_v3_log_times_20261020.json"
    )
    report["last_log_event_time_seconds"] = times["last_events"][-1]["time"]
    report["source_parts_bytes"] = sum(part["output_bytes"] for part in plan["source_parts"])
    report["source_parts_file_entries"] = sum(part["file_count"] for part in plan["source_parts"])
    report["collector_note"] = (
        "make Terminated and the separate event-capture timeout are local bounded reads; "
        "they do not indicate Kaggle job termination"
    )
    report["recorded_at"] = datetime.now(UTC).isoformat()
    execution.save(path, report)
    execution.record({
        "execution.data_v3_progress_20261020T0729": {
            "evidence": str(path),
            "checked_at": report["checked_at"],
            "version": 3,
            "remote_status": report["remote"]["version_status"]["status"],
            "pip_installation_completed": True,
            "progress_attention_required": True,
            "compute_stopped_confirmed": False,
            "teacher_examples_confirmed": False,
            "recurring_monitor": "PAUSED",
        },
    })
    current = (
        "- data v3はRUNNING。固定wheel 41件のSHA検証とpipインストール完了を確認したが、"
        "その後の課題処理・教師件数は未確認。入力の復元・全依存ファイル検証には途中ログがなく、"
        "停止とも正常進行とも断定しない。起動用ローカル処理は正常終了、定期監視はPAUSED。"
        "[ログ調査](artifacts/data_v3_quiet_log_diagnosis_20261020.json)を参照する。"
    )
    notes_path = EXP / "SESSION_NOTES.md"
    notes = re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )",
        lambda match: match.group(1) + current + "\n",
        notes_path.read_text(),
        count=1,
        flags=re.S,
    )
    checked = datetime.fromisoformat(report["checked_at"]).astimezone(ZoneInfo("Asia/Tokyo"))
    entry = (
        "### 2026-10-20 data v3の無出力区間の確認\n\n"
        f"- {checked:%H:%M} JST、ユーザーのログ停止の問い合わせを受けてversion指定APIで"
        "最新v3のRUNNINGと公開出力なしを確認。前回ログからpipのインストール完了行が追加されている。"
        "エラー・分割件数・教師件数の出力はない。\n"
        "- 追加取得したイベントもセッション開始から約237秒のpip完了行が末尾。"
        "コード上、その後の入力復元・全依存ファイルSHA検証には途中ログがないため、"
        "現在の実計算進捗は未確認と記録する。RUNNINGや再取得を進捗の根拠にしない。\n"
        "- 起動用controllerは正常終了し、PID・子プロセス・OSロックなし。"
        "ローカルの50秒・35秒のログ取得終了はKaggleジョブの停止ではない。"
        "cancel、追加push、定期監視の再開は行っていない。\n"
        "- 正本: [ログ調査](artifacts/data_v3_quiet_log_diagnosis_20261020.json)。\n\n"
    )
    assert "### 2026-10-20 data v3の無出力区間の確認" not in notes
    notes_path.write_text(notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1))
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$",
        "- 次: data v3の入力検証後の進捗と教師生成件数を確認する。現在はpip完了後の進捗未確認、"
        "定期監視はPAUSED。[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(), count=1, flags=re.M,
    ))
    result = EXP / "result.md"
    result.write_text(result.read_text().replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n- data v3は固定wheelの検証とインストール完了まで確認した。"
        "その後の途中ログと公開出力がなく、教師生成の進捗は未確認。RUNNING表示から"
        "正常進行や停止を確定しない。[ログ調査](artifacts/data_v3_quiet_log_diagnosis_20261020.json)を参照する。\n\n",
        1,
    ))
    print(json.dumps({
        "evidence": str(path),
        "remote_status": report["remote"]["version_status"]["status"],
        "source_parts_bytes": report["source_parts_bytes"],
        "last_log_event_time_seconds": report["last_log_event_time_seconds"],
        "progress_attention_required": True,
    }, indent=2))
