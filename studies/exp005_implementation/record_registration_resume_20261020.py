"""Record the single authorized controller resume after the Dataset upload failure."""

import json
import re
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/exp005_external_rebench_edit_sft"
ARTIFACTS = EXPERIMENT / "artifacts"
sys.path.insert(0, str(EXPERIMENT))
import run_execution  # noqa: E402


def main():
    report_path = ARTIFACTS / "dataset_registration_recovery_20261020.json"
    report = json.loads(report_path.read_text())
    metrics = json.loads((EXPERIMENT / "metrics.json").read_text())
    execution = metrics["evidence"]["execution"]
    pid = execution["runner"]["process_id"]
    assert pid != report["old_process_id"]
    command = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
    assert "run_execution.py" in command
    inode = (ARTIFACTS / "execution.lock").stat().st_ino
    locks = [line for line in Path("/proc/locks").read_text().splitlines() if f":{inode} " in line]
    assert any(f" {pid} " in line for line in locks), "New controller does not own the lock"
    parallel = json.loads((ARTIFACTS / "dependency_parallel_state.json").read_text())
    assert all(worker["phase"] == "finished" for worker in parallel["workers"].values())
    total = parallel.get("inherited_processed_issues", 0) + sum(
        worker["processed_issues"] for worker in parallel["workers"].values()
    )
    assert total == 5219
    tests = Path("/tmp/exp005-test-20261020.log").read_text()
    passed = re.search(r"(\d+) passed", tests)
    assert passed and not re.search(r"\d+ failed", tests)
    test_result = passed.group(0)
    at = datetime.now(UTC)
    report.update(
        restart_attempts=1,
        resumed_observed_at_utc=at.isoformat(),
        process_id=pid,
        process_command=command,
        lock_owners=locks,
        dependency_preparation_finished=True,
        saved_processed_issues=total,
        inherited_counted_times=1,
        validation={"check_exp": "passed", "test_exp": test_result},
        next_action="Check the existing Dataset create operation; if the same failure repeats, do not restart again without new user approval.",
    )
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    run_execution.record({"execution.recovery_events.dataset_registration_20261020": report})
    current = (
        "Dataset登録の応答エラー後、記録処理の修正と対象検査を終えて継続処理を一度再開した。"
        "登録完了と教師データ生成への移行を確認する。"
    )
    notes = EXPERIMENT / "SESSION_NOTES.md"
    text = re.sub(
        r"## 現在の作業\n.*?(?=\n## )", "## 現在の作業\n\n- " + current + "\n",
        notes.read_text(), count=1, flags=re.S,
    )
    jst = at.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M JST")
    entry = (
        f"{jst}確認: Dataset登録コマンドの応答JSONエラーで継続処理が停止した。"
        "大量の進捗ログを停止記録へ渡してOSの引数上限を超える二次エラーを修正した。"
        f"対象の静的検査・整形確認と{passed.group(1)}件のテストが通過。所有Dataset一覧に対象がなく、"
        "登録受付記録もないこと、旧PIDの終了とOSロック解放を確認後、"
        f"run_execution.py --detachで一度再開し、新PID{pid}の実在とロック保持を確認した。"
        "保存検証済みの課題・元出力は維持し、終了したworkerは再pushしていない。"
        "次はDataset登録完了と教師データ生成Notebook開始を確認する。"
        "同じ原因で再停止した場合は再起動を繰り返さない。"
        "[復旧記録](artifacts/dataset_registration_recovery_20261020.json)とmetricsの"
        "`execution.recovery_events.dataset_registration_20261020`を参照する。"
    )
    text = text.replace("## 次のアクション\n", "## 次のアクション\n\n" + entry + "\n", 1)
    notes.write_text(text)
    readme = EXPERIMENT / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$", "- 次: " + current + "[実行記録](SESSION_NOTES.md#次のアクション)を参照する。",
        readme.read_text(), count=1, flags=re.M,
    ))
    print(json.dumps({"process_id": pid, "lock_owners": locks, "report": str(report_path)}))


if __name__ == "__main__":
    main()
