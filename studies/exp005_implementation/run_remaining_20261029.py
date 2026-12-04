"""Start four authorized new continuations once, preserving all earlier versions."""

# ruff: noqa: I001
import argparse
import json
import os
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import build_remaining_20261029 as setup
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from record_audits_20261026 import log_events
from retry_teacher_worker003_v4_20261023 import read_process

EXP, ART, execution = setup.EXP, setup.ART, setup.execution
chain = setup.previous.run.old.chain
STATE = ART / "teacher_remaining_run_20261029.json"


def save(state, **updates):
    state.update(at_jst=chain.now(), **updates)
    execution.save(STATE, state)


def record(state):
    hydrus = json.loads((ART / "hydrus_v2_outcome_20261029.json").read_text())
    execution.record(
        {
            "execution.corpus_parallel.latest_observation": str(STATE),
            "execution.corpus_parallel.phase": state["phase"],
            "execution.corpus_parallel.remaining_continuation_20261029": {
                "state": str(STATE),
                "plan": str(setup.PLAN_PATH),
                "saved_processed_issues": 4518,
                "saved_teacher_examples": 1865,
                "remaining_issues": 701,
                "active_assignment_issues": 698,
                "reserved_issues": 3,
                "jobs": {
                    k: {
                        field: job.get(field)
                        for field in (
                            "kernel",
                            "version",
                            "phase",
                            "assigned_issues",
                            "pushed_at_jst",
                            "source_sha256",
                            "package_sha256",
                            "metadata_verified",
                            "latest",
                        )
                    }
                    for k, job in state["jobs"].items()
                },
                "automation_status": "PAUSED",
            },
            "execution.hydrus_repair_20261029.latest_outcome": str(
                ART / "hydrus_v2_outcome_20261029.json"
            ),
            "execution.hydrus_repair_20261029.diagnostic": {
                "kernel": hydrus["observation"]["kernel"],
                "version": 2,
                "status": hydrus["observation"]["version_status"],
                "observed_at_jst": hydrus["at_jst"],
                "diagnostic_complete_in_log": hydrus["diagnostic_complete_in_log"],
                "tasks_from_log": hydrus["tasks_from_log"],
                "saved_proof_verified": hydrus["saved_proof_verified"],
                "cancellation_direct_cause": "unconfirmed",
                "further_retry_authorized": False,
                "evidence": str(ART / "hydrus_v2_outcome_20261029.json"),
            },
            "execution.runner": {
                "process_id": state["launcher_pid"],
                "state": state["phase"],
                "entrypoint": str(Path(__file__).resolve()),
                "lock": str(ART / "execution.lock"),
                "heartbeat": str(STATE),
            },
        },
        status="running",
    )


def notes(state):
    link = "[独立した698課題の並列継続](artifacts/teacher_remaining_run_20261029.json)"
    message = (
        f"{state['at_jst']} 保存検証済み4518課題・教師1865例を保持し、独立した698課題を"
        "175/175/174/174件で新4本へ割り当てた。Hydrus590/591/593の3課題は未処理のまま保持。"
        "診断v2では3課題とも空パッチの必須失敗と正解パッチの全テスト成功をログで確認したが、"
        "Kaggle側で取消・公開出力なし。取消の直接原因は未確定。"
        f"今回の継続工程: {state['phase']}。元workerの出力・source・versionを維持。 " + link
    )
    next_action = (
        "新4本のversion別ログ・新規課題結果・公開出力を確認する。"
        "Hydrus3課題は未処理のまま、診断v2の取消と保存失敗を調査する。"
        "保存済み4518件は一度だけ加算し、未保存ログを成果へ混ぜない。定期監視PAUSED。 " + link
    )
    for name, current, next_header, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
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
        text = text.replace(f"## {history}\n", f"## {history}\n\n- {message}\n", 1)
        path.write_text(text)
    readme = EXP / "README.md"
    readme.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
    )


def assert_local(plan):
    assert all(file_sha(Path(p)) == sha for p, sha in plan["protected_source_files"].items())
    entry, partition = setup.build_plan()
    assert entry["plan_sha256"] == plan["entry"]["plan_sha256"]
    assert partition == plan["partition"]
    assert execution.config()["external_data"]["dependency_kaggle_cpu_slots"] >= 5
    for target in ("check-exp", "test-exp", "validate-exp"):
        text = (ART / f"teacher_remaining_{target}_20261029.log").read_text()
        assert text.strip() and "FAILED" not in text and "Traceback" not in text
        if target == "test-exp":
            assert "496 passed" in text


def launch(api, plan):
    assert not STATE.exists(), "Dispatch already attempted; do not repeat"
    assert_local(plan)
    prior = json.loads((ART / "teacher_remaining_run_20261026.json").read_text())
    specs = list(prior["jobs"].values())
    specs.append(json.loads((ART / "corpus_verify_round6_run_20261029.json").read_text()))
    observations = []
    for spec in specs:
        row = read_with_deadline(lambda spec=spec: inspect(spec), 90)
        assert row["matches_latest_version"]
        assert row["version_status"]["status"] in {"COMPLETE", "CANCEL_ACKNOWLEDGED"}
        observations.append(row)
    state = {
        "authorization": plan["entry"]["plan"]["authorization"],
        "launcher_pid": os.getpid(),
        "phase": "preparing_four_workers",
        "jobs": {},
        "plan": str(setup.PLAN_PATH),
        "plan_sha256": plan["entry"]["plan_sha256"],
        "source_observations": observations,
        "protected_sources_unchanged": True,
        "automation_status": "PAUSED",
        "additional_retry_authorized": False,
    }
    save(state)
    record(state)
    notes(state)
    for index, kind in enumerate(setup.KINDS):
        metadata = chain.prepare(kind)
        assert metadata["id"] == f"kentookumura/exp005-teacher-round6-{index + 1:03d}"
        assert metadata["model_sources"] == []
        assert not metadata["enable_gpu"] and not metadata["enable_internet"]
        assert not metadata.get("machine_shape")
        assert plan["entry"]["plan"]["verification_kernel"] in metadata["kernel_sources"]
        read_with_deadline(
            lambda metadata=metadata: chain.repair.ensure_new_kernel(api, metadata), 90
        )
        job = {
            "kind": kind,
            "kernel": metadata["id"],
            "version": 1,
            "phase": "dispatching",
            "metadata": metadata,
            "assigned_issues": len(plan["partition"]["groups"][index]["task_ids"]),
            "task_ids_sha256": plan["partition"]["groups"][index]["task_ids_sha256"],
            "source_sha256": file_sha(EXP / f"{EXP.name}_{kind}.py"),
            "package_sha256": file_sha(EXP / "kaggle" / kind / metadata["code_file"]),
            "push_attempted_at_jst": chain.now(),
            "further_retry_authorized": False,
        }
        state["jobs"][kind] = job
        save(state, phase="dispatching_four_workers")
        with (EXP / "SESSION_NOTES.md").open("a") as stream:
            stream.write(
                f"\n- {job['push_attempted_at_jst']} {kind} 初回v1を送信。"
                "CPU・internet無効・コンペ接続・model入力なしをmetadataで確認。"
                "GPU quota確認はCPUのため対象外。元の保存出力を保持する。\n"
            )
        result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + kind)
        match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
        assert match and int(match[1]) == 1, "Uncertain dispatch; never repeat"
        job.update(phase="started", pushed_at_jst=chain.now())
        save(state)
        read_with_deadline(
            lambda kind=kind, metadata=metadata: execution.verify_remote_metadata(
                kind, metadata, 1
            ),
            90,
        )
        job["metadata_verified"] = True
        save(state)
        print(
            json.dumps(
                {
                    "kind": kind,
                    "version": 1,
                    "assigned": job["assigned_issues"],
                    "pushed_at_jst": job["pushed_at_jst"],
                }
            ),
            flush=True,
        )
    assert_local(plan)
    save(state, phase="four_workers_started_controller_finished")
    record(state)
    notes(state)


def observe(state):
    for kind, job in state["jobs"].items():
        row = read_with_deadline(lambda job=job: inspect(job), 90)
        assert row["matches_latest_version"]
        code, out, err, timeout = read_process(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 25
        )
        path = ART / f"{kind}_v1_20261029.log"
        path.write_text(out)
        path.with_suffix(".stderr").write_text(err)
        events = log_events(path)
        job["latest"] = {
            "observed_at_jst": chain.now(),
            "observation": row,
            "log": {
                "path": str(path),
                "sha256": file_sha(path),
                "bytes": len(out.encode()),
                "returncode": code,
                "reader_timeout": timeout,
            },
            "startup_confirmed": bool(events),
            "task_result_count": sum(r["stage"] == "task_result" for r in events),
            "last_stage": events[-1]["stage"] if events else None,
        }
        save(state)
        print(json.dumps({"kind": kind, **job["latest"]}), flush=True)
    record(state)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["launch", "observe"])
    args = parser.parse_args()
    plan = json.loads(setup.PLAN_PATH.read_text())
    with execution.execution_lock(ART / "execution.lock"):
        api = KaggleApi()
        api.authenticate()
        if args.action == "launch":
            try:
                launch(api, plan)
            except Exception as error:
                if STATE.exists():
                    state = json.loads(STATE.read_text())
                    save(state, phase="dispatch_attention_required", error=str(error)[:1200])
                raise
        else:
            observe(json.loads(STATE.read_text()))


if __name__ == "__main__":
    main()
