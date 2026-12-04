"""Record the actual restarted CPU job and distinguish it from unrun stages."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import ARTIFACTS, record  # noqa: E402

log = ARTIFACTS / "kaggle_dependencies_v4.log"
events = []
for line in log.read_text().splitlines():
    try:
        events.append(json.loads(line))
    except json.JSONDecodeError:
        pass
assert any(item.get("stage") == "task_dependencies" and item.get("ready") for item in events)
runtime = next(item for item in events if "dependency_cpu_runtime" in item)
source = next(item for item in events if item.get("dependency_source_metadata_verified"))
record({
    "execution.validation.test_count": 63,
    "execution.validation.jupytext_roundtrip": True,
    "implementation_validation.pytest_passed": 63,
    "execution.dependency_preparation.state": "running_on_kaggle",
    "execution.dependency_preparation.version": 4,
    "execution.dependency_preparation.runtime": runtime,
    "execution.dependency_preparation.source_metadata_verification": source,
    "execution.dependency_preparation.log": "artifacts/kaggle_dependencies_v4.log",
    "execution.output_file_publication_audit.published_files": 600,
    "execution.output_file_publication_audit.pages": 4,
    "execution.output_file_publication_audit.state": "verified_after_publication",
}, status="running")
notes = experiment / "SESSION_NOTES.md"
entry = f'''### {datetime.now(UTC).isoformat()} 容量不足とログ監視の修正

- ユーザーの「失敗しました」を受領。保存されていたログは40課題後の接続断で終了していた。CLIが接続断を終了code 0で返し、出力未公開の状態を取得完了としたため、ローカル継続処理はmanifest欠損で停止した。
- 新しく取得したv3の保存ログでは、406課題後に`No space left on device`となり、Notebook保存とnbconvertも失敗していた。ログ上の準備成功は231課題だが、APIに取得可能な生成物はなく、回収済みとは扱わない。証拠はmetricsの`execution.jobs.dependencies.3`。
- configの出力サイズ上限・開始前の空き容量・実行中の空き容量を確認し、容量不足では未完了課題を除外せず保存して次回へ回す。pip/uv取得キャッシュ、Git取得キャッシュ、重複する取得用Pythonを課題ごとに破棄する。保存用Pythonとwheel、snapshotは保持する。
- ログの接続断は同じKaggle実行へ再接続する。保存完了または終了状態と必要なmanifestの公開を確認してから出力取得を記録し、空の取得に完了印を付けない。失敗済みの最新版を避けて過去の失敗版へ戻ることも防いだ。
- Dataset参照の403は継続。依存準備の追加生成物は専用private CPU Notebookへ同じmanifest SHAで保持し、後続の依存準備・教師生成・評価へ接続する。以前のpart全体を新partへ再出力しない。
- 出力公開の実機確認用`files_audit` v1は600個の小さいファイルを生成した。ログ終了直後は未公開だったが、公開後にAPIの4ページから600件を確認した。初回の0件は恒久的な欠損とは判断しない。
- `dependencies` v4をKaggle CPUへpushし、pullした入力・CPU・internet・固定Docker、元課題一覧のSHA一致、最初の課題の準備成功を確認した。ローカルは監視だけで、依存準備の本実行はKaggle上にある。
- 対象の63テスト、Ruff、strict実験validator、Notebook往復変換を通過。v4の途中保存から次の実行への引き継ぎは本実行の進捗で確認する。教師生成・GPU学習・モデル比較は未実行。実験の完了・採否は未判断。

'''
notes.write_text(notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1))
print(json.dumps({"capacity_repair_recorded": True, "kernel_version": 4}), flush=True)
