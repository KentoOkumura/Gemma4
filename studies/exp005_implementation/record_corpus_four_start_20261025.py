"""Record the verified four-worker launch without changing any Kaggle job."""

import json

import run_corpus_four_20261025 as run


def main():
    path = run.ART / "corpus_four_observation_four_started_20261025.json"
    observation = json.loads(path.read_text())
    state = json.loads(run.STATE.read_text())
    expected = dict(
        zip((f"data_worker_{i:03d}" for i in range(1, 6)), (6, 5, 7, 6, 8), strict=True)
    )
    assert state["phase"] == "four_workers_started_controller_finished"
    assert not observation["runner"]["process_alive"]
    assert set(observation["locks"].values()) == {"free"}
    assert observation["worker001_files_config_state_unchanged"]
    for kind, version in expected.items():
        row = observation["jobs"][kind]
        assert row["version"] == row["after"]["version"] == version
        assert row["after"]["status"]["status"] == "RUNNING"
        assert row["last_events"] and row["log"]["task_result_count"] == 0
    saved = state["jobs"][run.KIND]
    proof_path = run.ART / "corpus_four_verified_20261025/artifacts/corpus_saved/verification.json"
    assert run.file_sha(proof_path) == saved["verification_sha256"]
    proof = json.loads(proof_path.read_text())
    assert proof == saved["proof"] and proof["all_files_verified"]
    assert proof["verified_files"] == 34864
    assert proof["processed_issues"] == 3107 and proof["teacher_examples"] == 1301
    assert proof["remaining_issues"] == 1545 and proof["reserved_issues"] == 567
    run.setup.assert_worker001_unchanged()
    values = {
        "retained_processed_issues": 3107,
        "retained_teacher_examples": 1301,
        "remaining_issues": 2112,
        "partition_counts": [567, 387, 386, 386, 386],
        "reserved_issues": 567,
        "four_worker_remaining_issues": 1545,
        "four_worker_partition_counts": [387, 386, 386, 386],
        "current_versions": expected,
        "preservation_verification": str(proof_path),
        "preservation_verified_files": proof["verified_files"],
        "preservation_manifest_sha256": proof["manifest_sha256"],
        "four_worker_start_observation_20261025": {
            "evidence": str(path),
            "at_jst": observation["finished_at_jst"],
            "all_startup_logs_observed": True,
            "new_task_results": {kind: 0 for kind in expected},
            "input_verification_speedup_measured": False,
            "worker001_unchanged": True,
            "local_controller_finished": True,
            "recurring_automation": "PAUSED",
        },
    }
    run.old.chain.repair.execution.record(
        {f"execution.corpus_parallel.{key}": value for key, value in values.items()},
        status="running",
    )
    run.note(
        "保存用round4 v1の公開出力で全34864ファイル、保存済み3107課題・教師1301例、"
        "manifestと分割のSHAを照合。001 v6の567課題を予約し、重複・欠落なく残る1545課題を"
        "387/386/386/386件に分割。切替後のcheck-exp・469件のtest-exp・strict validate-exp通過後、"
        "13:49〜13:50 JSTに002 v5・003 v7・004 v6・005 v8を各1回開始。"
        "13:51 JSTのversion指定APIと全5本の起動・入力検証ログを確認。新規課題結果は各0件で、"
        "入力検証の短縮効果は未測定。001の送信済みファイル・設定・stateを維持。"
        "起動用PID24681は正常終了、2本のOSロックは解放済み。定期監視PAUSED。"
        "[公開された全ファイル検証結果](artifacts/corpus_four_verified_20261025/"
        "artifacts/corpus_saved/verification.json) "
        "[起動後の照合](artifacts/corpus_four_observation_four_started_20261025.json)",
        "最新version別の新規課題件数と保存出力を照合する。001の担当と検証済み保存分を重複集計しない。",
    )
    print(json.dumps({"recorded": str(path), "remote_mutations": False}))


if __name__ == "__main__":
    main()
