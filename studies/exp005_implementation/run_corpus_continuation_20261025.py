"""One full preservation followed by five authorized normal continuation versions."""

# ruff: noqa: I001
import argparse
import copy
import json
import os
import re
import subprocess
import time
from pathlib import Path

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from api_deadline import read_with_deadline
from corpus_parallel import parallel_config_digest, partition_corpus_tasks
from data_pipeline import digest, file_sha

EXP, ART = chain.EXP, chain.ART
STATE = ART / "corpus_continuation_run_20261025.json"
LOCK = ART / "corpus_continuation_run_20261025.lock"
LOG = ART / "corpus_continuation_run_20261025.log"
PLAN = ART / "corpus_continuation_plan_20261025.json"
KIND = "corpus_saved_round3"


def save(state, **updates):
    state.update(at_jst=chain.now(), **updates)
    chain.repair.execution.save(STATE, state)


def observe(api, spec):
    row = read_with_deadline(
        lambda: chain.repair.remote_state(api, spec["kernel"], spec["version"]), 90
    )
    assert row["latest_version"] == spec["version"], (
        "Latest version changed; never push automatically"
    )
    return row


def record(state, runner_state):
    chain.repair.execution.record(
        {
            "execution.corpus_parallel.continuation_20261025": str(STATE),
            "execution.corpus_parallel.phase": state["phase"],
            "execution.runner": {
                "process_id": os.getpid(),
                "state": runner_state,
                "entrypoint": str(Path(__file__).resolve()),
                "lock": str(LOCK),
                "heartbeat": str(STATE),
            },
        },
        status="running",
    )


def note(message, next_action):
    chain.documents(message, next_action)
    path = EXP / "README.md"
    path.write_text(
        re.sub(
            r"^- 次:.*$",
            "- 次: " + next_action + "。詳細は[保存検証と並列再開の記録]"
            "(artifacts/corpus_continuation_run_20261025.json)。",
            path.read_text(),
            count=1,
            flags=re.M,
        )
    )


def assert_tests():
    result = (ART / "corpus_continuation_tests_20261025.log").read_text()
    match = re.search(r"(\d+) passed", result)
    assert match and int(match[1]) >= 432 and "FAILED" not in result
    assert "All checks passed!" in (ART / "corpus_continuation_check_20261025.log").read_text()
    assert (
        "experiment validation passed (strict)"
        in (ART / "corpus_continuation_validate_20261025.log").read_text()
    )


def dispatch(api, state, kind, expected_version, previous=None):
    assert kind not in state["jobs"], "This push has already been attempted"
    metadata = chain.prepare(kind)
    if previous:
        assert observe(api, previous)["status"]["status"] == previous["expected_previous_status"]
        assert file_sha(EXP / f"{EXP.name}_{kind}.py") == previous["source_sha256"]
    else:
        read_with_deadline(lambda: chain.repair.ensure_new_kernel(api, metadata), 90)
    state["jobs"][kind] = {
        "phase": "dispatching",
        "kernel": metadata["id"],
        "expected_version": expected_version,
        "push_attempted": True,
        "at_jst": chain.now(),
        "metadata": metadata,
        "package_sha256": file_sha(EXP / "kaggle" / kind / metadata["code_file"]),
        "further_retry_authorized": False,
    }
    save(state)
    result = chain.repair.execution.make("push-kaggle-notebook", "NOTEBOOK=" + kind)
    match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
    assert match and int(match[1]) == expected_version, "Uncertain push; never repeat"
    job = state["jobs"][kind]
    job.update(phase="started", version=expected_version, pushed_at_jst=chain.now())
    save(state)
    chain.repair.execution.event(
        "notebook_started",
        kind=kind,
        kernel=job["kernel"],
        version=expected_version,
        metadata=metadata,
    )
    chain.repair.execution.verify_remote_metadata(kind, metadata, expected_version)
    job.update(metadata_verified=True, observation=observe(api, job))
    save(state)
    if previous:
        parallel = json.loads(chain.STATE.read_text())
        old = parallel["jobs"][kind]
        assert old["version"] == previous["version"]
        parallel["jobs"][kind] = {
            **copy.deepcopy(job),
            "phase": "running",
            "history": [old],
            "continuation_evidence": str(STATE),
        }
        chain.save(parallel, phase="starting_continuation_workers")
    print(
        json.dumps({"stage": "continuation_started", "kind": kind, "version": expected_version}),
        flush=True,
    )


def launch(api):
    assert not STATE.exists(), "Already attempted; inspect without another push"
    assert_tests()
    plan = json.loads(PLAN.read_text())
    state = {
        "authorization": plan["authorization"],
        "plan_sha256": digest(plan),
        "phase": "preflight",
        "jobs": {},
        "recurring_automation": "PAUSED",
        "process_id": os.getpid(),
    }
    for spec in plan["sources"]:
        row = observe(api, spec)
        assert row["status"]["status"] == "COMPLETE"
    for worker in plan["workers"]:
        assert observe(api, worker)["status"]["status"] == worker["expected_previous_status"]
        assert file_sha(EXP / f"{EXP.name}_{worker['name']}.py") == worker["source_sha256"]
    save(state)
    record(state, "corpus_round3_dispatch")
    dispatch(api, state, KIND, 1)
    save(state, phase="waiting_for_preservation")
    record(state, "waiting_for_preservation")
    note(
        "新しい保存用NotebookをCPU・internet無効・固定Dockerで1回開始。既存統合出力と4本の新出力を全件検証後、001を含む未処理課題を5本で再開する。定期監視はPAUSED",
        "保存検証receiptと課題IDを照合し、検証成功後に承認済みの5本を各1回開始する",
    )


def verify_and_activate(api, state):
    plan = json.loads(PLAN.read_text())
    assert digest(plan) == state["plan_sha256"]
    job = state["jobs"][KIND]
    destination = ART / "corpus_continuation_verified_20261025"

    def fetch(name):
        return read_with_deadline(
            lambda: chain.repair.fetch_json(
                api, job["kernel"], job["version"], "artifacts/corpus_saved/" + name, destination
            ),
            90,
        )

    proof, proof_sha = fetch("verification.json")
    partitions, partition_sha = fetch("partitions.json")
    expected_receipts = [
        {
            "name": spec["name"],
            "kernel": spec["kernel"],
            "version": spec["version"],
            "manifest_sha256": spec["manifest_sha256"],
            "processed_issues": len(spec["task_ids"]),
            "teacher_examples": spec["teacher_examples"],
        }
        for spec in plan["sources"]
    ]
    assert proof["all_files_verified"] and proof["merge_plan_sha256"] == digest(plan)
    assert [
        {k: row[k] for k in expected_receipts[0]} for row in proof["source_receipts"]
    ] == expected_receipts
    assert (
        proof["verified_files"]
        == sum(r["verified_files"] for r in proof["source_receipts"]) + len(plan["sources"]) + 8
    )
    assert proof["processed_issues"] == 2387 and proof["teacher_examples"] == 1022
    assert proof["remaining_issues"] == 2832 and proof["worker_task_counts"] == [
        567,
        567,
        566,
        566,
        566,
    ]
    assert proof["partitions_sha256"] == partition_sha
    consumer = proof["consumer_plan"]
    assert proof["plan_sha256"] == digest(consumer) == partitions["plan_sha256"]
    assert consumer == {
        "source_manifest_sha256": proof["manifest_sha256"],
        "processed_issues": 2387,
        "expected_issues": 5219,
        "teacher_examples": 1022,
        "worker_count": 5,
        "merge_plan_sha256": digest(plan),
    }
    old = json.loads(
        (
            ART / "corpus_parallel_saved_v1_20261023/artifacts/corpus_saved/partitions.json"
        ).read_text()
    )
    ordered = old["retained_tasks"] + [
        issue for group in old["groups"] for issue in group["task_ids"]
    ]
    assert digest(ordered) == old["task_order_sha256"]
    retained = {issue for spec in plan["sources"] for issue in spec["task_ids"]}
    expected = partition_corpus_tasks(
        [{"instance_id": issue} for issue in ordered],
        [issue for issue in ordered if issue in retained],
        5,
    )
    assert partitions == {
        **expected,
        "source_manifest_sha256": proof["manifest_sha256"],
        "plan_sha256": proof["plan_sha256"],
    }
    assert observe(api, job)["status"]["status"] == "COMPLETE"
    config = chain.repair.execution.config()
    entry = config["external_data"]["corpus_parallel"]
    old_kernel = config["runtime"]["kaggle"][entry["preservation_kind"]]["kernel_id"]
    entry.update(
        plan=consumer,
        plan_sha256=digest(consumer),
        verification_sha256=proof_sha,
        partitions_sha256=partition_sha,
        preservation_kind=KIND,
    )
    entry["consumer_config_sha256"] = parallel_config_digest(config)
    for spec in plan["workers"]:
        kind = spec["name"]
        frozen = yaml.safe_load(
            (ART / "corpus_continuation_previous_20261025" / f"{kind}.yaml").read_text()
        )
        assert parallel_config_digest(frozen) == entry["consumer_config_sha256"]
        runtime = config["runtime"]["kaggle"][kind]
        runtime["kernel_sources"] = [
            job["kernel"] if source == old_kernel else source
            for source in runtime["kernel_sources"]
        ]
        asset = EXP / "assets" / f"corpus_{kind}_continuation_20261025.yaml"
        runtime["bootstrap_files"] = [f"{EXP.name}_{kind}.py"]
        runtime["bootstrap_dependency_files"] = [
            {
                "source": str(asset.relative_to(chain.repair.execution.ROOT)),
                "destination": "config.yaml",
            }
        ]
        frozen["external_data"]["corpus_parallel"] = copy.deepcopy(entry)
        frozen["runtime"]["kaggle"][kind] = copy.deepcopy(runtime)
        asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
        assert file_sha(EXP / f"{EXP.name}_{kind}.py") == spec["source_sha256"]
    chain.repair.execution.write_config(config)
    job.update(
        phase="verified",
        proof=proof,
        verification_sha256=proof_sha,
        partitions_sha256=partition_sha,
    )
    save(
        state,
        phase="verified_preparing_workers",
        retained_processed_issues=2387,
        remaining_issues=2832,
        retained_teacher_examples=1022,
        partition_counts=proof["worker_task_counts"],
    )
    record(state, "preparing_continuation_workers")
    note(
        "Kaggle上で保存出力の全ファイル・課題契約・教師集計を検証し、未処理課題の重複・欠落のない5分割を確認。保存済み件数は一度だけ引き継ぐ",
        "検証済み設定で5本を各1回開始し、起動ログと担当課題件数を照合する",
    )


def continue_run(api):
    state = json.loads(STATE.read_text())
    assert state["phase"] == "waiting_for_preservation" and set(state["jobs"]) == {KIND}
    save(state, process_id=os.getpid())
    record(state, "waiting_for_preservation")
    deadline = time.monotonic() + 12 * 3600
    errors = 0
    while time.monotonic() < deadline:
        try:
            row = observe(api, state["jobs"][KIND])
        except (TimeoutError, OSError) as error:
            errors += 1
            save(state, read_errors=errors, last_read_error=type(error).__name__)
            if errors >= 5:
                raise RuntimeError("Repeated status read errors; progress unconfirmed") from None
            time.sleep(45)
            continue
        errors = 0
        state["jobs"][KIND]["observation"] = row
        save(state)
        status = row["status"]["status"]
        if status == "COMPLETE":
            break
        if status not in {"RUNNING", "QUEUED", "PENDING"}:
            raise RuntimeError(f"Preservation v1 ended with {status}; no automatic retry")
        time.sleep(45)
    else:
        raise RuntimeError("Preservation observation window ended; no cancellation")
    verify_and_activate(api, state)
    # These checks now use the verified consumer configuration, not a placeholder SHA.
    for target in ("check-exp", "test-exp", "validate-exp"):
        result = chain.repair.execution.make(target)
        (ART / f"corpus_continuation_active_{target}_20261025.log").write_text(
            result.stdout + result.stderr
        )
    plan = json.loads(PLAN.read_text())
    for spec in plan["workers"]:
        dispatch(api, state, spec["name"], spec["version"] + 1, previous=spec)
    save(
        state,
        phase="five_workers_started_controller_finished",
        controller_finished_at_jst=chain.now(),
    )
    record(state, "finished")
    parallel = json.loads(chain.STATE.read_text())
    chain.save(
        parallel,
        phase=state["phase"],
        continuation_evidence=str(STATE),
        retained_processed_issues=2387,
        retained_teacher_examples=1022,
        remaining_issues=2832,
        partition_counts=state["partition_counts"],
    )
    note(
        "保存出力の全ファイル検証を終え、未処理課題の教師生成を5本で再開。起動用の単発処理は正常終了。定期監視はPAUSED",
        "5本の最新version別起動ログと新規課題件数を確認し、保存済み分は全体へ一度だけ加算する",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["launch", "continue"])
    parser.add_argument("--detach", action="store_true")
    args = parser.parse_args()
    if args.detach:
        assert args.action == "continue"
        with LOG.open("a") as stream:
            child = subprocess.Popen(
                ["uv", "run", "python", str(Path(__file__).resolve()), "continue"],
                cwd=chain.repair.execution.ROOT,
                env=chain.repair.execution.ENV,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        print(json.dumps({"process_id": child.pid, "state": str(STATE), "log": str(LOG)}))
        return
    with (
        chain.repair.execution.execution_lock(LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        api = KaggleApi()
        api.authenticate()
        try:
            (launch if args.action == "launch" else continue_run)(api)
        except Exception as error:
            if STATE.exists():
                state = json.loads(STATE.read_text())
                save(
                    state, phase="blocked", error_type=type(error).__name__, error=str(error)[:1200]
                )
                record(state, "stopped")
            raise


if __name__ == "__main__":
    main()
