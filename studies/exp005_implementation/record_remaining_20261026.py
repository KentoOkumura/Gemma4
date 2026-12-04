"""Record the actual launch observations and the resolved test failure precisely."""

# ruff: noqa: I001
import json
import re
from pathlib import Path

import run_remaining_20261026 as run
from data_pipeline import file_sha


def main():
    state = json.loads(run.STATE.read_text())
    plan = json.loads(run.setup.PLAN_PATH.read_text())
    assert state["phase"] == "four_workers_started_controller_finished"
    assert len(state["jobs"]) == 4
    assert all(file_sha(Path(p)) == sha for p, sha in plan["protected_source_files"].items())
    initial = run.ART / "teacher_remaining_test-exp_initial_20261026.log"
    current = run.ART / "teacher_remaining_test-exp_20261026.log"
    assert "1 failed, 485 passed" in initial.read_text()
    assert "8 passed, 478 deselected" in current.read_text()
    assert "FAILED" not in current.read_text()
    summary = {
        "at_jst": run.chain.now(),
        "launch_state": str(run.STATE),
        "initial_test_result": {
            "passed": 485,
            "failed": 1,
            "log": str(initial),
            "sha256": file_sha(initial),
        },
        "resolved_test_failure": (
            "The checkpoint source filename must follow the new notebook name. "
            "The AST comparison now normalizes that filename only. No teacher, "
            "test, input validation, or runtime implementation changed after the full test run."
        ),
        "targeted_rerun": {
            "passed": 8,
            "deselected": 478,
            "log": str(current),
            "sha256": file_sha(current),
        },
        "protected_source_files_unchanged": True,
        "jobs": {},
        "published_processed_issues": 3727,
        "published_teacher_examples": 1549,
        "assigned_unprocessed_issues": 1490,
        "reserved_unprocessed_issues": 2,
        "automation_status": "PAUSED",
    }
    for kind, job in state["jobs"].items():
        latest = job["latest"]
        assert job["version"] == 1 and job["metadata_verified"]
        assert latest["observation"]["matches_latest_version"]
        events = []
        for line in Path(latest["log"]["path"]).read_text().splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                events.append(event)
        counters = [e["completed"] for e in events if e.get("stage") == "task_result"]
        summary["jobs"][kind] = {
            "kernel": job["kernel"],
            "version": 1,
            "assigned_issues": job["assigned_issues"],
            "pushed_at_jst": job["pushed_at_jst"],
            "remote_status": latest["observation"]["version_status"],
            "log": latest["log"],
            "latest_events": latest["latest_events"],
            "input_partition_verified": any(
                e.get("stage") == "corpus_partition_verified" for e in events
            ),
            "observed_completed_tasks": max(counters, default=0),
            "counter_seen": bool(counters),
        }
    path = run.ART / "teacher_remaining_observation_20261026.json"
    run.execution.save(path, summary)
    run.execution.record(
        {
            "execution.corpus_parallel.remaining_validation_20261026": str(path)
        },
        status="running",
    )
    message = (
        summary["at_jst"]
        + " 残り1490課題の新4本を各v1で起動し、version指定API・送信metadata・ログを照合。"
        "処理開始の証拠とRUNNING表示は区別する。旧出力と元workerのファイルは保持。"
        "全体テストのファイル名比較1件を修正し、関連8件の再検査は通過した。"
        " [起動後の照合](artifacts/teacher_remaining_observation_20261026.json)"
    )
    path = run.EXP / "SESSION_NOTES.md"
    text = path.read_text()
    text = re.sub(
        r"(## 現在の作業\n).*?(?=\n## )",
        lambda m: m[1] + "\n- " + message + "\n",
        text,
        count=1,
        flags=re.S,
    )
    text = text.replace("## コマンドログ\n", "## コマンドログ\n\n- " + message + "\n", 1)
    path.write_text(text)
    print(json.dumps({k: v for k, v in summary.items() if k != "jobs"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
