"""Record the tested Kaggle dependency partition implementation and migration."""

import re
import sys
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

now = datetime.now(UTC).isoformat()
settings = execution.config()
execution.record({
    "execution.dependency_parallel_setup": {
        "at": now,
        "workers": settings["external_data"]["dependency_parallel_workers"],
        "partitions": settings["external_data"]["dependency_partitions"],
        "checkpoint_copy_slots": 1,
        "migration": "preserve_running_legacy_part_before_dispatch",
        "local_dependency_execution": False,
        "tests_passed": 73,
        "ruff_passed": True,
        "strict_validation_passed": True,
    },
})
notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
entry = f"""### {now} Kaggle CPUでの並列実行への変更

- ユーザーの「並行して進められないんですか」を受け、独立した課題の環境準備を並列化した。課題の元の選別と学習・評価分割を全体に適用した後、順序付き一覧を重複しない範囲へ分ける。分割と同時実行数はconfig、数値と検証記録はmetricsの`execution.dependency_parallel_setup`を参照する。
- 課題処理はKaggle CPUで実行する。workerごとのNotebookとversionを記録し、全件の完了判定には全workerの保存済み件数・一覧ハッシュを使う。保存用Notebookは順に起動し、コピーを全ファイル検証してから同じworkerの次versionへ進む。
- ローカルへ取得するのはログ・manifest・コピー検証記録だけ。wheelやソースの本体はKaggleに保持する。入力、Python版、インストール命令、学習、評価の条件は維持した。
- 監視を更新するため、所有するローカル監視プロセスだけをSIGTERMで終了した。直前のsignal 15記録はこの更新操作であり、Kaggle依存準備の失敗ではない。Kaggle v5のRUNNINGを別途確認した。v5を保存してから並列実行へ自動で移るため、実行中のKaggleジョブをcancelしていない。
- 対象実験のテスト、Ruff、strict validatorを通過。4つすべての起動後に出力を消費すること、範囲の重複・欠落がないこと、既存receiptの再利用、再起動時の二重push防止、checkpoint名の衝突防止を小さなテスト入力で検証した。実機の並列実行開始は後続のjob記録で確認する。

"""
text = text.replace("## 次のアクション", entry + "## 次のアクション", 1)
text = re.sub(
    r"1\. Kaggle CPUで課題別の依存準備を実行する。[^\n]*",
    "1. 現行のKaggle依存準備の出力保存後、[並列制御](parallel_dependencies.py)で課題を分割して処理する。保存済み結果を引き継ぎ、全範囲が終わった時点で次へ進む。設定はconfig、実行証拠はmetricsを参照する。",
    text,
    count=1,
)
notes.write_text(text)
result = experiment / "result.md"
result.write_text(result.read_text() + "\n## 依存環境準備の並列化\n\n"
    "独立した課題の準備をKaggle CPUの複数Notebookで進める実装へ変更した。"
    "実行中の分割前Notebookは保存後に引き継ぐ。静的検査と再開・分割のテストは通過したが、"
    "この変更自体は学習や評価の結果ではない。実行開始と進捗は"
    "[metrics.json](metrics.json)と[実行記録](SESSION_NOTES.md)を参照する。\n")
print("Recorded the validated parallel implementation; no completion judgment recorded")
