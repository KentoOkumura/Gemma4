"""Record the observed cancellation without changing any Kaggle job or launch state."""

import json

import run_corpus_four_20261025 as run


def main():
    path = run.ART / "corpus_four_cancel_assessment_20261025.json"
    assessment = json.loads(path.read_text())
    cancelled = assessment["cancelled_job"]
    assert cancelled["version"] == 8 and cancelled["published_output_files"] == 0
    assert not cancelled["counts_added_to_total"]
    assert not cancelled["additional_retry_authorized"]
    run.setup.assert_worker001_unchanged()
    run.old.chain.repair.execution.record(
        {
            "execution.corpus_parallel.cancellation_20261025T1846": {
                "evidence": str(path),
                "at_jst": assessment["at_jst"],
                **cancelled,
                "other_workers": {
                    kind: row
                    for kind, row in assessment["jobs"].items()
                    if kind != "data_worker_005"
                },
                "remote_mutations": False,
                "recurring_automation": "PAUSED",
            },
            "execution.corpus_parallel.latest_observation": str(path),
        },
        status="running",
    )
    run.note(
        "18:46 JSTのversion指定APIで005 v8のCANCEL_ACKNOWLEDGED、理由Canceled by backend.を確認。"
        "185課題・教師51例はログのみで公開出力0件のため累計へ加算しない。"
        "検証済み保存分3107課題・教師1301例を維持。最後はhttp-apis__hydrus-590のtask_install。"
        "以前の001 v4/v5は同じリポジトリの課題591のgoldテストで取消となったが、"
        "今回の直接原因・取消主体・時間上限やメモリ不足との関係は未確定。"
        "001 v6・002 v5・003 v7・004 v6はRUNNING。新規課題結果は順に0・110・83・79件、"
        "教師例は0・63・8・43例で、保存済み件数とは区別する。001は入力検証の増加を確認。"
        "起動用PID24681は正常終了済み、2ロックは空き。001のファイル・設定・stateを維持。"
        "今回の追加push・cancelなし、定期監視PAUSED。"
        "[取消と他workerの照合](artifacts/corpus_four_cancel_assessment_20261025.json)",
        "001〜004を維持する。005の追加再実行前に、環境構築・テストのコマンド単位の途中ログと"
        "資源使用量の記録で取消原因を調べられるようにする。005の追加pushには新しい承認が必要。"
        "[取消調査](artifacts/corpus_four_cancel_assessment_20261025.json)",
    )
    run.setup.assert_worker001_unchanged()
    print(json.dumps({"recorded": str(path), "remote_mutations": False}))


if __name__ == "__main__":
    main()
