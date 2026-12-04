"""Record the open-log-stream fix and the resumed Kaggle dependency run."""

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
from run_execution import record  # noqa: E402

metrics = json.loads((EXP / "metrics.json").read_text())
execution = metrics["evidence"]["execution"]
assert execution["dependency_preparation"]["consumed_versions"] == [4]
assert execution["jobs"]["deps_saved_004"]["1"]["verification"]["verified_files"] == 6714
assert execution["jobs"]["dependencies"]["5"]["metadata"]["enable_gpu"] is False
record({
    "implementation_validation.pytest_passed": 67,
    "execution.validation.test_count": 67,
    "execution.log_monitor_repair": {
        "reason": "Kaggle completed while the SSE reader remained open",
        "terminal_state_check_during_open_stream": True,
        "simulated_open_stream_tests_passed": True,
        "checkpoint_verification": "artifacts/kaggle_metadata/deps_saved_004-v1-verification.json",
        "continuation_version": 5,
    },
})
when = datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d %H:%M JST")
entry = f"""### {when} 保存完了確認と依存準備の継続

- dependencies v4とdeps_saved_004 v1はKaggle APIでCOMPLETEだった。一方、ローカル監視のログ取得プロセスは接続を保持し、後続への引き継ぎへ進んでいなかった。監視プロセスの存在とheartbeat更新だけでKaggleの計算中と判断しない。
- 保存先からmanifestと検証結果のみを取得し、元manifestのSHA、Kaggle上で検証した全ファイル数を照合した。生成物本体のローカル取得は行っていない。確認値はmetricsの`execution.jobs.deps_saved_004.1.verification`を参照する。
- ログ接続中もconfigの間隔でKaggle終了状態を補助確認するよう修正した。UNKNOWN/RUNNINGでは待機を継続し、COMPLETE/ERRORで所有するログ取得プロセスだけを終了するテストを追加した。対象テスト、Ruff、strict実験validatorを通過した。
- ローカル監視を再起動し、保存済みpartを消費済みとして記録した。確認済み出力を接続したdependencies v5のpushとpullを確認した。GPU/TPUは無効で、計算はKaggle CPU上で行う。最新の進行は実行記録とmetricsを参照する。

"""
notes = EXP / "SESSION_NOTES.md"
notes.write_text(notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1))
result = EXP / "result.md"
line = "- 2026-10-17に保存用Notebookの正常終了と全ファイル検証結果を確認した。終了済みKaggle実行へのログ接続が残っていた監視処理を修正し、確認済み出力を接続してdependencies v5を開始した。準備済み件数と実行証拠はmetricsを参照する。\n"
result.write_text(result.read_text().replace("- 教師生成、GPU学習、課題全体の比較は未実行。", line + "- 教師生成、GPU学習、課題全体の比較は未実行。", 1))
print("Recorded completed checkpoint verification and dependency v5 continuation.")
