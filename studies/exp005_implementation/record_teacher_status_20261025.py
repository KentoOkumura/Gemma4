"""Record the verified status snapshot without dispatching any remote work."""

import json

import run_corpus_continuation_20261024 as run

path = run.ART / "teacher_workers_end_assessment_20261025.json"
report = json.loads(path.read_text())
observation = json.loads((run.ART / "teacher_workers_end_observation_20261025.json").read_text())
with (
    run.chain.repair.execution.execution_lock(run.LOCK),
    run.chain.repair.execution.execution_lock(run.chain.LOCK),
    run.chain.repair.execution.execution_lock(run.ART / "execution.lock"),
):
    for state_path in (run.STATE, run.chain.STATE):
        state = json.loads(state_path.read_text())
        for kind, row in report["workers"].items():
            job = state["jobs"][kind]
            assert job["version"] == row["version"]
            job.update(
                phase="partial_saved" if row["status"] == "COMPLETE" else "cancelled",
                result_evidence=str(path),
                observation=observation["jobs"][kind]["after"],
            )
        state.update(
            phase="partial_outputs_with_cancelled_worker",
            latest_status_at_jst=report["at_jst"],
            latest_status_evidence=str(path),
        )
        run.chain.repair.execution.save(state_path, state)
    run.chain.documents(
        "2026-10-25 00:50 JST照合: 001 v4はKaggle側の取消確定で公開出力なし。"
        "14課題・教師2例のログは未保存として集計から除外。取消の詳細原因は未確定。"
        "002 v3・003 v5・004 v4・005 v6は正常終了し時間制限前に途中保存。"
        "新規776課題・教師271例、既存分を一度だけ含め累計2387/5219課題・教師1022例、残り2832課題。"
        "manifest・課題ID・ログ・選択checkpointのSHAを照合済み。"
        "新出力の全ファイル再検証は未実施。ローカル起動処理は正常終了済み・ロック解放済み。"
        "定期監視PAUSED、追加push・cancelなし。"
        "[今回の照合結果](artifacts/teacher_workers_end_assessment_20261025.json)",
        "4本の新保存出力をKaggleで全件検証し、001の取消後の再実行承認を得て未処理課題を再開する。"
        "001の14件は保存済み分へ加算しない。学習は未開始。"
        "[今回の照合結果](artifacts/teacher_workers_end_assessment_20261025.json)",
    )
