"""Confirm worker001 cancellation and prepare an identical retry without pushing."""

# chain initializes experiment imports.
# ruff: noqa: I001
import copy
import argparse
import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from retry_teacher_worker003_v4_20261023 import read_process
from inspect_output_inventory import inspect
from api_deadline import read_with_deadline
from data_pipeline import file_sha

KIND = "data_worker_001"
REPORT = chain.ART / "worker001_v2_cancellation_20261023.json"


def main():
    assert not REPORT.exists(), "Preserve the existing observation"
    state = json.loads(chain.STATE.read_text())
    job = state["jobs"][KIND]
    assert job["version"] == 2
    target = {"kind": KIND, "kernel": job["kernel"], "version": 2}
    before = read_with_deadline(lambda: inspect(target), 90)
    assert before["matches_latest_version"]
    api = KaggleApi()
    api.authenticate()
    others = {}
    for kind, row in state["jobs"].items():
        if kind.startswith("data_worker_") and kind != KIND:
            others[kind] = read_with_deadline(
                lambda row=row: chain.repair.remote_state(api, row["kernel"], row["version"]), 90
            )
    result, stdout, stderr, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
    )
    log = chain.ART / "kaggle_data_worker_001_v2_cancel_20261023.log"
    log.write_text(stdout)
    log.with_suffix(".stderr").write_text(stderr)
    after = read_with_deadline(lambda: inspect(target), 90)
    assert after["matches_latest_version"]
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            events.append(event)
    report = {
        "at_jst": chain.now(),
        "kind": KIND,
        "source_version": 2,
        "user_report": "001を誤ってキャンセルしてしまったようです",
        "before": before,
        "after": after,
        "other_workers": others,
        "log": {
            "path": str(log),
            "sha256": file_sha(log),
            "bytes": log.stat().st_size,
            "reader_timed_out": timeout,
            "reader_returncode": result,
            "events": events,
            "new_task_results_observed": sum(e["stage"] == "task_result" for e in events),
        },
        "remote_mutations": False,
        "additional_retry_authorized": False,
    }
    chain.repair.execution.save(REPORT, report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    if after["version_status"]["status"] != "CANCEL_ACKNOWLEDGED":
        return
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(chain.ART / "execution.lock"),
    ):
        assert json.loads(chain.STATE.read_text())["jobs"] == state["jobs"]
        previous = copy.deepcopy(state["jobs"])
        state["jobs"][KIND].update(
            phase="cancelled_by_user",
            observation=after,
            cancellation_evidence=str(REPORT),
            additional_retry_authorized=False,
        )
        chain.save(state, phase="four_workers_with_worker001_cancelled")
        chain.repair.execution.record(
            {
                "execution.jobs.data_worker_001.2.outcome": "cancelled_by_user",
                "execution.jobs.data_worker_001.2.cancellation_evidence": str(REPORT),
                "execution.corpus_parallel.phase": state["phase"],
            }
        )
        inventory = after["output_inventory"]
        if not inventory["files"] and not inventory["has_more"]:
            sent = json.loads((chain.ART / "input_verification_retries_20261023.json").read_text())[
                "jobs"
            ][KIND]
            source = chain.EXP / f"{chain.EXP.name}_{KIND}.py"
            assert file_sha(source) == sent["source_sha256"]
            other_packages = {
                str(chain.EXP / "kaggle" / kind / row["metadata"]["code_file"]): file_sha(
                    chain.EXP / "kaggle" / kind / row["metadata"]["code_file"]
                )
                for kind, row in previous.items()
                if kind.startswith("data_worker_") and kind != KIND
            }
            metadata = chain.prepare(KIND)
            package = chain.EXP / "kaggle" / KIND / metadata["code_file"]
            assert metadata == job["metadata"] == sent["metadata"]
            assert file_sha(package) == sent["package_sha256"]
            assert all(file_sha(Path(path)) == sha for path, sha in other_packages.items())
            report["retry_candidate"] = {
                "version": 3,
                "same_package_as_v2": True,
                "source_sha256": file_sha(source),
                "package_sha256": file_sha(package),
                "metadata": metadata,
                "other_packages_unchanged": True,
            }
        assert all(state["jobs"][kind] == row for kind, row in previous.items() if kind != KIND)
        report["other_worker_state_preserved"] = True
        chain.repair.execution.save(REPORT, report)
        chain.documents(
            "001 v2はユーザー申告に対応して取消確定を確認。他4本の実行を維持。定期監視PAUSED",
            "[001 v2の取消・出力確認](artifacts/worker001_v2_cancellation_20261023.json)を参照し、"
            "001だけの追加実行をユーザー判断後に進める",
        )
    print(
        json.dumps(
            {"report": str(REPORT), "candidate": report.get("retry_candidate", {})},
            ensure_ascii=False,
        )
    )


def record_summary():
    report = json.loads(REPORT.read_text())
    tasks = [row for row in report["log"]["events"] if row["stage"] == "task_result"]
    assert len({row["instance_id"] for row in tasks}) == len(tasks)
    assert report["after"]["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
    assert not report["after"]["output_inventory"]["files"]
    summary = {
        "processed_in_log": len(tasks),
        "allocated_tasks": 863,
        "teacher_examples_in_log": sum(row["teacher_examples"] for row in tasks),
        "published_output_files": 0,
        "recoverable_new_tasks_verified": 0,
        "retry_starts_from_partition_beginning": True,
        "retry_candidate_version": report["retry_candidate"]["version"],
        "evidence": str(REPORT),
        "additional_retry_authorized": False,
    }
    report["summary"] = summary
    chain.repair.execution.save(REPORT, report)
    chain.repair.execution.record(
        {"execution.jobs.data_worker_001.2.cancellation_summary": summary}
    )
    chain.documents(
        "001 v2の取消確定、94課題の結果ログ、公開出力なしを確認。途中成果の引き継ぎは未成立。"
        "同一条件の001 v3を準備済み・追加実行判断待ち。他4本はRUNNING表示、定期監視PAUSED",
        "[001の取消確認](artifacts/worker001_v2_cancellation_20261023.json)に基づき、"
        "承認後に001だけ同一条件のv3を1回実行する。担当863課題は最初からとなる",
    )
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record-summary", action="store_true")
    record_summary() if parser.parse_args().record_summary else main()
