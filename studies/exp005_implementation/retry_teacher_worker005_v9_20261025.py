"""Run the explicitly authorized identical worker005 v9 once; preserve workers001-004."""

# Experiment imports are initialized by run.
# ruff: noqa: I001
import argparse
import copy
import json
import os
import re
from contextlib import ExitStack
from pathlib import Path

import run_corpus_four_20261025 as run
from api_deadline import read_with_deadline
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

chain = run.old.chain
execution = chain.repair.execution
EXP, ART = run.EXP, run.ART
KIND = "data_worker_005"
RECEIPT = ART / "worker005_v9_retry_20261025.json"
OBSERVATION = ART / "worker005_v9_observation_20261025.json"
STATES = (run.STATE, chain.STATE)
LOCKS = (run.LOCK, chain.LOCK, ART / "execution.lock")


def protected_files(jobs):
    paths = [EXP / "config.yaml"]
    for kind in jobs:
        if not kind.startswith("data_worker_") or kind == KIND:
            continue
        paths.extend([EXP / f"{EXP.name}_{kind}.py", EXP / f"{EXP.name}_{kind}.ipynb"])
        paths.extend(p for p in (EXP / "kaggle" / kind).rglob("*") if p.is_file())
    return {str(p): run.file_sha(p) for p in paths}


def assert_protected(receipt):
    run.setup.assert_worker001_unchanged()
    assert all(run.file_sha(Path(p)) == sha for p, sha in receipt["protected_files"].items())
    for path in STATES:
        current = json.loads(path.read_text())
        assert {k: v for k, v in current["jobs"].items() if k != KIND} == receipt["protected_jobs"][
            str(path)
        ]


def locks(stack):
    for path in LOCKS:
        stack.enter_context(execution.execution_lock(path))


def execute(*, resume_before_upload=False):
    with ExitStack() as stack:
        locks(stack)
        before_upload_failure = None
        if resume_before_upload:
            before_upload_failure = json.loads(RECEIPT.read_text())
            assert before_upload_failure["phase"] == "dispatching"
            assert "version" not in before_upload_failure
            assert (
                "prepared package is stale; metrics.json differs" in before_upload_failure["error"]
            )
            console = (ART / "worker005_v9_retry_console_20261025.log").read_text()
            assert "Kaggle metadata validation failed:" in console
            assert ".venv/bin/kaggle kernels push" not in console
            assert "successfully pushed" not in console
            assert_protected(before_upload_failure)
        else:
            assert not RECEIPT.exists(), "An attempt receipt exists; never push again"
        run.setup.assert_worker001_unchanged()
        states = {p: json.loads(p.read_text()) for p in STATES}
        previous = states[run.STATE]["jobs"][KIND]
        assert previous["version"] == states[chain.STATE]["jobs"][KIND]["version"] == 8
        source = EXP / f"{EXP.name}_{KIND}.py"
        assert run.file_sha(source) == previous["source_sha256"]
        api = run.KaggleApi()
        api.authenticate()
        target = {"kind": KIND, "kernel": previous["kernel"], "version": 8}
        remote = read_with_deadline(lambda: inspect(target), 90)
        assert remote["matches_latest_version"] and remote["latest_version"] == 8
        assert remote["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
        assert not remote["output_inventory"]["files"]
        assert not remote["output_inventory"]["has_more"]
        if before_upload_failure:
            backup = ART / "worker005_v9_pre_upload_validation_failure_20261025.json"
            assert not backup.exists(), "Local recovery already attempted"
            execution.save(
                backup,
                {
                    **before_upload_failure,
                    "kaggle_push_reached": False,
                    "latest_version_rechecked": remote,
                },
            )
        execution.verify_remote_metadata(KIND, previous["metadata"], 8)
        saved = states[run.STATE]["jobs"][run.KIND]
        assert run.old.observe(api, saved)["status"]["status"] == "COMPLETE"
        proof, proof_sha = read_with_deadline(
            lambda: chain.repair.fetch_json(
                api,
                saved["kernel"],
                saved["version"],
                "artifacts/corpus_saved/verification.json",
                ART / "worker005_v9_input_check_20261025",
            ),
            90,
        )
        assert proof_sha == saved["verification_sha256"]
        assert proof == saved["proof"] and proof["all_files_verified"]
        assert proof["processed_issues"] == 3107 and proof["teacher_examples"] == 1301
        receipt = {
            "authorization": "2026-10-25 user: 005を再実行してください",
            "at_jst": chain.now(),
            "phase": "prepared",
            "kind": KIND,
            "kernel": previous["kernel"],
            "source_version": 8,
            "authorized_target_version": 9,
            "source_inventory": remote,
            "source_sha256": previous["source_sha256"],
            "package_sha256": previous["package_sha256"],
            "metadata": previous["metadata"],
            "verified_input_sha256": proof_sha,
            "retained_processed_issues": 3107,
            "retained_teacher_examples": 1301,
            "partition_tasks": 386,
            "unsaved_v8_tasks_added": False,
            "retry_starts_from_partition_beginning": True,
            "same_failure_may_recur": True,
            "diagnostic_code_changed": False,
            "push_attempted": False,
            "further_retry_authorized": False,
            "recurring_automation": "PAUSED",
            "process_id": os.getpid(),
            "protected_files": protected_files(states[chain.STATE]["jobs"]),
            "protected_jobs": {
                str(p): {k: copy.deepcopy(v) for k, v in s["jobs"].items() if k != KIND}
                for p, s in states.items()
            },
            "other_workers_before": {
                k: run.old.observe(api, v)
                for k, v in states[chain.STATE]["jobs"].items()
                if k.startswith("data_worker_") and k != KIND
            },
        }
        execution.save(RECEIPT, receipt)
        try:
            execution.record(
                {
                    "execution.runner": {
                        "process_id": os.getpid(),
                        "state": "worker005_v9_dispatch",
                        "entrypoint": str(Path(__file__).resolve()),
                        "lock": str(run.LOCK),
                        "heartbeat": str(RECEIPT),
                    }
                }
            )
            metadata = chain.prepare(KIND)
            assert metadata == previous["metadata"]
            assert not any(metadata[k] for k in ("enable_gpu", "enable_tpu", "enable_internet"))
            assert not metadata.get("machine_shape")
            assert (
                run.file_sha(EXP / "kaggle" / KIND / metadata["code_file"])
                == previous["package_sha256"]
            )
            assert_protected(receipt)
            run.note(
                "ユーザーが005の再実行を明示承認。v8の取消・公開出力なし、保存済み入力の"
                "verification SHA、送信パッケージと設定の同一性を確認。CPU・internet無効で"
                "v9を1回実行予定。GPU quota確認はCPUのため対象外。185課題・教師51例は未保存。"
                "[005 v9再実行](artifacts/worker005_v9_retry_20261025.json)",
                "005だけ同一条件v9を1回開始し、001〜004の実行とstateを維持する。",
            )
            receipt.update(phase="dispatching", push_attempted=True, attempt_at_jst=chain.now())
            execution.save(RECEIPT, receipt)
            result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
            match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert match and int(match[1]) == 9, "Uncertain push outcome; never repeat"
            receipt.update(phase="pushed", version=9, pushed_at_jst=chain.now())
            execution.save(RECEIPT, receipt)
            for path, state in states.items():
                old = copy.deepcopy(state["jobs"][KIND])
                state["jobs"][KIND] = {
                    "phase": "running",
                    "version": 9,
                    "kernel": previous["kernel"],
                    "metadata": metadata,
                    "package_sha256": previous["package_sha256"],
                    "source_sha256": previous["source_sha256"],
                    "pushed_at_jst": receipt["pushed_at_jst"],
                    "history": [old],
                    "retry_evidence": str(RECEIPT),
                    "further_retry_authorized": False,
                }
                state.update(at_jst=chain.now(), latest_status_evidence=str(RECEIPT))
                execution.save(path, state)
            assert_protected(receipt)
            execution.event(
                "notebook_started",
                kind=KIND,
                kernel=previous["kernel"],
                version=9,
                metadata=metadata,
            )
            receipt.update(
                phase="started",
                controller_finished_at_jst=chain.now(),
                other_worker_states_and_files_preserved=True,
            )
            execution.save(RECEIPT, receipt)
            execution.record(
                {
                    "execution.jobs.data_worker_005.9.retry_of_version": 8,
                    "execution.jobs.data_worker_005.9.retry_evidence": str(RECEIPT),
                    "execution.corpus_parallel.worker005_v9_retry": str(RECEIPT),
                    "execution.corpus_parallel.current_versions.data_worker_005": 9,
                    "execution.runner.state": "finished",
                    "execution.runner.finished_at_jst": receipt["controller_finished_at_jst"],
                },
                status="running",
            )
            run.note(
                "005だけ同一条件v9を1回開始。担当386課題を再処理し、v8の未保存185課題・"
                "教師51例を加算しない。他4本のstate・ファイル・設定を維持。定期監視PAUSED。"
                "[005 v9再実行](artifacts/worker005_v9_retry_20261025.json)",
                "005 v9の起動ログと新規課題結果を確認する。001〜004を維持する。",
            )
        except Exception as error:
            receipt.update(
                error_type=type(error).__name__, error=str(error)[:1200], attention_required=True
            )
            execution.save(RECEIPT, receipt)
            execution.record({"execution.runner.state": "stopped"})
            raise
    print(json.dumps({"receipt": str(RECEIPT), "version": 9, "at_jst": receipt["pushed_at_jst"]}))


def observe():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["version"] == 9
    api = run.KaggleApi()
    api.authenticate()
    before = run.old.observe(api, receipt)
    execution.verify_remote_metadata(KIND, receipt["metadata"], 9)
    code, stdout, stderr, timed_out = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", receipt["kernel"]], 45
    )
    log_path = ART / "kaggle_data_worker_005_v9_start_20261025.log"
    log_path.write_text(stdout)
    log_path.with_suffix(".stderr").write_text(stderr)
    after = run.old.observe(api, receipt)
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line[line.find("{") :])
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            events.append(event)
    with ExitStack() as stack:
        locks(stack)
        assert_protected(receipt)
        assert not Path(f"/proc/{receipt['process_id']}").exists()
        report = {
            "at_jst": chain.now(),
            "version": 9,
            "before": before,
            "after": after,
            "metadata_verified": True,
            "log": str(log_path),
            "log_sha256": run.file_sha(log_path),
            "log_bytes": log_path.stat().st_size,
            "reader_returncode": code,
            "reader_timed_out": timed_out,
            "last_events": events[-10:],
            "new_task_results_observed": sum(e["stage"] == "task_result" for e in events),
            "other_worker_states_and_files_preserved": True,
            "runner_process_id": receipt["process_id"],
            "runner_process_absent": True,
            "all_three_os_locks_acquired": True,
            "further_retry_authorized": False,
            "other_workers_after": {
                k: run.old.observe(api, v)
                for k, v in json.loads(chain.STATE.read_text())["jobs"].items()
                if k.startswith("data_worker_") and k != KIND
            },
        }
        execution.save(OBSERVATION, report)
        for path in STATES:
            state = json.loads(path.read_text())
            assert state["jobs"][KIND]["version"] == 9
            state["jobs"][KIND].update(
                metadata_verified=True, observation=after, observation_evidence=str(OBSERVATION)
            )
            execution.save(path, state)
        receipt.update(
            metadata_verified=True, observation=after, observation_evidence=str(OBSERVATION)
        )
        execution.save(RECEIPT, receipt)
        assert_protected(receipt)
        execution.record(
            {
                "execution.jobs.data_worker_005.9.startup_observation": str(OBSERVATION),
                "execution.corpus_parallel.latest_observation": str(OBSERVATION),
            }
        )
        run.note(
            f"005 v9を1回開始し、version指定APIで{after['status']['status']}を確認。"
            f"起動ログ{report['log_bytes']} bytes、新規課題結果"
            f"{report['new_task_results_observed']}件。送信metadataを照合。001〜004のstate・"
            "ファイルを維持し、起動プロセス終了と3ロック解放を確認。v8の185課題・教師51例は"
            "未保存として集計から除外。定期監視PAUSED。"
            "[005 v9の起動照合](artifacts/worker005_v9_observation_20261025.json)",
            "005 v9の処理件数と保存出力を確認する。再取消時は自動再実行しない。"
            "001〜004は継続し、各出力の保存後に全ファイルを検証する。",
        )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["execute", "observe", "resume-before-upload"])
    action = parser.parse_args().action
    if action == "resume-before-upload":
        execute(resume_before_upload=True)
    else:
        {"execute": execute, "observe": observe}[action]()
