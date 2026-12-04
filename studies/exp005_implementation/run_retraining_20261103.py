"""Start one authorized fresh training run using the verified repaired teachers."""

import argparse
import copy
import json
import os
import re
import subprocess

import jupytext
import run_training_20261030 as first
import training_retry_control_20261030 as package_checks
from kaggle.api.kaggle_api_extended import KaggleApi
from run_environment_repair import fetch_json

EXP, ROOT, execution = first.EXP, first.ROOT, first.execution
ART = EXP / "artifacts/retraining_20261103"
STATE, PLAN = ART / "run.json", ART / "preflight.json"
AUTHORIZATION = "2026-11-03 user: 再学習に進んでください"
REPAIR = EXP / "artifacts/corpus_repair_20261102"
load, sha, now, read = first.load, first.sha, first.now, first.read_with_deadline


def preflight():
    assert not STATE.exists(), "Already dispatched; observe instead"
    ART.mkdir(exist_ok=True)
    previous = read(
        lambda: first.inspect(
            dict(
                kind="train",
                kernel="kentookumura/exp005-external-rebench-edit-sft-train",
                version=11,
            )
        ),
        90,
    )
    assert previous["matches_latest_version"]
    assert previous["version_status"]["status"] == "COMPLETE"
    repaired = load(REPAIR / "assessment.json")
    assert repaired["version"] == 2 and repaired["proof"]["teacher_examples"] == 2148
    assert repaired["proof"]["all_examples_verified"] and repaired["proof"]["all_files_verified"]
    assert repaired["publication"]["all_manifest_files_and_receipt_published"]
    source = read(
        lambda: first.inspect(dict(kind="corpus_repair", kernel=repaired["kernel"], version=2)), 90
    )
    assert source["matches_latest_version"] and source["version_status"]["status"] == "COMPLETE"
    api = KaggleApi()
    api.authenticate()
    for name, expected in repaired["downloaded_evidence"].items():
        _, actual = read(
            lambda name=name: fetch_json(api, repaired["kernel"], 2, name, ART / "input_evidence"),
            90,
        )
        assert actual == expected
    pages = read(lambda: api.competition_list_pages("gemma-4-developer-agent"), 90)
    guidance = next(p.content for p in pages if "accelerator" in p.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
    raw = subprocess.run(
        ["uv", "run", "kaggle", "quota", "--format", "json"],
        cwd=ROOT,
        env=execution.ENV,
        check=True,
        capture_output=True,
        text=True,
        timeout=90,
    ).stdout
    quota = json.loads(raw[raw.index("[") :])
    datasets = {}
    for identifier in (
        "kentookumura/exp005-training-wheels",
        "kentookumura/exp005-training-vision-wheels",
    ):
        rows = read(
            lambda identifier=identifier: api.dataset_list(
                mine=True, search=identifier.split("/")[1]
            ),
            60,
        )
        row = next(r for r in rows if r and r.ref == identifier)
        status = read(lambda identifier=identifier: api.dataset_status(identifier), 60)
        assert row.is_private and row.current_version_number == 1 and status == "ready"
        datasets[identifier] = dict(private=True, version=1, status=status)
    cfg = execution.config()
    limit = execution.notebook_session_seconds(
        cfg["runtime"]["notebook_time_limit_hours"] * 3600,
        cfg["training"]["deadline_margin_minutes"] * 60,
    )
    plan = dict(
        at_jst=now(),
        authorization=AUTHORIZATION,
        kernel=previous["kernel"],
        version=12,
        previous_version=previous,
        repaired_input=source,
        repair=repaired,
        datasets=datasets,
        quota=quota,
        quota_multiplier=2,
        gpu_session_limit_seconds=limit,
        official_guidance=guidance,
        official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
        active_variants=1,
        model_configs=1,
        training_runs=1,
        folds=1,
        cross_validation=False,
        booster_count=0,
        control_retraining=False,
        training_examples=2047,
        dev_examples=101,
        optimizer_steps_target=128,
        fresh_base=True,
        old_adapter_or_checkpoint_reused=False,
        further_retry_authorized=False,
        automation_status="PAUSED",
    )
    execution.save(PLAN, plan)
    print(json.dumps({"quota": quota, "gpu_session_limit_seconds": limit, "source_complete": True}))


def configure():
    assert not STATE.exists()
    plan = load(PLAN)
    before = execution.config()
    assert (
        before["training"]["corpus_input"]["kernel"] == "kentookumura/exp005-corpus-training-input"
    )
    for path in (EXP / "config.yaml", first.SOURCE, first.SOURCE.with_suffix(".ipynb")):
        backup = ART / "before" / path.name
        backup.parent.mkdir(exist_ok=True)
        assert not backup.exists(), "Already configured"
        backup.write_bytes(path.read_bytes())
    cfg = copy.deepcopy(before)
    kernel = plan["repaired_input"]["kernel"]
    slug = kernel.split("/")[1]
    dirs = [
        f"/kaggle/input/notebooks/{kernel}/artifacts/training_corpus",
        f"/kaggle/input/{slug}/artifacts/training_corpus",
    ]
    cfg["training"].update(
        corpus_dir=dirs[0],
        resume_from=None,
        job_deadline_unix=None,
        corpus_input=dict(
            kernel=kernel,
            version=2,
            manifest_sha256=plan["repair"]["proof"]["manifest_sha256"],
            expected_issues=5219,
            input_dirs=dirs,
        ),
    )
    cfg["runtime"].pop("training_resume_input")
    cfg["runtime"]["gpu_session_limit_seconds"] = execution.notebook_session_seconds(
        cfg["runtime"]["notebook_time_limit_hours"] * 3600,
        cfg["training"]["deadline_margin_minutes"] * 60,
    )
    runtime = cfg["runtime"]["kaggle"]["train"]
    runtime["kernel_sources"] = [kernel]
    runtime["bootstrap_files"].remove("training_resume_input.py")
    allowed = {"corpus_dir", "corpus_input", "resume_from", "job_deadline_unix"}
    assert {k: v for k, v in cfg["training"].items() if k not in allowed} == {
        k: v for k, v in before["training"].items() if k not in allowed
    }
    assert cfg["comparison"] == before["comparison"]
    execution.write_config(cfg)
    marker = "    CONTRACT = checkpoint_contract(CONFIG, CORPUS_MANIFEST, MODEL_MANIFEST)"
    addition = """    SUPERVISION_PROOF = {
        "stage": "training_edit_supervision_verified",
        "train": EDIT_SUPERVISION, "dev": DEV_EDIT_SUPERVISION,
        "corpus_manifest_sha256": file_sha(CORPUS / "input_manifest.json"),
        "resume_from": CONFIG["training"]["resume_from"],
    }
    save_json(OUTPUT / "edit_supervision_verification.json", SUPERVISION_PROOF)
    print(json.dumps(SUPERVISION_PROOF), flush=True)
"""
    for path in (first.SOURCE, ROOT / "studies/exp005_implementation/build_experiment.py"):
        text = path.read_text()
        assert marker in text and "SUPERVISION_PROOF =" not in text
        path.write_text(text.replace(marker, addition + marker, 1))
    subprocess.run(
        ["uv", "run", "ruff", "format", str(first.SOURCE)], cwd=ROOT, env=execution.ENV, check=True
    )
    jupytext.write(jupytext.read(first.SOURCE), first.SOURCE.with_suffix(".ipynb"))
    execution.save(
        ART / "configured.json",
        dict(
            at_jst=now(),
            authorization=AUTHORIZATION,
            config_sha256=sha(EXP / "config.yaml"),
            source_sha256=sha(first.SOURCE),
            notebook_sha256=sha(first.SOURCE.with_suffix(".ipynb")),
            scientific_settings_preserved=True,
            comparison_settings_preserved=True,
            fresh_base=True,
            resume_from=None,
            input=cfg["training"]["corpus_input"],
        ),
    )
    print("Configured repaired teachers and a fresh base, preserving all hyperparameters")


def prepare():
    assert not STATE.exists()
    proof, plan = load(ART / "configured.json"), load(PLAN)
    for path, key in (
        (EXP / "config.yaml", "config_sha256"),
        (first.SOURCE, "source_sha256"),
        (first.SOURCE.with_suffix(".ipynb"), "notebook_sha256"),
    ):
        assert sha(path) == proof[key]
    for target, marker in (
        ("check-exp", "files already formatted"),
        ("test-exp", " passed"),
        ("validate-exp", "experiment validation passed (strict)"),
    ):
        text = (ART / f"{target}.log").read_text()
        assert marker in text and "FAILED" not in text and " failed" not in text
    execution.make("prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook train --no-src --run-on-push")
    metadata, package = package_checks.inspect_package(execution.config())
    assert metadata["id"] == plan["kernel"]
    assert metadata["kernel_sources"] == [plan["repaired_input"]["kernel"]]
    assert "prepare_resume_input" not in (first.PACKAGE / metadata["code_file"]).read_text()
    plan.update(metadata=metadata, package=package, configured=proof)
    execution.save(PLAN, plan)
    print(json.dumps({"version": 12, "fresh_base": True, "all_embedded_files_verified": True}))


def launch():
    with execution.execution_lock(EXP / "artifacts/execution.lock"):
        assert not STATE.exists(), "Already attempted; do not repeat"
        plan = load(PLAN)
        previous = read(
            lambda: first.inspect(dict(kind="train", kernel=plan["kernel"], version=11)), 90
        )
        source = read(lambda: first.inspect(plan["repaired_input"]), 90)
        assert (
            previous["matches_latest_version"]
            and previous["version_status"]["status"] == "COMPLETE"
        )
        assert source["matches_latest_version"] and source["version_status"]["status"] == "COMPLETE"
        metadata, package = package_checks.inspect_package(execution.config())
        assert metadata == plan["metadata"] and package == plan["package"]
        assert sha(EXP / "config.yaml") == plan["configured"]["config_sha256"]
        execution.command(
            [
                "uv",
                "run",
                "python",
                "scripts/validate_kaggle_metadata.py",
                "--package-dir",
                str(first.PACKAGE),
            ]
        )
        job = dict(
            kind="train",
            kernel=plan["kernel"],
            version=12,
            phase="dispatching",
            at_jst=now(),
            authorization=AUTHORIZATION,
            launcher_pid=os.getpid(),
            metadata=metadata,
            package=package,
            fresh_base=True,
            resume_from=None,
            corpus_manifest_sha256=plan["repair"]["proof"]["manifest_sha256"],
            further_retry_authorized=False,
            automation_status="PAUSED",
        )
        execution.save(STATE, job)
        gpu = next(q for q in plan["quota"] if q["resource"] == "GPU")
        note(
            f"{now()} 修復済み教師による再学習v12の送信前確認。新規1条件・model/config各1、"
            "固定train/dev分割、booster 0、対照再学習なし。"
            "L4×4・private・internet/TPU無効・コンペ接続あり。"
            f"GPU残量{gpu['remaining']}、refreshAt={gpu['refreshAt']}（API表記）、公式倍率2。"
            f"実行期限上限{plan['gpu_session_limit_seconds']}秒、保存余裕10分。"
            "学習2,047例・dev101例を維持し、旧adapter・checkpointを使わず固定ベースから開始する。"
        )
        pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=train")
        match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
        assert match and int(match[1]) == 12, "Unknown dispatch; inspect without retry"
        job.update(phase="running", pushed_at_jst=now())
        execution.save(STATE, job)
        read(lambda: execution.verify_remote_metadata("train", metadata, 12), 90)
        job["remote_metadata_verified"] = True
        execution.save(STATE, job)
    record()


def note(message):
    link = " [再学習の実行証拠](artifacts/retraining_20261103/run.json)"
    message += link
    action = (
        "修復済み教師を使う学習v12の更新・期限保存を確認し、1 epoch完了とadapter保存を検証する。"
        "定期監視はPAUSED。" + link
    )
    for name, heading, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(## 現在の作業\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        path.write_text(
            text.replace(f"## {history}\n\n", f"## {history}\n\n- " + message + "\n\n", 1)
        )
    path = EXP / "README.md"
    path.write_text(re.sub(r"^- 次:.*$", "- 次: " + action, path.read_text(), count=1, flags=re.M))


def observe():
    first.observe(STATE)
    job = load(STATE)
    events = []
    for line in first.Path(job["log"]["path"]).read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and "stage" in event:
            events.append(event)
    job["startup_events"] = events
    supervision = next(
        (e for e in events if e["stage"] == "training_edit_supervision_verified"), None
    )
    if supervision:
        assert supervision["resume_from"] is None
        assert supervision["corpus_manifest_sha256"] == job["corpus_manifest_sha256"]
        assert supervision["train"]["rows"] == 2047 and supervision["dev"]["rows"] == 101
        assert all(supervision[s]["only_current_edit_supervised"] for s in ("train", "dev"))
    job["repaired_supervision_verified"] = bool(supervision)
    execution.save(STATE, job)
    record()


def record():
    job = load(STATE)
    failed = job["phase"] in {"failed_retry_not_authorized", "cancelled_retry_not_authorized"}
    evidence = {"execution.retraining_20261103": job}
    if job.get("measured_gpus"):
        evidence["kaggle.gpus"] = [
            dict(name=g["name"], memory_total_mib=g["memory_mib"]) for g in job["measured_gpus"]
        ]
        evidence["kaggle.resource"] = "NvidiaL4"
    execution.record(evidence, status="failed" if failed else "running")
    status = job.get("observation", {}).get("version_status", {}).get("status", "unobserved")
    note(
        f"{now()} 再学習v12を{job['pushed_at_jst']}に1回push。Kaggle状態={status}。"
        f"修復済み教師の実機照合={job.get('repaired_supervision_verified', False)}、"
        f"lossログ={job.get('optimizer_progress_confirmed', False)}。"
        "学習全体と最終adapterは未検証。"
    )
    print(
        json.dumps(
            {
                k: job.get(k)
                for k in (
                    "version",
                    "phase",
                    "latest_stage",
                    "repaired_supervision_verified",
                    "optimizer_progress_confirmed",
                )
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["preflight", "configure", "prepare", "launch", "observe", "record"]
    )
    globals()[parser.parse_args().action]()
