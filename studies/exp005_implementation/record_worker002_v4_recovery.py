"""Record separate evidence for diagnosis, remote replacement, and observed progress."""

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

artifacts = execution.ARTIFACTS
inspection = json.loads((artifacts / "worker002_v4_replacement_inspection.json").read_text())
plan = json.loads((artifacts / "worker002_v4_replacement_plan.json").read_text())
receipt_path = artifacts / "worker002_v4_replacement_applied.json"
receipt = json.loads(receipt_path.read_text())
log = (artifacts / "kaggle_deps_worker_006_v1.log").read_text(errors="replace")
jobs = [job for job in inspection["jobs"] if job["kind"] == "deps_worker_006"]
assert len(jobs) == 1 and jobs[0]["version"] == 1
assert inspection["controller_alive"]
before = Path("/tmp/worker002-v4-probe-before-cancel.json")
if before.exists():
    shutil.copyfile(before, artifacts / "worker002_v4_nonlog_probe_before_cancel.json")
receipt.update(
    phase="pushed_and_monitoring",
    new_version=1,
    new_kernel=jobs[0]["kernel"],
    observed_at_utc=inspection["checked_at_utc"],
    assigned_issues=plan["assigned_issues"],
    inherited_processed_issues=plan["inherited_processed_issues"],
    other_four_state_unchanged_at_replacement=plan["other_four_state_unchanged"],
    latest_observation=jobs[0],
    controller_pid=inspection["process_id"],
    startup_evidence={
        "support_files_prepared": "Kaggle support files from zip bootstrap." in log,
        "archive_git_verified": '"archive_git_verified"' in log,
        "log": "artifacts/kaggle_deps_worker_006_v1.log",
    },
    inspection="artifacts/worker002_v4_replacement_inspection.json",
    diagnosis={
        "same_visible_symptom_as_v2": True,
        "same_underlying_cause_confirmed": False,
        "stall_before_cancellation_confirmed": False,
        "source_matches_working_worker_except_identifier": True,
        "runtime_and_inputs_match_working_worker": True,
        "output_inventory_empty_for_both_target_and_healthy_control": True,
        "user_ui_report": "Running, blank logs",
        "cancellation_initiator": "unknown; no cancellation sent by this agent",
        "source_evidence": "artifacts/worker002_v4_source_comparison.json",
        "nonlog_evidence": "artifacts/worker002_v4_nonlog_probe.json",
        "root_cause": "unresolved",
    },
    validation={"check_exp": "passed", "test_exp_passed": 105, "validate_exp": "passed"},
)
execution.save(receipt_path, receipt)
execution.record({"execution.worker002_v4_replacement": receipt})
stamp = (
    datetime.fromisoformat(inspection["checked_at_utc"])
    .astimezone(ZoneInfo("Asia/Tokyo"))
    .strftime("%Y-%m-%d %H:%M JST")
)
counter = jobs[0]["progress"]["counter"]
progress = "課題件数は未観測" if counter is None else f"課題処理{counter}件を観測"
entry = f"""### {stamp} worker002 v4の独立確認と対象1本の引継ぎ

- 画面はユーザー確認でRunning・ログ空。ログ以外にKaggleの実行状態、最新versionの
  source・metadata、出力ファイル一覧を確認した。worker002 v4と処理が進むworker001 v5は
  分割IDを除く9個のcode cell、bootstrap、CPU・Docker・入力が一致した。
  出力一覧は正常なworker001も空であり、worker002の停止判定には使えなかった。
  UI操作ツールはWSLパスエラーで起動できず、CPU・RAMの実測値は未取得。
  前回と同じ見え方だが、同一原因・計算停止を確定したものではない。
- 21:18 JSTに継続処理がworker002の取消状態を検出して終了した。
  その後の独立API照会でもv4のCANCEL_ACKNOWLEDGEDと出力0件を確認した。
  こちらからcancelは送っておらず、取消の実行主体は未確認。
- 取消済みworker002の割当883件を新Notebook `deps_worker_006 v1`へ引き継ぎ、
  21:25:13 JSTにprivate CPUで開始した。保存済み805件を除外し、
  旧4本の処理履歴・manifest・入力を保持した。割当の重複・欠落はなく、他4本の
  state・versionは切替時に変更していない。同時枠は引き続き5本。
  学習・評価・課題準備はローカルで実行していない。
- ローカル継続処理を1回再開し、PID・OSロックを確認した。
  他4本の既存実行へ再接続し、worker005 v1は39件で自然終了して保存処理へ進んだ。
  代替Notebookのbootstrap出力とGit構築・バイナリSHA検証完了を確認した。
  代替Notebookは{progress}。根本原因の解決や計算停止の解明とは扱わない。
- 対象実験の静的検査・validatorと105テストを通過。
  構造化証拠は[metrics.json](metrics.json)の`evidence.execution.worker002_v4_replacement`。

"""
notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
text = text.replace("## 次のアクション", entry + "## 次のアクション", 1)
current = (
    "worker002 v4は取消済みで、同じ883件をworker006 v1へ引き継いだ。"
    "他4本と合わせてKaggleの準備・保存・続行を監視する。"
    "原因未特定と最新の実行証拠は本書の記録と[metrics.json](metrics.json)を参照する。"
)
text = re.sub(
    r"## 現在の作業\n.*?(?=\n## )",
    "## 現在の作業\n\n- " + current + "\n",
    text,
    count=1,
    flags=re.S,
)
text = text.replace(
    "worker002 v4のログ取得不良を課題処理の進捗や停止確定と扱わない。",
    "worker002 v4は取消後worker006 v1へ引継ぎ済み。現行versionの件数を追跡する。",
)
notes.write_text(text)
readme = experiment / "README.md"
readme.write_text(
    re.sub(
        r"^- 次:.*$",
        "- 次: worker006への引継ぎ後、5本の処理件数・保存・続行を確認する。"
        "原因未特定と実行証拠は[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(),
        count=1,
        flags=re.M,
    )
)
print(json.dumps({"at_jst": stamp, "replacement_progress": progress}, ensure_ascii=False))
