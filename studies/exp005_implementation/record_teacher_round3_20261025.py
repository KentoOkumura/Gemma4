"""Record four partial saves while preserving the active worker and prior evidence."""

import copy
import json
import re
from pathlib import Path

import run_corpus_continuation_20261025 as run

path = run.ART / "teacher_round3_assessment_20261025.json"
report = json.loads(path.read_text())
observed = json.loads((run.ART / "teacher_round3_observation_20261025.json").read_text())
progress = {}
for kind in ("data_worker_001", "data_worker_002"):
    log = observed["jobs"][kind]["log"]
    events = []
    for line in Path(log["path"]).read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage") == "input_files_verified":
            events.append(event)
    assert events
    fields = ("hashed_files", "hashed_bytes", "elapsed_seconds")
    progress[kind] = {
        "version": observed["jobs"][kind]["version"],
        "first": {key: events[0][key] for key in fields},
        "last": {key: events[-1][key] for key in fields},
        "new_task_results": log["task_result_count"],
        "input_progress_observed": events[-1]["hashed_files"] > events[0]["hashed_files"],
        "log": log["path"],
        "log_sha256": log["sha256"],
    }
report["input_verification"] = progress
report["worker002_issue"] = (
    "Input verification took at least 34309.847 seconds; partial save before any task result."
)
run.chain.repair.execution.save(path, report)

with (
    run.chain.repair.execution.execution_lock(run.LOCK),
    run.chain.repair.execution.execution_lock(run.chain.LOCK),
    run.chain.repair.execution.execution_lock(run.ART / "execution.lock"),
):
    for state_path in (run.STATE, run.chain.STATE):
        state = json.loads(state_path.read_text())
        active = copy.deepcopy(state["jobs"]["data_worker_001"])
        for kind, row in report["workers"].items():
            assert state["jobs"][kind]["version"] == row["version"]
            if kind == "data_worker_001":
                assert row["status"] == "RUNNING"
                continue
            assert row["status"] == "COMPLETE"
            state["jobs"][kind].update(
                phase="partial_saved",
                result_evidence=str(path),
                observation=observed["jobs"][kind]["after"],
            )
        assert state["jobs"]["data_worker_001"] == active
        state.update(
            phase="four_outputs_saved_worker001_active",
            latest_status_at_jst=report["at_jst"],
            latest_status_evidence=str(path),
        )
        run.chain.repair.execution.save(state_path, state)
    run.chain.repair.execution.record(
        {"execution.corpus_parallel.round3_input_verification_20261025": progress}
    )

link = "[4本の保存出力と001の照合](artifacts/teacher_round3_assessment_20261025.json)"
message = (
    f"{report['at_jst']}の照合で002 v4・003 v6・004 v5・005 v7はCOMPLETE、"
    "全4本とも時間制限前の途中保存。処理済み課題は順に0・374・190・156件、"
    "教師例は0・142・63・74例。新規720課題・279例を一度だけ加えて累計3107/5219課題・"
    "教師1301例、未保存分2112課題。manifest・担当課題ID・ログ・代表checkpointのSHAを照合したが、"
    "今回の新出力の全ファイル再検証は未実施。002は入力検証だけで少なくとも34309.847秒"
    "（約9時間32分）を使い、新規課題処理前に途中保存。001 v6はRUNNINGで、"
    "入力検証59350ファイル・78744746450 bytesまで増加、新規課題0件。"
    "001の実行・stateを維持。ローカル起動用PID15768は正常終了済み、3ロックは空き。"
    "追加push・cancelなし、定期監視PAUSED。 " + link
)
next_action = (
    "001 v6を維持して処理・保存状況を確認する。次の教師生成再開前に入力検証の所要時間へ対処し、"
    "新しい保存出力の全ファイルをKaggle上で検証する。学習は未開始。 " + link
)
readme = run.EXP / "README.md"
readme.write_text(
    re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
)
for filename, current_header, next_header, history_header in (
    ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
    ("result.md", None, "次", "実行証拠"),
):
    document = run.EXP / filename
    text = document.read_text()
    if current_header:
        text = re.sub(
            rf"(## {current_header}\n).*?(?=\n## )",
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
    heading = f"## {history_header}\n\n"
    text = text.replace(heading, heading + "- " + message + "\n\n", 1)
    document.write_text(text)
print(message)
