"""Execute the explicit worker001 v6 retry once, preserving all other workers."""

# ruff: noqa: I001
import argparse
import copy
import json
import os
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_continuation_20261025 as continuation
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker001_v3_20261023 import other_files
from retry_teacher_worker003_v4_20261023 import read_process

chain = continuation.chain
EXP, ART = chain.EXP, chain.ART
KIND = "data_worker_001"
RECEIPT = ART / "worker001_v6_retry_20261025.json"
OBSERVATION = ART / "worker001_v6_observation_20261025.json"
AUTHORIZATION = "2026-10-25 user: 再実行してください (after worker001 v5 cancellation report)"


def docs(message, next_action):
    link = "[001 v6の実行記録](artifacts/worker001_v6_retry_20261025.json)"
    path = EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$", "- 次: " + next_action + " " + link, path.read_text(), count=1, flags=re.M
    )
    path.write_text(text)
    path = EXP / "SESSION_NOTES.md"
    text = re.sub(
        r"(## 現在の作業\n).*?(?=\n## )",
        lambda m: m[1] + "\n- " + message + " " + link + "\n",
        path.read_text(),
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r"(## 次のアクション\n).*?(?=\n## |\Z)",
        lambda m: m[1] + "\n" + next_action + " " + link + "\n",
        text,
        count=1,
        flags=re.S,
    )
    text = text.replace(
        "## コマンドログ\n\n",
        "## コマンドログ\n\n- " + chain.now() + " " + message + " " + link + "\n\n",
        1,
    )
    path.write_text(text)
    path = EXP / "result.md"
    text = re.sub(
        r"(## 次\n).*?(?=\n## |\Z)",
        lambda m: m[1] + "\n" + next_action + " " + link + "\n",
        path.read_text(),
        count=1,
        flags=re.S,
    )
    text = text.replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n- " + chain.now() + " " + message + " " + link + "\n\n",
        1,
    )
    path.write_text(text)


def execute():
    assert not RECEIPT.exists(), "Already attempted; never repeat the push"
    api = KaggleApi()
    api.authenticate()
    with (
        chain.repair.execution.execution_lock(continuation.LOCK),
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        states = {path: json.loads(path.read_text()) for path in (continuation.STATE, chain.STATE)}
        previous = copy.deepcopy(states[continuation.STATE]["jobs"][KIND])
        assert previous["version"] == 5 and previous["phase"] == "cancelled"
        assert states[chain.STATE]["jobs"][KIND]["version"] == 5
        files = other_files(states[continuation.STATE]["jobs"])
        source = EXP / f"{EXP.name}_{KIND}.py"
        plan = json.loads(continuation.PLAN.read_text())
        original = next(item for item in plan["workers"] if item["name"] == KIND)
        assert file_sha(source) == original["source_sha256"]
        target = {"kind": KIND, "kernel": previous["kernel"], "version": 5}
        remote = read_with_deadline(lambda: inspect(target), 90)
        assert remote["matches_latest_version"]
        assert remote["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
        assert (
            not remote["output_inventory"]["files"] and not remote["output_inventory"]["has_more"]
        )
        saved = states[continuation.STATE]["jobs"][continuation.KIND]
        assert continuation.observe(api, saved)["status"]["status"] == "COMPLETE"
        proof, proof_sha = read_with_deadline(
            lambda: chain.repair.fetch_json(
                api,
                saved["kernel"],
                saved["version"],
                "artifacts/corpus_saved/verification.json",
                ART / "worker001_v6_input_check_20261025",
            ),
            90,
        )
        assert proof_sha == saved["verification_sha256"]
        assert proof == saved["proof"] and proof["all_files_verified"]
        others = {
            kind: continuation.observe(api, job)
            for kind, job in states[continuation.STATE]["jobs"].items()
            if kind.startswith("data_worker_") and kind != KIND
        }
        receipt = {
            "authorization": AUTHORIZATION,
            "at_jst": chain.now(),
            "phase": "prepared",
            "kind": KIND,
            "kernel": previous["kernel"],
            "source_version": 5,
            "authorized_target_version": 6,
            "source_inventory": remote,
            "source_sha256": file_sha(source),
            "package_sha256": previous["package_sha256"],
            "metadata": previous["metadata"],
            "verified_input_sha256": proof_sha,
            "retained_processed_issues": 2387,
            "retained_teacher_examples": 1022,
            "partition_tasks": 567,
            "unsaved_v5_tasks_added": False,
            "retry_starts_from_partition_beginning": True,
            "same_failure_may_recur": True,
            "push_attempted": False,
            "further_retry_authorized": False,
            "recurring_automation": "PAUSED",
            "other_workers_before": others,
            "other_worker_files_before": files,
            "other_worker_states_before": {
                str(path): {
                    kind: copy.deepcopy(job) for kind, job in state["jobs"].items() if kind != KIND
                }
                for path, state in states.items()
            },
        }
        chain.repair.execution.save(RECEIPT, receipt)
        try:
            chain.repair.execution.record(
                {
                    "execution.runner": {
                        "process_id": os.getpid(),
                        "state": "worker001_v6_dispatch",
                        "entrypoint": str(Path(__file__).resolve()),
                        "lock": str(continuation.LOCK),
                        "heartbeat": str(RECEIPT),
                    }
                }
            )
            metadata = chain.prepare(KIND)
            assert metadata == previous["metadata"]
            assert not any(metadata[key] for key in ("enable_gpu", "enable_tpu", "enable_internet"))
            assert not metadata.get("machine_shape")
            assert (
                file_sha(EXP / "kaggle" / KIND / metadata["code_file"])
                == previous["package_sha256"]
            )
            assert other_files(states[continuation.STATE]["jobs"]) == files
            receipt.update(phase="dispatching", push_attempted=True, attempt_at_jst=chain.now())
            chain.repair.execution.save(RECEIPT, receipt)
            result = chain.repair.execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
            match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert match and int(match[1]) == 6, "Uncertain push; never repeat automatically"
            receipt.update(phase="pushed", version=6, pushed_at_jst=chain.now())
            chain.repair.execution.save(RECEIPT, receipt)
            for path, state in states.items():
                old = state["jobs"][KIND]
                state["jobs"][KIND] = {
                    "phase": "running",
                    "version": 6,
                    "kernel": previous["kernel"],
                    "metadata": metadata,
                    "package_sha256": previous["package_sha256"],
                    "source_sha256": file_sha(source),
                    "pushed_at_jst": receipt["pushed_at_jst"],
                    "history": [old],
                    "retry_evidence": str(RECEIPT),
                    "further_retry_authorized": False,
                }
                assert all(
                    state["jobs"][kind] == job
                    for kind, job in receipt["other_worker_states_before"][str(path)].items()
                )
                state.update(
                    phase="five_workers_dispatched_controller_finished",
                    at_jst=chain.now(),
                    latest_status_evidence=str(RECEIPT),
                )
                chain.repair.execution.save(path, state)
            assert other_files(states[continuation.STATE]["jobs"]) == files
            chain.repair.execution.event(
                "notebook_started",
                kind=KIND,
                kernel=previous["kernel"],
                version=6,
                metadata=metadata,
            )
            receipt.update(
                phase="started",
                controller_finished_at_jst=chain.now(),
                other_worker_state_preserved=True,
                other_worker_files_preserved=True,
            )
            chain.repair.execution.save(RECEIPT, receipt)
            chain.repair.execution.record(
                {
                    "execution.jobs.data_worker_001.6.retry_of_version": 5,
                    "execution.jobs.data_worker_001.6.retry_evidence": str(RECEIPT),
                    "execution.corpus_parallel.phase": (
                        "five_workers_dispatched_controller_finished"
                    ),
                    "execution.corpus_parallel.worker001_v6_retry": str(RECEIPT),
                    "execution.runner.state": "finished",
                    "execution.runner.finished_at_jst": receipt["controller_finished_at_jst"],
                },
                status="running",
            )
            docs(
                "ユーザーの再実行指示に従い001だけ同一条件v6を1回開始。検証済み入力を維持し、"
                "担当567課題を最初から実行する。v5の未保存14課題・教師2例を加算しない。"
                "CPU・internet無効、他4本のstate・ファイルを維持。原因修復ではなく同条件再実行で、定期監視PAUSED。",
                "001 v6の起動と新規課題結果を確認し、旧v5の取消と区別する。追加retryは行わない。",
            )
        except Exception as error:
            receipt.update(
                error_type=type(error).__name__, error=str(error)[:1200], attention_required=True
            )
            chain.repair.execution.save(RECEIPT, receipt)
            chain.repair.execution.record({"execution.runner.state": "stopped"})
            raise
    print(json.dumps({"receipt": str(RECEIPT), "version": 6, "at_jst": receipt["pushed_at_jst"]}))


def observe():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["version"] == 6
    api = KaggleApi()
    api.authenticate()
    before = continuation.observe(api, receipt)
    chain.repair.execution.verify_remote_metadata(KIND, receipt["metadata"], 6)
    code, stdout, stderr, timed_out = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", receipt["kernel"]], 45
    )
    path = ART / "kaggle_data_worker_001_v6_start_20261025.log"
    path.write_text(stdout)
    path.with_suffix(".stderr").write_text(stderr)
    after = continuation.observe(api, receipt)
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line[line.find("{") :])
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            events.append(event)
    report = {
        "at_jst": chain.now(),
        "before": before,
        "after": after,
        "version": 6,
        "metadata_verified": True,
        "log": str(path),
        "log_sha256": file_sha(path),
        "log_bytes": path.stat().st_size,
        "reader_returncode": code,
        "reader_timed_out": timed_out,
        "last_events": events[-12:],
        "new_task_results_observed": sum(e["stage"] == "task_result" for e in events),
        "further_retry_authorized": False,
    }
    chain.repair.execution.save(OBSERVATION, report)
    with (
        chain.repair.execution.execution_lock(continuation.LOCK),
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        for state_path in (continuation.STATE, chain.STATE):
            state = json.loads(state_path.read_text())
            assert state["jobs"][KIND]["version"] == 6
            assert all(
                state["jobs"][kind] == job
                for kind, job in receipt["other_worker_states_before"][str(state_path)].items()
            )
            state["jobs"][KIND].update(
                metadata_verified=True, observation=after, observation_evidence=str(OBSERVATION)
            )
            if after["status"]["status"] in {"ERROR", "CANCEL_ACKNOWLEDGED"}:
                state["jobs"][KIND]["phase"] = (
                    "failed" if after["status"]["status"] == "ERROR" else "cancelled"
                )
                state["phase"] = "running_with_stopped_worker001"
            chain.repair.execution.save(state_path, state)
        assert other_files(state["jobs"]) == receipt["other_worker_files_before"]
        receipt.update(
            metadata_verified=True, observation=after, observation_evidence=str(OBSERVATION)
        )
        chain.repair.execution.save(RECEIPT, receipt)
        chain.repair.execution.record(
            {"execution.jobs.data_worker_001.6.startup_observation": str(OBSERVATION)}
        )
    print(json.dumps(report, ensure_ascii=False))


def finalize():
    receipt = json.loads(RECEIPT.read_text())
    report = json.loads(OBSERVATION.read_text())
    metrics = json.loads((EXP / "metrics.json").read_text())
    runner = metrics["evidence"]["execution"]["runner"]
    assert runner["state"] == "finished"
    assert not Path(f"/proc/{runner['process_id']}").exists()
    with (
        chain.repair.execution.execution_lock(continuation.LOCK),
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        for path in (continuation.STATE, chain.STATE):
            state = json.loads(path.read_text())
            assert state["jobs"][KIND]["version"] == 6
            assert all(
                state["jobs"][kind] == job
                for kind, job in receipt["other_worker_states_before"][str(path)].items()
            )
        assert other_files(state["jobs"]) == receipt["other_worker_files_before"]
        report.update(
            runner_process_id=runner["process_id"],
            runner_finished=True,
            runner_process_absent=True,
            all_three_os_locks_acquired=True,
            other_worker_states_and_files_preserved=True,
        )
        chain.repair.execution.save(OBSERVATION, report)
        current = report["after"]["status"]["status"]
        message = (
            f"001だけ同一条件v6を1回再実行し、version指定APIで{current}を確認。"
            f"起動ログ{report['log_bytes']} bytes、"
            f"新規task_resultは{report['new_task_results_observed']}件。"
            "元v5の14課題・教師2例は未保存のため加算せず、担当567課題を再処理する。"
            "他4本のstate・送信ファイルを維持し、ローカル起動処理の終了と3つのOSロック解放を確認。"
            "定期監視はPAUSED。"
        )
        next_action = (
            "001 v6の課題処理・保存出力を確認する。再取消時は自動再実行せず原因を調べる。"
            "他4本は継続し、各出力の保存後に全ファイルを検証する。"
        )
        if current in {"ERROR", "CANCEL_ACKNOWLEDGED"}:
            next_action = "001 v6の終了原因を調べる。追加pushは行わず、他4本を維持する。"
        docs(message, next_action)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["execute", "observe", "finalize"])
    {"execute": execute, "observe": observe, "finalize": finalize}[parser.parse_args().action]()
