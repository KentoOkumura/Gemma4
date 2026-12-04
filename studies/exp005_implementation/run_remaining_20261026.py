"""Start each newly authorized continuation once; never overwrite a source notebook."""

# ruff: noqa: I001
import argparse
import json
import os
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import build_remaining_20261026 as setup
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

EXP, ART, execution = setup.EXP, setup.ART, setup.execution
chain = setup.run.old.chain
STATE = ART / "teacher_remaining_run_20261026.json"


def save(state, **updates):
    state.update(at_jst=chain.now(), **updates)
    execution.save(STATE, state)


def record(state):
    execution.record(
        {
            "execution.corpus_parallel.latest_observation": str(STATE),
            "execution.corpus_parallel.phase": state["phase"],
            "execution.corpus_parallel.remaining_continuation_20261026": {
                "state": str(STATE),
                "plan": str(setup.PLAN_PATH),
                "saved_processed_issues": 3727,
                "saved_teacher_examples": 1549,
                "remaining_issues": 1492,
                "active_assignment_issues": 1490,
                "reserved_issues": 2,
                "new_jobs": state["jobs"],
                "automation_status": "PAUSED",
            },
            "execution.runner": {
                "process_id": os.getpid(),
                "state": state["phase"],
                "entrypoint": str(Path(__file__).resolve()),
                "lock": str(ART / "execution.lock"),
                "heartbeat": str(STATE),
            },
        },
        status="running",
    )


def notes(state):
    link = "[残り課題の再開記録](artifacts/teacher_remaining_run_20261026.json)"
    message = (
        f"{state['at_jst']} 検証済み3727課題・教師1549例を保持し、未処理1490課題を"
        "373/373/372/372件で別名の4本へ割り当てた。Hydrus590/591の2課題は診断待ちとして"
        "未処理のまま保持。元workerの出力・versionを維持。工程: " + state["phase"] + "。 " + link
    )
    next_action = (
        "新4本の起動ログ・新規課題結果・公開出力をversion別に照合する。"
        "Hydrus2課題は診断後に再開する。未保存の結果は加算しない。定期監視PAUSED。 " + link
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
    path = EXP / "README.md"
    path.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + next_action, path.read_text(), count=1, flags=re.M)
    )


def assert_local(plan):
    assert all(file_sha(Path(p)) == sha for p, sha in plan["protected_source_files"].items())
    config = execution.config()
    assert config["external_data"]["dependency_kaggle_cpu_slots"] >= len(setup.KINDS) + 1
    for target in ("check-exp", "test-exp", "validate-exp"):
        text = (ART / f"teacher_remaining_{target}_20261026.log").read_text()
        assert text.strip() and "FAILED" not in text and "Traceback" not in text
        if target == "test-exp":
            assert re.search(r"\d+ passed", text)


def launch(api, plan):
    assert not STATE.exists(), "A dispatch attempt exists; inspect, never push again"
    assert_local(plan)
    prior = json.loads(chain.STATE.read_text())
    specs = [
        dict(prior["jobs"][f"data_worker_{i:03d}"], kind=f"data_worker_{i:03d}")
        for i in range(1, 6)
    ]
    specs.append(json.loads((ART / "corpus_verify_round5_run_20261026.json").read_text()))
    specs.append({"kind": "corpus_saved_round4", **plan["entry"]["plan"]["base_preservation"]})
    observations = []
    for spec in specs:
        row = read_with_deadline(lambda spec=spec: inspect(spec), 90)
        assert row["matches_latest_version"]
        assert row["version_status"]["status"] in {"COMPLETE", "CANCEL_ACKNOWLEDGED"}
        observations.append(row)
    state = {
        "authorization": plan["entry"]["plan"]["authorization"],
        "phase": "preparing_four_workers",
        "plan": str(setup.PLAN_PATH),
        "plan_sha256": plan["entry"]["plan_sha256"],
        "jobs": {},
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
        assert metadata["id"] == f"kentookumura/exp005-teacher-round5-{index + 1:03d}"
        assert metadata["model_sources"] == []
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
        result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + kind)
        match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
        assert match and int(match[1]) == 1, "Uncertain push outcome; never repeat"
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
                    "at_jst": job["pushed_at_jst"],
                }
            ),
            flush=True,
        )
    save(state, phase="four_workers_started_controller_finished")
    record(state)
    notes(state)


def observe_job(spec):
    row = read_with_deadline(lambda: inspect(spec), 90)
    assert row["matches_latest_version"]
    code, out, err, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", spec["kernel"]], 25
    )
    path = ART / f"{spec['kind']}_v1_20261026.log"
    path.write_text(out)
    path.with_suffix(".stderr").write_text(err)
    events = []
    for line in out.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return {
        "observation": row,
        "at_jst": chain.now(),
        "log": {
            "path": str(path),
            "sha256": file_sha(path),
            "bytes": path.stat().st_size,
            "reader_returncode": code,
            "timeout": timeout,
        },
        "latest_events": [
            {k: v for k, v in event.items() if not isinstance(v, (dict, list))}
            for event in events[-5:]
        ],
    }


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
            state = json.loads(STATE.read_text())
            specs = list(state["jobs"].values())
            # The existing API deadline uses signals and requires the main thread.
            for spec in specs:
                observation = observe_job(spec)
                spec["latest"] = observation
                save(state)
                print(json.dumps({"kind": spec["kind"], **observation}), flush=True)
            save(state)
            record(state)


if __name__ == "__main__":
    main()
