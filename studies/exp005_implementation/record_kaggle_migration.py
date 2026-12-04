"""Record an observed Kaggle start and the completed local compute handoff."""

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import ARTIFACTS, record  # noqa: E402

metrics = json.loads((experiment / "metrics.json").read_text())
execution = metrics["evidence"]["execution"]
state = execution["dependency_preparation"]
assert state["state"] == "running_on_kaggle" and state["local_preparation_stopped"]
assert not Path("/proc/10993").exists() and not Path("/proc/21012").exists()
version = state["version"]
log = ARTIFACTS / f"kaggle_dependencies_v{version}.log"
events = []
for line in log.read_text().splitlines():
    try:
        events.append(json.loads(line))
    except json.JSONDecodeError:
        pass
source = next(value for value in events if value.get("dependency_source_metadata_verified"))
runtime = next(value for value in events if "dependency_cpu_runtime" in value)
started = next(value for value in events if value.get("stage") == "dependency_preparation_started")
record({
    "execution.validation.test_count": 57,
    "execution.validation.jupytext_roundtrip": True,
    "execution.validation.bootstrap_metadata_sha_verified": True,
    "implementation_validation.pytest_passed": 57,
    "execution.dependency_seed.state": "unavailable_api_403",
    "execution.input_preparation.state": "moved_to_kaggle",
    "execution.dependency_preparation.source_metadata_verification": source,
    "execution.dependency_preparation.runtime": runtime,
    "execution.dependency_preparation.started": started,
    "execution.dependency_preparation.log": str(log.relative_to(experiment)),
}, status="running")
now = datetime.now(UTC).isoformat()
notes = experiment / "SESSION_NOTES.md"
entry = f'''### {now} Kaggle CPUの準備開始とローカル計算停止

- seed Datasetはprivate作成の受付と転送終了を確認したが、その後の参照は403で入力接続も拒否された。データが利用可能になったとは記録しない。
- 追加メタデータの直接同梱はSaveKernelの1MB制限で拒否された。5本のprivate CPU Notebookへ分割してKaggle上で保存し、各v1の正常終了、入力設定、出力SHAを確認した。これらの出力を本体へ接続した。
- `dependencies` v{version}で固定Parquetと元課題一覧のSHA一致、Python 3.12のCPU実機情報、依存準備開始を確認した。証拠はmetricsの`evidence.execution.dependency_preparation`。元の分割・install命令・学習条件は維持する。
- v2は最初のsnapshotの圧縮結果が保存済みSHAと異なったため停止した。v{version}は元入力を作ったGit 2.50.1を固定commitからKaggle CPU上で構築し、最初のsnapshot SHA一致と課題の依存準備成功まで確認した。照合条件を緩めて続行した結果ではない。
- 旧ローカルworkerと子の依存準備プロセスを終了し、Kaggleの実行を監視する継続処理へ引き継いだ。完成済み入力とwheelは保持した。seed Datasetを参照できない間は、依存wheelも同じinstall命令でKaggle上で準備する。
- 対象実験の57テスト、Ruff、strict実験validator、Notebook往復変換を通過。教師生成、GPU学習、課題全体の比較は未実行。実験完了と採否は未判断。

'''
text = notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1)
text = re.sub(r"\n{3,}", "\n\n", text)
notes.write_text(text)
result = experiment / "result.md"
text = result.read_text()
marker = "- 教師生成、GPU学習、課題全体の比較は未実行。"
addition = ("- 2026-10-15に依存準備をKaggle CPUへ移行した。確認済み追加メタデータを小さいprivate Notebookの出力へ保存し、"
            "本体で元課題一覧のSHA一致と準備開始を確認した。ローカルの依存準備は停止済み。"
            "実機情報・kernel version・ログ参照はmetricsの`evidence.execution.dependency_preparation`を正とする。\n")
text = text.replace(marker, addition + marker, 1)
text = text.replace("再開した入力準備の生成物を検証して教師生成へ進む。", "Kaggle CPUの依存準備と生成物を確認し、教師生成へ進む。")
result.write_text(text)
print(json.dumps({"kaggle_migration_recorded": True, "version": version}), flush=True)
