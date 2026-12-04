"""Record a status-only observation, preserving failed outputs and retry holds."""

# ruff: noqa: I001
import json
import re
from pathlib import Path

import run_remaining_20261026 as run
from data_pipeline import file_sha


def main():
    path = run.ART / "teacher_round5_observation_20261029.json"
    report = json.loads(path.read_text())
    hydrus_path = run.ART / "hydrus_diagnostic_details_20261029.json"
    diagnostic = json.loads(hydrus_path.read_text())
    local_path = run.ART / "teacher_round5_local_process_20261029.json"
    local = json.loads(local_path.read_text())
    assert all(state == "free" for state in local["locks"].values())
    assert not local["matches_controller"]
    assert report["published_processed_issues"] == 4518
    assert report["published_teacher_examples"] == 1865
    assert report["remaining_issues"] == 701
    assert set(report["remaining_task_ids"]) >= {"http-apis__hydrus-590", "http-apis__hydrus-591"}
    legacy_text = Path("/tmp/exp005_inspect_monitor_20261029.json").read_text()
    legacy_path = run.ART / "legacy_monitor_observation_20261029.json"
    run.execution.save(legacy_path, json.loads(legacy_text[legacy_text.index("{") :]))
    for row in report["jobs"].values():
        assert file_sha(Path(row["log"]["path"])) == row["log"]["sha256"]
        if row["status"]["status"] == "COMPLETE":
            assert row["selected_checkpoints"]
            assert not row["execution_finished"]
            assert (
                "Save partial corpus and resume in the next CPU session"
                in Path(row["log"]["path"]).read_text()
            )
            row["outcome"] = "partial_output_saved_before_session_deadline"
        else:
            assert row["status"]["status"] == "CANCEL_ACKNOWLEDGED"
            assert row["published_processed_issues"] == 0
            row["outcome"] = "cancelled_without_published_output"
            row["additional_retry_authorized"] = False
    report.update(
        hydrus_diagnostic=str(hydrus_path),
        hydrus_cancellation_reproduced=diagnostic["cancellation_reproduced"],
        local_process_check=str(local_path),
        legacy_monitor=str(legacy_path),
        next_actions=[
            "Reverify every file of the three new published outputs on Kaggle before reuse.",
            "Investigate round5_004 cancellation at Hydrus593; "
            "diagnostic590/591 did not reproduce cancellation.",
            "Repair Hydrus offline vocabulary access without changing test pass conditions.",
            "Resume remaining 701 only after preservation checks "
            "and any required retry authorization.",
        ],
    )
    run.execution.save(path, report)
    run.execution.record(
        {
            "execution.corpus_parallel.latest_observation": str(path),
            "execution.corpus_parallel.phase": (
                "round5_ended_pending_output_verification_and_cancel_investigation"
            ),
            "execution.corpus_parallel.observation_20261029": {
                "at_jst": report["finished_at_jst"],
                "path": str(path),
                "sha256": file_sha(path),
                "fully_verified_prior_processed_issues": 3727,
                "new_published_processed_issues": 791,
                "new_published_teacher_examples": 316,
                "published_processed_issues": 4518,
                "published_teacher_examples": 1865,
                "remaining_issues": 701,
                "new_outputs_all_files_reverified": False,
                "cancelled_worker": "data_round5_004",
                "cancelled_version": 1,
                "unsaved_log_task_results": 146,
                "unsaved_log_teacher_examples": 47,
                "hydrus_diagnostic": str(hydrus_path),
                "hydrus_proof_sha256": diagnostic["proof_sha256"],
                "cancellation_cause": "unconfirmed",
                "automation_status": "PAUSED",
            },
        },
        status="running",
    )
    link = "[今回の状態と保存出力](artifacts/teacher_round5_observation_20261029.json)"
    message = (
        report["finished_at_jst"]
        + " 新4本のv1をversion指定API・ログ・公開出力で照合。001/002/003は期限前の途中保存で"
        "216/228/347課題、教師73/97/146例。新791課題・316例を加え公開保存分4518/5219課題・"
        "教師1865例、残り701課題。manifest・担当ID・config・集計・先頭末尾checkpointのSHAは一致、"
        "新出力の全ファイル再検証は未実施。004はCanceled by backend.、"
        "Hydrus593のempty test_startedで"
        "ログ終了。146課題・47例は出力未保存のため除外。Hydrus590/591診断は完走し取消を再現せず、"
        "両課題で正解適用前後ともW3C Hydra語彙URLの名前解決失敗を確認。取消の直接原因は未確定。"
        "起動・観測用プロセスは終了、8ロックは空き。追加push・cancelなし、定期監視PAUSED。 " + link
    )
    next_action = (
        "新3本の保存出力をKaggleで全ファイル検証する。004の取消とHydrusのオフライン語彙取得を"
        "調査・修復し、未処理701課題の再開条件を整える。追加retryはユーザー承認に従い、"
        "保存・統合前に学習を開始しない。定期監視PAUSED。 " + link
    )
    for filename, current, next_header, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        target = run.EXP / filename
        text = target.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {next_header}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        text = text.replace(f"## {history}\n", f"## {history}\n\n- {message}\n", 1)
        target.write_text(text)
    readme = run.EXP / "README.md"
    readme.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
    )
    print(message)


if __name__ == "__main__":
    main()
