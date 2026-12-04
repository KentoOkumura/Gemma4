"""Record completed round6 assignments without accepting unverified output files."""

# ruff: noqa: I001
import json
import re
from pathlib import Path

import run_remaining_20261029 as run
from data_pipeline import file_sha


def main():
    path = run.ART / "teacher_round6_observation_20261030.json"
    report = json.loads(path.read_text())
    assert report["published_processed_issues"] == 5216
    assert report["published_teacher_examples"] == 2139
    assert report["newly_published_processed_issues"] == 698
    assert report["newly_published_teacher_examples"] == 274
    assert report["remaining_task_ids"] == [f"http-apis__hydrus-{i}" for i in (590, 591, 593)]
    assert not report["new_outputs_all_files_reverified"]
    assert report["local_process"]["lock"] == "free"
    assert not report["local_process"]["matches_controller"]
    for job in report["jobs"].values():
        assert job["version"] == 1 and job["status"]["status"] == "COMPLETE"
        assert job["execution_finished"]
        assert job["published_processed_issues"] == job["assigned_issues"]
        assert file_sha(Path(job["log"]["path"])) == job["log"]["sha256"]
        for document in job["documents"].values():
            assert file_sha(Path(document["path"])) == document["sha256"]
    run.execution.record(
        {
            "execution.corpus_parallel.latest_observation": str(path),
            "execution.corpus_parallel.phase": "round6_finished_pending_output_verification",
            "execution.corpus_parallel.observation_20261030": {
                "at_jst": report["finished_at_jst"],
                "path": str(path),
                "sha256": file_sha(path),
                "fully_verified_prior_processed_issues": 4518,
                "new_published_processed_issues": 698,
                "new_published_teacher_examples": 274,
                "published_processed_issues": 5216,
                "published_teacher_examples": 2139,
                "remaining_issues": 3,
                "remaining_task_ids": report["remaining_task_ids"],
                "new_outputs_all_files_reverified": False,
                "automation_status": "PAUSED",
                "jobs": {
                    kind: {
                        "kernel": row["kernel"],
                        "version": row["version"],
                        "status": row["status"]["status"],
                        "processed_issues": row["published_processed_issues"],
                        "teacher_examples": row["published_teacher_examples"],
                        "execution_finished": row["execution_finished"],
                        "declared_files": row["declared_files"],
                        "manifest_sha256": row["documents"]["input_manifest.json"]["sha256"],
                        "log_sha256": row["log"]["sha256"],
                    }
                    for kind, row in report["jobs"].items()
                },
            },
        },
        status="running",
    )
    link = "[4本の終了と保存出力の照合](artifacts/teacher_round6_observation_20261030.json)"
    message = (
        f"{report['finished_at_jst']} 新4本のv1は全てCOMPLETEかつexecution_finished=true。"
        "001/002/003/004は175/175/174/174課題を全件処理し、教師82/55/69/68例を保存。"
        "今回698課題・教師274例、保存済み累計5216/5219課題・教師2139例。"
        "処理件数には環境・テスト不成立の結果も含み、全件を学習例として採用した意味ではない。"
        "残りはHydrus590/591/593の3課題。manifest、担当ID、設定SHA、集計、"
        "先頭末尾checkpointのSHAと契約は一致。新出力の全ファイル再検証は未実施。"
        "起動用PID2097は終了済み、execution.lockは空き。追加push・cancelなし、"
        "定期監視PAUSED。 " + link
    )
    next_action = (
        "新4本の保存出力をKaggle上で全ファイル検証する。"
        "Hydrus3課題は診断v2の取消・公開出力なしを解消し、必要な再実行承認の範囲で進める。"
        "全件の保存検証と統合前に学習を開始しない。定期監視PAUSED。 " + link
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
                lambda match: match[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {next_header}\n).*?(?=\n## |\Z)",
            lambda match: match[1] + "\n" + next_action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        if message not in text.split(f"## {history}\n", 1)[-1]:
            text = text.replace(f"## {history}\n", f"## {history}\n\n- {message}\n", 1)
        target.write_text(text)
    readme = run.EXP / "README.md"
    readme.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
    )
    print(message)


if __name__ == "__main__":
    main()
