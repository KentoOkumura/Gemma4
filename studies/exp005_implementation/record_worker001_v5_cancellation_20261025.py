"""Record cancellation evidence while preserving every other worker's state."""

# ruff: noqa: I001
import copy
import json
import re

import run_corpus_continuation_20261025 as run
from data_pipeline import file_sha

evidence = run.ART / "worker001_v5_cancellation_20261025.json"
report = json.loads(evidence.read_text())
row = report["jobs"]["data_worker_001"]
assert row["after"]["version"] == row["after"]["latest_version"] == 5
assert row["after"]["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
assert row["after"]["output_inventory"]["files"] == []
assert not row["after"]["output_inventory"]["has_more"]
comparison = json.loads((run.ART / "worker001_v4_v5_log_comparison_20261025.json").read_text())
assert all(item["processed_in_log"] == 14 for item in comparison.values())
assert comparison["4"]["last_events"][-1] == comparison["5"]["last_events"][-1]
summary = {
    "at_jst": report["finished_at_jst"],
    "version": 5,
    "status": "CANCEL_ACKNOWLEDGED",
    "failure_message": row["after"]["version_status"]["failureMessage"],
    "assigned_issues": 567,
    "unsaved_log_task_results": row["log"]["processed_in_log"],
    "unsaved_log_teacher_examples": row["log"]["teacher_examples_in_log"],
    "published_output_files": 0,
    "verified_recoverable_new_tasks": 0,
    "counts_added_to_total": False,
    "last_event": row["log"]["last_events"][-1],
    "same_last_event_as_v4": True,
    "direct_cancellation_cause": "unconfirmed; backend gives no further cause",
    "diagnostic_limit": "test stdout/stderr are buffered and saved only after command completion",
    "test_timeout_seconds": 240,
    "log_comparison": str(run.ART / "worker001_v4_v5_log_comparison_20261025.json"),
    "source_review": [
        {"path": str(path), "sha256": file_sha(path)}
        for path in sorted((run.ART / "worker001_hydrus_source_20261025").glob("*.py"))
    ],
    "source_base_url": "https://raw.githubusercontent.com/HTTP-APIs/hydrus/3a9252eb858e6c2d604e906407cc641556c8c1f7/",
    "other_workers": {
        kind: {
            "version": item["after"]["version"],
            "status": item["after"]["version_status"],
            "processed_in_log": item["log"]["processed_in_log"],
            "teacher_examples_in_log": item["log"]["teacher_examples_in_log"],
            "published_output_files": len(item["after"]["output_inventory"]["files"]),
        }
        for kind, item in report["jobs"].items()
        if kind != "data_worker_001"
    },
    "additional_retry_authorized": False,
    "remote_mutations": False,
    "recurring_automation": "PAUSED",
}
assessment = run.ART / "worker001_v5_cancellation_assessment_20261025.json"
assert not assessment.exists(), "This observation has already been recorded"
with (
    run.chain.repair.execution.execution_lock(run.LOCK),
    run.chain.repair.execution.execution_lock(run.chain.LOCK),
    run.chain.repair.execution.execution_lock(run.ART / "execution.lock"),
):
    for path in (run.STATE, run.chain.STATE):
        state = json.loads(path.read_text())
        other_jobs = {
            key: copy.deepcopy(value)
            for key, value in state["jobs"].items()
            if key != "data_worker_001"
        }
        assert state["jobs"]["data_worker_001"]["version"] == 5
        state["jobs"]["data_worker_001"].update(
            phase="cancelled",
            observation=row["after"],
            cancellation_evidence=str(evidence),
            cancellation_assessment=str(assessment),
            further_retry_authorized=False,
        )
        state.update(
            phase="four_workers_with_worker001_cancelled",
            latest_status_evidence=str(assessment),
            latest_status_at_jst=report["finished_at_jst"],
        )
        assert all(state["jobs"][key] == value for key, value in other_jobs.items())
        run.chain.repair.execution.save(path, state)
    summary["other_worker_states_preserved"] = True
    run.chain.repair.execution.save(assessment, summary)
    run.chain.repair.execution.record(
        {
            "execution.jobs.data_worker_001.5.outcome": "cancelled",
            "execution.jobs.data_worker_001.5.cancellation_evidence": str(evidence),
            "execution.jobs.data_worker_001.5.cancellation_assessment": str(assessment),
            "execution.corpus_parallel.phase": "four_workers_with_worker001_cancelled",
            "execution.corpus_parallel.worker001_cancellation_20261025": summary,
        },
        status="running",
    )
    link = "[001 v5の取消照合](artifacts/worker001_v5_cancellation_assessment_20261025.json)"
    current = (
        "001 v5の取消・公開出力なしを確認。"
        "v4と同じHydrus課題の正解パッチ適用後テスト開始でログが途切れ、直接原因は未確定。"
        "他4本は実行中。追加pushなし、定期監視PAUSED。"
        + link
    )
    next_action = (
        "001の追加実行前にHydrus課題のテスト途中ログ・資源使用を記録できるようにし、"
        "単独のKaggle検証で原因を切り分ける。他4本は継続し、保存後に全ファイルを検証する。"
        "追加retryは新たな承認後だけ行う。"
        + link
    )
    path = run.EXP / "README.md"
    text = re.sub(r"^- 次:.*$", "- 次: " + next_action, path.read_text(), count=1, flags=re.M)
    path.write_text(text)
    path = run.EXP / "SESSION_NOTES.md"
    text = re.sub(
        r"(## 現在の作業\n).*?(?=\n## )",
        lambda match: match[1] + "\n- " + current + "\n",
        path.read_text(),
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r"(## 次のアクション\n).*?(?=\n## |\Z)",
        lambda match: match[1] + "\n" + next_action + "\n",
        text,
        count=1,
        flags=re.S,
    )
    detail = (
        "2026-10-25 09:08 JST: 001 v5のversion指定APIはCANCEL_ACKNOWLEDGED、"
        "理由はCanceled by backend.。公開出力0件。v4・v5とも14課題・教師2例の後、"
        "http-apis__hydrus-591のgold test_startedでログ終了。"
        "未保存分は累計へ加算しない。テストの240秒timeoutと子プロセスグループの分離は実装済みだが、"
        "標準出力・エラーはcommunicateの後で保存されるため途中の詳細なし。メモリ不足・時間上限・外部取消などの直接原因は未確定。"
        "固定コミットの関係4ファイルを静的確認したが、Kaggleでの原因再現は未実施。"
        "002 v4は入力SHA検証191,950ファイル・236,656,329,706 bytesまで進行し新規課題0件。"
        "003 v6は246課題・教師85例、004 v5は86課題・教師42例、"
        "005 v7は79課題・教師43例をログで確認。"
        "他4本の公開出力はまだなく、件数は保存検証済みとしない。起動用PID4399は正常終了済み、関連3ロックは空き。"
        "他workerのstateを維持し、今回のpush・cancelなし。定期監視PAUSED。" + link
    )
    text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n- " + detail + "\n\n", 1)
    path.write_text(text)
    path = run.EXP / "result.md"
    text = re.sub(
        r"(## 次\n).*?(?=\n## |\Z)",
        lambda match: match[1] + "\n" + next_action + "\n",
        path.read_text(),
        count=1,
        flags=re.S,
    )
    text = text.replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n- 2026-10-25 09:08 JST: "
        + current
        + " 同じ課題・段階での再発は確認できたが、直接原因を特定したものではない。"
        "未保存の14課題・教師2例を成果に加算しない。学習効果は未検証。\n\n",
        1,
    )
    path.write_text(text)
print(json.dumps(summary, ensure_ascii=False))
