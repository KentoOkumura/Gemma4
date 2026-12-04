"""Record completed partial saves and a recurring cancellation; do not restart workers."""

import json

import run_corpus_four_20261025 as run


def main():
    path = run.ART / "teacher_round4_assessment_20261026.json"
    report = json.loads(path.read_text())
    rows = report["workers"]
    assert report["published_processed_issues"] == 3727
    assert report["published_teacher_examples"] == 1549
    assert report["remaining_issues"] == 1492
    assert rows["data_worker_005"]["version"] == 9
    assert rows["data_worker_005"]["status"] == "CANCEL_ACKNOWLEDGED"
    assert rows["data_worker_005"]["last_events"][-1] == {
        "stage": "test_started",
        "instance_id": "http-apis__hydrus-590",
        "label": "gold",
    }
    evidence = {
        "execution.corpus_parallel.round4_assessment_20261026": str(path),
        "execution.corpus_parallel.latest_observation": str(path),
        "execution.corpus_parallel.phase": "partial_outputs_saved_worker005_cancelled",
        "execution.corpus_parallel.published_processed_issues": report[
            "published_processed_issues"
        ],
        "execution.corpus_parallel.published_teacher_examples": report[
            "published_teacher_examples"
        ],
        "execution.corpus_parallel.remaining_issues": report["remaining_issues"],
        "execution.corpus_parallel.new_output_files_all_reverified": False,
    }
    for kind, row in rows.items():
        evidence[f"execution.jobs.{kind}.{row['version']}.end_observation"] = row
    run.old.chain.repair.execution.record(evidence, status="running")
    run.note(
        f"{report['at_jst']}の照合で全5本が終了。001 v6・002 v5・003 v7・004 v6は"
        "COMPLETEだが時間制限前の途中保存で、新規課題は0/223/200/197件、教師例は0/86/56/106例。"
        "001は旧方式の入力検証に時間を使い、課題処理に入る前に途中保存。"
        "005 v9はCANCEL_ACKNOWLEDGED、理由Canceled by backend.。185課題・教師51例はログのみ、"
        "公開出力0件のため加算しない。v8と同じHydrus課題590で、今回はgold test_startedで"
        "ログ終了。直接原因は未確定。既存3107課題・教師1301例を一度だけ含め、"
        "公開保存分は3727/5219課題・教師1549例、残り1492課題。manifest・担当ID・集計・"
        "代表checkpointのSHAを照合したが、新出力の全ファイル再検証は未実施。"
        "起動用プロセスは正常終了済み、3ロックは空き。001のファイル・設定・stateを維持。"
        "追加push・cancelなし、定期監視PAUSED。"
        "[今回の状態と保存出力](artifacts/teacher_round4_assessment_20261026.json)",
        "次の教師生成再開前に新しい保存出力をKaggle上で全ファイル検証する。"
        "001には入力検証修正版を適用する。005はHydrus課題590のgoldテストまで進んで再取消となった"
        "ため、同条件の再実行を重ねず途中ログ・資源記録を追加して原因を調べる。"
        "005の追加pushには新しい承認が必要。学習は未開始。"
        "[照合結果](artifacts/teacher_round4_assessment_20261026.json)",
    )
    run.setup.assert_worker001_unchanged()
    print(
        json.dumps(
            {
                "at_jst": report["at_jst"],
                "published_processed_issues": report["published_processed_issues"],
                "published_teacher_examples": report["published_teacher_examples"],
                "remaining_issues": report["remaining_issues"],
                "workers": {
                    k: {
                        key: v.get(key)
                        for key in (
                            "version",
                            "status",
                            "assigned_issues",
                            "saved_processed_issues",
                            "teacher_examples",
                            "unsaved_log_task_results",
                            "unsaved_log_teacher_examples",
                            "last_input_verification",
                        )
                    }
                    for k, v in rows.items()
                },
                "remote_mutations": False,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
