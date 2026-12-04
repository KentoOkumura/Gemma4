"""Record the input-limit repair from local execution evidence."""

import importlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
execution = importlib.import_module("run_execution")
inputs = importlib.import_module("worker_inputs")
artifacts = execution.ARTIFACTS
state = json.loads((artifacts / "dependency_parallel_state.json").read_text())
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())
versions = {kind: row["version"] for kind, row in state["workers"].items()}
assert versions == {
    "deps_worker_001": 10,
    "deps_worker_006": 6,
    "deps_worker_003": 12,
    "deps_worker_004": 13,
    "deps_worker_005": 7,
}
assert all(row["phase"] == "running" for row in state["workers"].values())
value = execution.config()
workers = {}
for kind, worker in state["workers"].items():
    plan = inputs.build_worker_input_plan(value, kind, worker, artifacts / "kaggle_metadata")
    workers[kind] = {
        "version": worker["version"],
        "saved_processed_issues": worker["processed_issues"],
        "verified_receipts": plan["verified_receipt_count"],
        "active_input_count": sum(
            len(worker["metadata"].get(name) or [])
            for name in (
                "kernel_sources",
                "dataset_sources",
                "model_sources",
                "competition_sources",
            )
        ),
        "scoped_input_plan_applied": kind
        in {"deps_worker_003", "deps_worker_005", "deps_worker_006"},
    }
report = {
    "recorded_at_utc": datetime.now(UTC).isoformat(),
    "cause": "Kaggle SaveKernel rejected 51 data sources; maximum 50",
    "diagnosis": "artifacts/worker005_push_diagnosis_20261018.json",
    "repair": "Attach all verified incremental outputs for the same worker partition only",
    "validation": {
        "tests_passed": 111,
        "ruff": "passed",
        "experiment_validator": "passed",
        "worker_notebook_roundtrip": "passed",
    },
    "workers": workers,
    "saved_processed_issues": state.get("inherited_processed_issues", 0)
    + sum(row["processed_issues"] for row in state["workers"].values()),
    "inherited_processed_issues": state.get("inherited_processed_issues", 0),
    "controller_pid": heartbeat["process_id"],
    "remaining_work": "Consolidate or partition downstream all-task inputs before data/inference; "
    "global catalog intentionally retained and input limit guarded before push",
}
execution.save(artifacts / "worker_input_limit_repair_20261018.json", report)
execution.record(
    {
        "execution.worker_input_limit_repair_20261018": report,
        "execution.stop_reason": None,
        "execution.runner.state": "running",
        "execution.runner.process_id": heartbeat["process_id"],
    },
    status="running",
)
notes = experiment / "SESSION_NOTES.md"
entry = """### 2026-10-18 13:05 JST 入力数制限の修正と継続

- 保存用w5_006 v2は検証済みだったが、worker005の次versionがSaveKernelの400で拒否され、
  12:40 JSTに制御プロセスが停止。1回の診断でAPI本文
  「May not specify more than 50 data sources: 51」を取得し、同じ要求の反復を止めた。
- workerへ全保存出力を接続していた処理を修正。同じ分割条件の全増分だけを選び、
  manifest SHA・元入力・準備実装・課題別receiptの重複/欠落・累積件数を検査する。
  全体の保存先一覧と既存の準備実装fingerprintは保持する。
  入力上限はcompetition等を合算してpush前に検査する。
- 対象111テスト、Ruff、実験validator、変更した5本のNotebook往復変換を通過。
  保存済みreceiptの件数一致を全5範囲で確認した。完成済み保存出力を消費し、
  worker005 v7、006 v6、003 v12を開始。worker001 v10と004 v13は継続し、再push/cancelしていない。
- 保存再実行w1_009、w3_011、w5_006、w6_005はすべて検証済み。
  具体的な件数・version・入力数・PIDはmetricsの
  `evidence.execution.worker_input_limit_repair_20261018`と
  `artifacts/worker_input_limit_repair_20261018.json`を参照。起動受付と実処理の進捗は区別して監視する。
- 後続のdata/inferenceは全保存出力を参照するため、入力上限内に統合する方法の検証が残る。
  今回の修正でこの後続工程まで解決済みとはしない。過去version直接接続への切替は未実施。

"""
text = notes.read_text()
if "### 2026-10-18 13:05 JST 入力数制限の修正と継続" not in text:
    notes.write_text(text.replace("## 次のアクション", entry + "## 次のアクション", 1))
print(json.dumps(report, ensure_ascii=False, indent=2))
