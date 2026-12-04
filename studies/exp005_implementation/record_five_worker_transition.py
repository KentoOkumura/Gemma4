"""Record the authorized transition without claiming five workers have started."""

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

inspection = json.loads(
    (execution.ARTIFACTS / "five_worker_transition_inspection.json").read_text()
)
deployment = json.loads(
    (execution.ARTIFACTS / "five_worker_transition_deployment.json").read_text()
)
if inspection["repartition"]["phase"] != "draining":
    raise RuntimeError("The transition has advanced; record its new evidence instead")
if not inspection["controller_alive"]:
    raise RuntimeError("The transition controller is not alive")
execution.record(
    {
        "execution.five_worker_transition": {
            "request_id": inspection["repartition"]["id"],
            "checked_at_utc": inspection["checked_at_utc"],
            "target_workers": 5,
            "phase_at_inspection": "draining",
            "controller_pid": inspection["process_id"],
            "previous_controller_pid": deployment["previous_controller_pid"],
            "kaggle_cancel_called": deployment["kaggle_cancel_called"],
            "inspection": "artifacts/five_worker_transition_inspection.json",
            "deployment": "artifacts/five_worker_transition_deployment.json",
            "current_state": "artifacts/dependency_parallel_state.json",
            "allocation_journal": "artifacts/dependency_repartition_plan.json",
            "allocation_journal_created": False,
            "allocation_policy": (
                "Wait for every running old version and its verified preservation; "
                "exclude completed prefixes from the fixed task order; assign the "
                "remaining tasks exactly once across five workers."
            ),
            "validation": {
                "check_exp": "passed",
                "test_exp": "99 passed",
                "validate_exp": "passed",
                "generated_notebook_roundtrip": "five notebooks passed",
            },
        }
    }
)
stamp = (
    datetime.fromisoformat(inspection["checked_at_utc"])
    .astimezone(ZoneInfo("Asia/Tokyo"))
    .strftime("%Y-%m-%d %H:%M JST")
)
entry = f"""### {stamp} 保存後に5本へ移行する処理を有効化

- ユーザーが現在のKaggle実行を止めず、保存後に進捗を引き継ぎ、
  未処理課題を重複なく5本へ割り当てることを承認した。
  [requirements.md](requirements.md)へ反映した。
- ローカルの継続制御だけを新実装へ更新し、稼働とOSロックを確認した。
  Kaggle実行のcancel・再pushは行っていない。
  更新に伴うsignal 15はローカル制御の終了であり、Kaggleジョブの停止ではない。
- 旧workerの現在versionと保存用Notebookがすべて終了し、
  manifest・ファイルSHA・保存receiptを照合できるまで、
  保存済みworkerは次versionを開始せず待機する。
  確認時点でworker003 v5は保存済みとなり、旧範囲の次versionを起動せず待機している。
- 5本への実際の切替はまだ行っていない。
  切替時に固定された全課題順序から処理済み範囲を除き、残る課題を均等に5分割する。
  処理済み範囲と新5分割の合計について重複・欠落ゼロを検査し、保存checkpointを引き継ぐ。
  以前の失敗判定を含む処理済み課題の再処理は行わない。
- configと状態の切替前に計画を保存し、途中で制御が終了しても同じ計画から再開する。
  従来のインストール・snapshot復元条件は維持した。
- `make check-exp EXP=exp005_external_rebench_edit_sft`、
  `make test-exp EXP=exp005_external_rebench_edit_sft`（99件）、
  `make validate-exp EXP=exp005_external_rebench_edit_sft`が通過。
  生成した5本のNotebookとPython sourceの往復変換を確認した。
- 15分ごとの定期確認へ、保存待ちを意図した待機として扱い、
  切替時の課題割当と実際の5本開始を確認する指示を反映した。
  証拠は[metrics.json](metrics.json)の`evidence.execution.five_worker_transition`、
  最新の移行状態は同ファイルの並列実行記録を参照する。

"""
notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
heading = entry.splitlines()[0]
if heading not in text:
    text = text.replace("## 次のアクション", entry + "## 次のアクション", 1)
text = re.sub(
    r"## 現在の作業\n.*?(?=\n## )",
    "## 現在の作業\n\n- 実行中のKaggle課題処理と保存を継続し、"
    "全旧workerの検証済み保存後に未処理分を5本へ割り当てる。"
    "切替条件は[requirements.md](requirements.md)、"
    "現在値は[metrics.json](metrics.json)を参照する。\n",
    text,
    count=1,
    flags=re.S,
)
text = re.sub(
    r"^1\. 各workerの最新version.*$",
    "1. 全旧workerの現在versionと保存・検証の終了を待ち、"
    "[並列制御](parallel_dependencies.py)から未処理分を5本へ割り当てる。"
    "割当の重複・欠落がないこととKaggle上の5本開始を確認する。"
    "以後は各workerの件数更新と保存後の続行を確認し、全課題終了後に次へ進む。",
    text,
    count=1,
    flags=re.M,
)
notes.write_text(text)
readme = experiment / "README.md"
readme.write_text(
    re.sub(
        r"^- 次:.*$",
        "- 次: 現在のKaggle実行を保存後、未処理分を5本へ割り当てて続行する。"
        "切替条件は[requirements.md](requirements.md)、"
        "現在の移行状況は[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(),
        count=1,
        flags=re.M,
    )
)
result = experiment / "result.md"
text = result.read_text()
marker = "2026-10-17に保存後の5本並列への移行を承認"
if marker not in text:
    text += (
        "\nユーザーが2026-10-17に保存後の5本並列への移行を承認した。"
        "処理済みの課題を除いた割当、保存出力の引き継ぎ、途中再開の検査を通過し、"
        "継続制御へ反映した。移行の現在値と実行証拠は"
        "[metrics.json](metrics.json)の`evidence.execution.five_worker_transition`と"
        "[実行記録](SESSION_NOTES.md)を参照する。\n"
    )
    result.write_text(text)
