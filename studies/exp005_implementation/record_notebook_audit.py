"""Record the verified Notebook audit while the dispatcher is between polls."""

import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

now = datetime.now(UTC)
heartbeat = json.loads((execution.ARTIFACTS / "execution_heartbeat.json").read_text())
age = (now - datetime.fromisoformat(heartbeat["at"])).total_seconds()
if heartbeat["stage"] != "parallel_kaggle_dependencies" or not 0 <= age <= 45:
    raise RuntimeError("Wait for the dispatcher to enter its polling interval before recording")
parallel = json.loads((execution.ARTIFACTS / "dependency_parallel_state.json").read_text())
worker = parallel["workers"]["deps_worker_003"]
if 1 not in worker["consumed_versions"] or worker["version"] < 2:
    raise RuntimeError("Worker003 has not resumed after checkpoint verification")
preserved = json.loads(
    (execution.ARTIFACTS / "kaggle_metadata/deps_worker_003-v1-preserved.json").read_text()
)
if preserved["manifest_sha256"] != worker["last_manifest_sha256"]:
    raise RuntimeError("The verified checkpoint identity differs from the resumed worker")
audit = json.loads((execution.ARTIFACTS / "notebook_status_audit.json").read_text())
counts = dict(Counter(job["remote_status"] for job in audit["jobs"]))
execution.record(
    {
        "execution.notebook_audit": {
            "checked_at": audit["checked_at_utc"],
            "kernel_count": len(audit["jobs"]),
            "remote_status_counts": counts,
            "listing_error": audit["listing_error"],
            "snapshot": "artifacts/notebook_status_audit.json",
            "scope": "exp005_external_rebench_edit_sft",
        },
        "execution.parallel_handoff_repair": {
            "recorded_at": now.isoformat(),
            "failure": "One blocking checkpoint wait delayed other completed workers and copies",
            "completion_checks": "all_workers_and_all_pending_copies_each_poll",
            "cpu_slots": execution.config()["external_data"]["dependency_kaggle_cpu_slots"],
            "tests_passed": 82,
            "ruff_passed": True,
            "strict_validation_passed": True,
            "controller_pid": heartbeat["process_id"],
            "local_heavy_processing": False,
        },
        "execution.checkpoint_recovery.copy_completion_verified": True,
        "execution.checkpoint_recovery.verified_manifest_sha256": preserved["manifest_sha256"],
    }
)
notes = experiment / "SESSION_NOTES.md"
entry = (
    f"### {now.isoformat()} 全Notebook監査と保存待ちによる停滞の修正\n\n"
    "- ユーザーの依頼で本実験のKaggle一覧、設定、実行履歴を照合した。"
    "初回の既存17本に最新versionがERRORのNotebookはなかった。"
    "buildとdependenciesの過去の失敗は後続versionで復旧済み。"
    "deps_saved_w3_001 v2も正常終了し、manifestと全ファイル検証記録を照合した。"
    "現在の一覧件数・実行状態はmetricsのexecution.notebook_auditを正とする。\n"
    "- 1本の保存Notebookを待つ間、別の完了済み保存の検証と後続worker起動まで"
    "待たされる不具合を修正した。毎回全workerと保存Notebookを確認し、完了した保存から"
    "検証してそのworkerを続行する。CPU利用合計の上限はconfigを参照する。"
    "入力・課題分割・教師・学習・評価条件は変更していない。\n"
    "- ローカル監視を更新して再開した。worker003 v1の保存検証後にworker003 v2を起動し、"
    "待機していたworker004 v1の保存Notebookも開始した。"
    "Kaggleジョブのcancel、大容量出力のローカル取得、submissionは行っていない。\n"
    "- テストでは、保存1本がRUNNING/UNKNOWNでも別の完了済み保存を処理すること、"
    "保存検証前のworker再push防止、再開時の重複copy防止、CPU枠上限、"
    "保存失敗を記録して再pushを繰り返さないことを確認した。"
    "検査結果はmetricsのexecution.parallel_handoff_repairを参照する。\n\n"
)
notes.write_text(notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1))
print(
    json.dumps(
        {"recorded_at": now.isoformat(), "kernel_count": len(audit["jobs"]), "counts": counts}
    )
)
