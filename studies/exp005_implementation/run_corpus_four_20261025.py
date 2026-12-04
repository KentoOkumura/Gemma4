"""One approved preservation and four repaired continuations; never dispatch worker001."""

# Imports initialize the experiment helpers.
# ruff: noqa: I001
import argparse
import copy
import json
import os
import re
import subprocess
import time
from pathlib import Path

import jupytext
import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

import build_corpus_four_20261025 as setup
import build_experiment as build
import run_corpus_continuation_20261025 as old
from api_deadline import read_with_deadline
from corpus_parallel import parallel_config_digest
from data_pipeline import digest, file_sha

EXP, ART = old.EXP, old.ART
KIND, PLAN = setup.KIND, setup.PLAN
STATE = ART / "corpus_four_run_20261025.json"
LOCK = ART / "corpus_four_run_20261025.lock"
LOG = ART / "corpus_four_run_20261025.log"
WORKERS = tuple(f"data_worker_{n:03d}" for n in range(2, 6))


def save(state, **updates):
    state.update(at_jst=old.chain.now(), **updates)
    old.chain.repair.execution.save(STATE, state)
    setup.assert_worker001_unchanged()


def record(state, runner):
    old.chain.repair.execution.record(
        {
            "execution.corpus_parallel.four_worker_continuation_20261025": str(STATE),
            "execution.corpus_parallel.phase": state["phase"],
            "execution.runner": {
                "process_id": os.getpid(),
                "state": runner,
                "entrypoint": str(Path(__file__).resolve()),
                "lock": str(LOCK),
                "heartbeat": str(STATE),
            },
        },
        status="running",
    )


def note(message, next_action):
    link = "[001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)"
    text_message = old.chain.now() + " " + message + " " + link
    for filename, current, next_header, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / filename
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + text_message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {next_header}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + " " + link + "\n",
            text,
            count=1,
            flags=re.S,
        )
        heading = f"## {history}\n\n"
        path.write_text(text.replace(heading, heading + "- " + text_message + "\n\n", 1))
    path = EXP / "README.md"
    path.write_text(
        re.sub(
            r"^- 次:.*$", "- 次: " + next_action + " " + link, path.read_text(), count=1, flags=re.M
        )
    )


def assert_tests():
    tests = (ART / "corpus_four_tests_20261025.log").read_text()
    match = re.search(r"(\d+) passed", tests)
    assert match and int(match[1]) >= 468 and "FAILED" not in tests
    assert "All checks passed!" in (ART / "corpus_four_check_20261025.log").read_text()
    assert (
        "experiment validation passed (strict)"
        in (ART / "corpus_four_validate_20261025.log").read_text()
    )


def dispatch(api, state, kind, version, previous=None):
    assert kind in (KIND, *WORKERS) and kind not in state["jobs"]
    setup.assert_worker001_unchanged()
    metadata = old.chain.prepare(kind)
    if previous:
        assert kind in WORKERS
        assert old.observe(api, previous)["status"]["status"] == "COMPLETE"
    else:
        assert kind == KIND
        read_with_deadline(lambda: old.chain.repair.ensure_new_kernel(api, metadata), 90)
    job = {
        "phase": "dispatching",
        "kernel": metadata["id"],
        "expected_version": version,
        "push_attempted": True,
        "further_retry_authorized": False,
        "metadata": metadata,
        "source_sha256": file_sha(EXP / f"{EXP.name}_{kind}.py"),
        "package_sha256": file_sha(EXP / "kaggle" / kind / metadata["code_file"]),
    }
    state["jobs"][kind] = job
    save(state)
    result = old.chain.repair.execution.make("push-kaggle-notebook", "NOTEBOOK=" + kind)
    match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
    assert match and int(match[1]) == version, "Uncertain push outcome; never repeat"
    job.update(phase="started", version=version, pushed_at_jst=old.chain.now())
    save(state)
    old.chain.repair.execution.event(
        "notebook_started", kind=kind, kernel=job["kernel"], version=version, metadata=metadata
    )
    old.chain.repair.execution.verify_remote_metadata(kind, metadata, version)
    job.update(metadata_verified=True, observation=old.observe(api, job))
    save(state)
    if previous:
        parallel = json.loads(old.chain.STATE.read_text())
        previous_job = parallel["jobs"][kind]
        assert previous_job["version"] == previous["version"]
        parallel["jobs"][kind] = {
            **copy.deepcopy(job),
            "phase": "running",
            "history": [previous_job],
            "continuation_evidence": str(STATE),
        }
        old.chain.save(parallel, phase="starting_four_repaired_workers")
        setup.assert_worker001_unchanged()
    print(
        json.dumps({"stage": "four_worker_started", "kind": kind, "version": version}), flush=True
    )


def launch(api):
    assert not STATE.exists(), "A dispatch receipt already exists; do not resend"
    assert_tests()
    plan = json.loads(PLAN.read_text())
    setup.assert_worker001_unchanged()
    preflight = {
        "at_jst": old.chain.now(),
        "sources": {},
        "worker001": old.observe(api, plan["active_worker"]),
    }
    for spec in plan["sources"]:
        row = old.observe(api, spec)
        assert row["status"]["status"] == "COMPLETE"
        prefix = "artifacts/corpus_saved/" if spec["name"] == "base2387" else "artifacts/corpus/"
        name = "verification.json" if spec["name"] == "base2387" else "input_manifest.json"
        document, sha = read_with_deadline(
            lambda spec=spec, prefix=prefix, name=name: old.chain.repair.fetch_json(
                api,
                spec["kernel"],
                spec["version"],
                prefix + name,
                ART / "corpus_four_preflight_20261025" / spec["name"],
            ),
            90,
        )
        if name == "verification.json":
            expected = json.loads((setup.PREVIOUS / "config.json").read_text())
            assert sha == expected["external_data"]["corpus_parallel"]["verification_sha256"]
            assert document["all_files_verified"]
            assert document["manifest_sha256"] == spec["manifest_sha256"]
        else:
            assert sha == spec["manifest_sha256"]
        preflight["sources"][spec["name"]] = {
            "observation": row,
            "document": name,
            "document_sha256": sha,
            "manifest_sha256": spec["manifest_sha256"],
        }
    old.chain.repair.execution.save(ART / "corpus_four_preflight_20261025.json", preflight)
    state = {
        "authorization": plan["authorization"],
        "plan_sha256": digest(plan),
        "phase": "preflight",
        "jobs": {},
        "recurring_automation": "PAUSED",
        "process_id": os.getpid(),
    }
    save(state)
    record(state, "preservation_dispatch")
    dispatch(api, state, KIND, 1)
    save(state, phase="waiting_for_preservation")
    record(state, "waiting_for_preservation")
    note(
        "001 v6を維持し、既存統合出力と他4本の保存出力を全ファイル検証するCPU Notebookを"
        "1回開始。internet無効、GPU不要。定期監視PAUSED。",
        "公開receiptのSHA・全ファイル検証・001との割当の非重複を確認後、承認済み4本を各1回開始する。",
    )


def activate(api, state):
    plan = json.loads(PLAN.read_text())
    assert digest(plan) == state["plan_sha256"]
    job = state["jobs"][KIND]
    assert old.observe(api, job)["status"]["status"] == "COMPLETE"
    destination = ART / "corpus_four_verified_20261025"

    def fetch(name):
        return read_with_deadline(
            lambda: old.chain.repair.fetch_json(
                api, job["kernel"], job["version"], "artifacts/corpus_saved/" + name, destination
            ),
            90,
        )

    proof, proof_sha = fetch("verification.json")
    partitions, partition_sha = fetch("partitions.json")
    assert proof["all_files_verified"] and proof["merge_plan_sha256"] == digest(plan)
    keys = ("name", "kernel", "version", "manifest_sha256", "processed_issues", "teacher_examples")
    expected_receipts = [
        {
            **{k: spec[k] for k in keys if k != "processed_issues"},
            "processed_issues": len(spec["task_ids"]),
        }
        for spec in plan["sources"]
    ]
    assert [{k: r[k] for k in keys} for r in proof["source_receipts"]] == expected_receipts
    assert (
        proof["verified_files"]
        == sum(r["verified_files"] for r in proof["source_receipts"]) + len(plan["sources"]) + 8
    )
    assert (
        proof["processed_issues"],
        proof["teacher_examples"],
        proof["reserved_issues"],
        proof["remaining_issues"],
    ) == (3107, 1301, 567, 1545)
    assert proof["worker_task_counts"] == [387, 386, 386, 386]
    consumer = {
        "source_manifest_sha256": proof["manifest_sha256"],
        "processed_issues": 3107,
        "expected_issues": 5219,
        "teacher_examples": 1301,
        "worker_count": 4,
        "merge_plan_sha256": digest(plan),
        "reserved_tasks": plan["reserved_tasks"],
    }
    assert proof["consumer_plan"] == consumer
    assert proof["plan_sha256"] == digest(consumer)
    assert proof["partitions_sha256"] == partition_sha
    expected = json.loads((ART / "corpus_four_expected_partitions_20261025.json").read_text())
    assert partitions == {
        **expected,
        "source_manifest_sha256": proof["manifest_sha256"],
        "plan_sha256": digest(consumer),
    }
    setup.assert_worker001_unchanged()
    config = old.chain.repair.execution.config()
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
    fix = json.loads((ART / "task_input_validation_repair_20261025.json").read_text())
    for index, spec in enumerate(plan["workers"]):
        kind = spec["name"]
        assert kind == WORKERS[index]
        frozen = yaml.safe_load((setup.PREVIOUS / f"{kind}.yaml").read_text())
        assert parallel_config_digest(frozen) == entry["consumer_config_sha256"]
        runtime = config["runtime"]["kaggle"][kind]
        runtime["kernel_sources"] = [
            job["kernel"] if s == old_kernel else s for s in runtime["kernel_sources"]
        ]
        asset = EXP / "assets" / f"corpus_{kind}_four_20261025.yaml"
        runtime["bootstrap_files"] = [f"{EXP.name}_{kind}.py"]
        runtime["bootstrap_dependency_files"] = [
            {"source": str(asset.relative_to(setup.ROOT)), "destination": "config.yaml"}
        ]
        frozen["external_data"]["corpus_parallel"] = copy.deepcopy(entry)
        frozen["runtime"]["kaggle"][kind] = copy.deepcopy(runtime)
        asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
        candidate = fix["candidates"][kind]
        source_path = Path(candidate["source"])
        assert file_sha(source_path) == candidate["source_sha256"]
        assert file_sha(EXP / f"{EXP.name}_{kind}.py") == spec["source_sha256"]
        source = setup.replace_functions(
            source_path.read_text(),
            (EXP / "corpus_parallel.py").read_text(),
            ["partition_corpus_tasks", "select_corpus_partition"],
        )
        old_call = f"select_corpus_partition(PARTITION_CONFIG, SPLIT, {index + 1})"
        assert source.count(old_call) == 1
        source = source.replace(
            old_call, f"select_corpus_partition(PARTITION_CONFIG, SPLIT, {index})"
        )
        build.write_notebook(kind, [source])
        path = EXP / f"{EXP.name}_{kind}.py"
        jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    old.chain.repair.execution.write_config(config)
    job.update(
        phase="verified",
        verification_sha256=proof_sha,
        partitions_sha256=partition_sha,
        proof=proof,
    )
    save(
        state,
        phase="verified_preparing_workers",
        retained_processed_issues=3107,
        retained_teacher_examples=1301,
        reserved_issues=567,
        remaining_issues=1545,
        partition_counts=[387, 386, 386, 386],
    )
    record(state, "preparing_four_workers")
    note(
        "保存出力の全ファイル検証と課題契約・集計・manifest SHA照合が完了。"
        "保存済み3107課題を一度だけ継承し、001の567課題を除いた1545課題を4本へ割り当てた。",
        "検証済みの設定と入力検証修正版で002〜005を各1回開始する。001は維持する。",
    )


def continue_run(api):
    state = json.loads(STATE.read_text())
    assert state["phase"] == "waiting_for_preservation"
    save(state, process_id=os.getpid())
    record(state, "waiting_for_preservation")
    deadline = time.monotonic() + 12 * 3600
    read_errors = 0
    while time.monotonic() < deadline:
        try:
            row = old.observe(api, state["jobs"][KIND])
        except (TimeoutError, OSError) as error:
            read_errors += 1
            save(state, read_errors=read_errors, last_read_error=type(error).__name__)
            if read_errors >= 5:
                raise RuntimeError("Repeated read errors; progress unconfirmed") from None
            time.sleep(45)
            continue
        read_errors = 0
        state["jobs"][KIND]["observation"] = row
        save(state)
        status = row["status"]["status"]
        if status == "COMPLETE":
            break
        if status not in {"RUNNING", "QUEUED", "PENDING"}:
            raise RuntimeError(f"Preservation ended with {status}; no automatic retry")
        time.sleep(45)
    else:
        raise RuntimeError("Preservation observation window ended")
    activate(api, state)
    for target in ("check-exp", "test-exp", "validate-exp"):
        result = old.chain.repair.execution.make(target)
        (ART / f"corpus_four_active_{target}_20261025.log").write_text(
            result.stdout + result.stderr
        )
    for spec in json.loads(PLAN.read_text())["workers"]:
        dispatch(api, state, spec["name"], spec["version"] + 1, spec)
    save(
        state,
        phase="four_workers_started_controller_finished",
        controller_finished_at_jst=old.chain.now(),
    )
    record(state, "finished")
    parallel = json.loads(old.chain.STATE.read_text())
    old.chain.save(
        parallel,
        phase=state["phase"],
        continuation_evidence=str(STATE),
        retained_processed_issues=3107,
        retained_teacher_examples=1301,
        remaining_issues=1545,
        reserved_issues=567,
        partition_counts=[387, 386, 386, 386],
    )
    setup.assert_worker001_unchanged()
    note(
        "全ファイル検証後、入力検証修正版の002〜005を4本並列で再開。"
        "001 v6の担当・実行・送信済みファイル・設定・stateを維持。"
        "単発の起動処理は終了し、定期監視PAUSED。",
        "最新version別の起動ログと新規課題件数を照合する。保存済み3107課題を一度だけ加算し、001担当分は未保存のまま区別する。",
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
                cwd=setup.ROOT,
                env=old.chain.repair.execution.ENV,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        print(json.dumps({"process_id": child.pid, "state": str(STATE), "log": str(LOG)}))
        return
    with (
        old.chain.repair.execution.execution_lock(LOCK),
        old.chain.repair.execution.execution_lock(ART / "execution.lock"),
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
