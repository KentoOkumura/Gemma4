"""Record the confirmed end of the first bounded Kaggle dependency part."""

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
from run_execution import ARTIFACTS, record, save  # noqa: E402

path = ARTIFACTS / "kaggle_outputs/dependencies-v4/artifacts/task_dependencies/input_manifest.json"
manifest = json.loads(path.read_text())
digest = hashlib.sha256(path.read_bytes()).hexdigest()
assert digest == "506610aa55e511dd5c47415cbcd0c1bd2440aca1b53718d2ec203515613c34e2"
assert manifest["processed_issues"] == 33 and not manifest["execution_finished"]
save(ARTIFACTS / "kaggle_metadata/dependencies-v4-manifest.json", manifest)
record({
    "execution.jobs.dependencies.4.outcome": "complete",
    "execution.jobs.dependencies.4.manifest_sha256": digest,
    "execution.jobs.dependencies.4.processed_issues": manifest["processed_issues"],
    "execution.jobs.dependencies.4.total_issues": manifest["total_issues"],
    "execution.jobs.dependencies.4.stop_reason": manifest["stop_reason"],
    "execution.jobs.dependencies.4.output_bytes": manifest["output_bytes"],
    "execution.dependency_preparation.state": "awaiting_checkpoint_preservation",
    "execution.dependency_preparation.latest_completed_version": 4,
    "execution.dependency_preparation.latest_part_processed_issues": manifest["processed_issues"],
    "execution.validation.test_count": 65,
    "implementation_validation.pytest_passed": 65,
})
current = "Kaggle依存準備v4は区切りまで正常終了した。保存済み出力をKaggle上で検証・保持して次の実行へ引き継ぐ。"
notes = EXP / "SESSION_NOTES.md"
text = re.sub(r"## 現在の作業\n.*?(?=\n## )", "## 現在の作業\n\n- " + current + "\n",
              notes.read_text(), count=1, flags=re.S)
when = datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d %H:%M JST")
entry = f"""### {when} dependencies v4の終了確認と引き継ぎ

- ユーザーの終了指摘後に、保存ログ、公開済みmanifest、KaggleのCOMPLETE状態を確認した。出力サイズ上限で正常に区切られており、依存準備全体・教師生成・学習・評価の終了ではない。数値とSHAはmetricsの`execution.jobs.dependencies.4`を参照する。
- ローカル監視プロセスは存在せず、前回のheartbeatは古い状態だった。Kaggle計算の終了と、出力確認・後続への引き継ぎを区別して案内する。v4を重複実行せず、既存出力から継続する。
- 依存準備の本体ファイルをローカルへ一括取得する処理を変更した。Kaggle上のprivate CPU Notebookで全ファイルのSHAを照合して保持し、ローカルではmanifestと検証結果だけを取得する。検証件数・manifest SHAが一致するまで次の依存準備へ接続しない。対象テスト、静的検査、実験validatorを通過した。

"""
notes.write_text(text.replace("## 次のアクション", entry + "## 次のアクション", 1))
readme = EXP / "README.md"
readme.write_text(re.sub(r"^- 次:.*$", "- 次: " + current + "[実行記録](SESSION_NOTES.md)を参照する。",
                        readme.read_text(), count=1, flags=re.M))
result = EXP / "result.md"
line = "- 2026-10-16にdependencies v4の正常終了を確認した。設定した出力容量上限で区切られ、保存されたmanifestは依存準備全体の未終了を示す。Kaggle上で出力を検証・保持して次回へ引き継ぐ。数値とSHAはmetricsの`execution.jobs.dependencies.4`を参照する。\n"
result.write_text(result.read_text().replace("- 教師生成、GPU学習、課題全体の比較は未実行。", line + "- 教師生成、GPU学習、課題全体の比較は未実行。", 1))
print(json.dumps({"completed_kernel_version": 4, "processed_issues": manifest["processed_issues"],
                  "total_issues": manifest["total_issues"], "dependency_preparation_finished": False}))
