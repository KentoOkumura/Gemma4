"""Record verified assignment and startup separately from new task progress."""

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

audit = json.loads((execution.ARTIFACTS / "five_worker_allocation_audit.json").read_text())
inspection = json.loads(
    (execution.ARTIFACTS / "five_worker_activation_inspection.json").read_text()
)
jobs = [job for job in inspection["jobs"] if job["kind"].startswith("deps_worker_")]
assert len(jobs) == 5
assert all(job["remote_status"] == "RUNNING" for job in jobs)
assert {job["kind"]: job["version"] for job in jobs} == audit["new_versions"]
assert inspection["controller_alive"]
details = {
    **audit,
    "observed_at_utc": inspection["checked_at_utc"],
    "controller_pid": inspection["process_id"],
    "controller_os_lock_confirmed": True,
    "inspection": "artifacts/five_worker_activation_inspection.json",
    "allocation_audit": "artifacts/five_worker_allocation_audit.json",
    "new_job_observations": jobs,
    "notification_recorded_at_utc": inspection["checked_at_utc"],
    "progress_limitation": (
        "All five new versions are RUNNING; four have startup logs, but new task "
        "counters are not yet confirmed. Worker002 v4 logs API returns 500; "
        "an independent 25-second log connection yielded no output."
    ),
}
execution.record({"execution.five_worker_transition.activated": details})
stamp = (
    datetime.fromisoformat(inspection["checked_at_utc"])
    .astimezone(ZoneInfo("Asia/Tokyo"))
    .strftime("%Y-%m-%d %H:%M JST")
)
entry = f"""### {stamp} 5本への割当と起動を確認

- 全旧workerの現在versionを終了・保存・検証後、20:34 JSTに新しい5分割へ切り替えた。
  20:34〜20:36 JSTにworker001 v5、worker002 v4、worker003 v6、worker004 v7、
  worker005 v1を開始し、今回のKaggle照会で全5本のRUNNINGを確認した。
- 旧versionで処理済みの805件を引き継ぎ、未処理4,414件を882件と883件×4へ割り当てた。
  保存manifestのSHA・全課題の順序・checkpointの入力接続を照合し、
  全5,219件に重複・欠落がないこと、処理済み課題が再割当されていないことを確認した。
- 新versionの課題処理件数は未確認。4本は起動用Gitの構築・検証ログがある。
  worker002 v4はログAPIが500を返し、別の25秒ログ接続も出力なしだった。
  RUNNINGを課題処理の進捗とは扱わず、停止確定とも判断しない。
  旧versionの件数は新versionのカウンタへ混ぜず、全体集計時に一度だけ加算する。
- 制御PIDとOSロックは正常。cancel・追加再実行は行っていない。
  5本への割当・起動の確認と進捗未確認を今回通知する。
  証拠は[metrics.json](metrics.json)の`evidence.execution.five_worker_transition.activated`。

"""
notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
if entry.splitlines()[0] not in text:
    text = text.replace("## 次のアクション", entry + "## 次のアクション", 1)
text = re.sub(
    r"## 現在の作業\n.*?(?=\n## )",
    "## 現在の作業\n\n- 保存後の5本への割当・起動を確認した。"
    "各新versionの課題処理開始と件数更新を確認する。"
    "進捗未確認と実行証拠は[metrics.json](metrics.json)と本書の最新記録を参照する。\n",
    text,
    count=1,
    flags=re.S,
)
text = re.sub(
    r"^1\. 全旧worker.*$",
    "1. 新5本の最新versionの起動・入力検証・課題件数更新を確認する。"
    "worker002 v4のログ取得不良を課題処理の進捗や停止確定と扱わない。"
    "[並列制御](parallel_dependencies.py)で保存後の続行を進め、全課題終了後に次へ進む。",
    text,
    count=1,
    flags=re.M,
)
notes.write_text(text)
readme = experiment / "README.md"
readme.write_text(
    re.sub(
        r"^- 次:.*$",
        "- 次: 起動済み5本の課題処理開始・件数更新と保存後の続行を確認する。"
        "進捗未確認と実行証拠は[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(),
        count=1,
        flags=re.M,
    )
)
