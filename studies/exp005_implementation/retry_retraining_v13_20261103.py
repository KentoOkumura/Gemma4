"""One authorized v13 retry, with no quota-derived deadline or automatic retry."""

import argparse
import json
import os
import re
import subprocess

import run_retraining_20261103 as prior
from kaggle.api.kaggle_api_extended import KaggleApi

EXP, execution, first = prior.EXP, prior.execution, prior.first
load, sha, now, read = prior.load, prior.sha, prior.now, prior.read
ART = prior.ART / "v13"
STATE, PLAN = ART / "run.json", ART / "preflight.json"
REPAIR = prior.ART / "deadline_correction/assessment.json"
AUTHORIZATION = "2026-11-03 user: 修正版v13を1回実行する（推奨）"


def local_proof():
    proof = load(REPAIR)
    for path, key in (
        (EXP / "config.yaml", "config_sha256"),
        (first.SOURCE, "source_sha256"),
        (first.SOURCE.with_suffix(".ipynb"), "notebook_sha256"),
    ):
        assert sha(path) == proof[key], f"Validated input changed: {path}"
    for check in proof["validation"].values():
        assert sha(check["path"]) == check["sha256"]
    assert proof["validation"]["test-exp"]["passed"] == 837
    cfg = execution.config()
    assert cfg["runtime"]["notebook_time_limit_hours"] == 12
    assert cfg["runtime"]["gpu_session_limit_seconds"] == 43200
    assert cfg["training"]["resume_from"] is None
    assert cfg["training"]["job_deadline_unix"] is None
    assert cfg["training"]["deadline_margin_minutes"] == 10
    assert cfg["training"]["corpus_input"]["version"] == 2
    metadata, package = prior.package_checks.inspect_package(cfg)
    assert metadata == proof["metadata"] and package == proof["package"]
    return proof, cfg, metadata, package


def terminal_v12():
    observed = read(lambda: first.inspect(load(prior.STATE)), 90)
    assert observed["matches_latest_version"] and observed["latest_version"] == 12
    assert observed["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
    inventory = observed["output_inventory"]
    assert not inventory["has_more"]
    assert not any(
        "checkpoint-" in row["fileName"] or "adapter_model" in row["fileName"]
        for row in inventory["files"]
    )
    return observed


def preflight():
    assert not STATE.exists(), "Already attempted: observe instead"
    ART.mkdir(exist_ok=True)
    proof, cfg, metadata, package = local_proof()
    previous = terminal_v12()
    policy = cfg["training"]["corpus_input"]
    corpus = read(
        lambda: first.inspect(dict(kind="corpus_repair", kernel=policy["kernel"], version=2)), 90
    )
    assert corpus["matches_latest_version"] and corpus["version_status"]["status"] == "COMPLETE"
    repaired = load(prior.REPAIR / "assessment.json")
    assert repaired["proof"]["all_files_verified"] and repaired["proof"]["all_examples_verified"]
    assert policy["manifest_sha256"] == repaired["proof"]["manifest_sha256"]
    api = KaggleApi()
    api.authenticate()
    for name, expected in repaired["downloaded_evidence"].items():
        _, actual = read(
            lambda name=name: prior.fetch_json(
                api, policy["kernel"], 2, name, ART / "input_evidence"
            ),
            90,
        )
        assert actual == expected
    pages = read(lambda: api.competition_list_pages("gemma-4-developer-agent"), 90)
    guidance = next(page.content for page in pages if "accelerator" in page.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
    raw = subprocess.run(
        ["uv", "run", "kaggle", "quota", "--format", "json"],
        cwd=prior.ROOT,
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
        status = read(lambda identifier=identifier: api.dataset_status(identifier), 60)
        assert status == "ready"
        datasets[identifier] = status
    plan = dict(
        at_jst=now(),
        authorization=AUTHORIZATION,
        version=13,
        kernel=metadata["id"],
        previous_version=previous,
        corpus=corpus,
        input_manifest_sha256=policy["manifest_sha256"],
        repair_evidence=str(REPAIR),
        repair_evidence_sha256=sha(REPAIR),
        validation=proof["validation"],
        config_sha256=proof["config_sha256"],
        source_sha256=proof["source_sha256"],
        notebook_sha256=proof["notebook_sha256"],
        metadata=metadata,
        package=package,
        quota=quota,
        quota_used_as_deadline=False,
        quota_multiplier=2,
        notebook_session_seconds=43200,
        checkpoint_save_margin_seconds=600,
        official_guidance=guidance,
        official_guidance_url=load(prior.PLAN)["official_guidance_url"],
        datasets=datasets,
        active_variants=1,
        model_configs=1,
        training_runs=1,
        folds=1,
        cross_validation=False,
        booster_count=0,
        control_retraining=False,
        training_examples=2047,
        dev_examples=101,
        fresh_base=True,
        resume_from=None,
        further_retry_authorized=False,
        automation_status="PAUSED",
    )
    execution.save(PLAN, plan)
    gpu = next(row for row in quota if row["resource"] == "GPU")
    note(
        f"{now()} 学習v13を1回実行する承認を確認。新規1条件・model/config各1・"
        "固定train/dev分割（交差検証なし）・booster 0・対照再学習なし。"
        f"L4×4・private・internet/TPU無効。GPU残量={gpu['remaining']}、"
        f"refreshAt={gpu['refreshAt']}（API表記）、消費倍率2を記録するが期限に換算しない。"
        "期限12時間・保存余裕10分。教師2,047例・dev101例を固定ベースから学習する。"
        "v12の取消・学習checkpointなしと、修復済み教師v2の保存証拠を再照合済み。"
    )
    print(json.dumps(dict(version=13, quota=quota, deadline_seconds=43200, ready=True)))


def launch():
    with execution.execution_lock(EXP / "artifacts/execution.lock"):
        assert not STATE.exists(), "This one-time dispatch was already attempted"
        plan = load(PLAN)
        assert sha(REPAIR) == plan["repair_evidence_sha256"]
        _, cfg, metadata, package = local_proof()
        assert metadata == plan["metadata"] and package == plan["package"]
        previous = terminal_v12()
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
            at_jst=now(),
            kind="train",
            kernel=metadata["id"],
            version=13,
            phase="dispatching",
            authorization=AUTHORIZATION,
            launcher_pid=os.getpid(),
            metadata=metadata,
            package=package,
            previous_version=previous,
            preflight=str(PLAN),
            fresh_base=True,
            resume_from=None,
            corpus_manifest_sha256=cfg["training"]["corpus_input"]["manifest_sha256"],
            notebook_session_seconds=43200,
            quota_used_as_deadline=False,
            further_retry_authorized=False,
            automation_status="PAUSED",
        )
        execution.save(STATE, job)
        try:
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=train")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            assert match and int(match[1]) == 13, "Unknown dispatch: inspect without retrying"
            job.update(phase="running", pushed_at_jst=now())
            execution.save(STATE, job)
            read(lambda: execution.verify_remote_metadata("train", metadata, 13), 90)
            job["remote_metadata_verified"] = True
            execution.save(STATE, job)
        except Exception as error:
            job.update(
                phase="dispatch_requires_inspection",
                error_type=type(error).__name__,
                error_detail=str(error)[-1500:],
            )
            execution.save(STATE, job)
            raise
    record()


def observe():
    first.observe(STATE)
    job = load(STATE)
    events = []
    for line in first.Path(job["log"]["path"]).read_text().splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "stage" in value:
            events.append(value)
    supervision = next(
        (v for v in events if v["stage"] == "training_edit_supervision_verified"), None
    )
    if supervision:
        assert supervision["resume_from"] is None
        assert supervision["corpus_manifest_sha256"] == job["corpus_manifest_sha256"]
        assert supervision["train"]["rows"] == 2047 and supervision["dev"]["rows"] == 101
        assert all(supervision[s]["only_current_edit_supervised"] for s in ("train", "dev"))
    job.update(startup_events=events, repaired_supervision_verified=bool(supervision))
    job["reported_deadline_unix"] = next(
        (v["deadline"] for v in events if v["stage"] == "training_packages_verified"), None
    )
    job["first_update_verified"] = any(
        v["stage"] == "training_first_update_verified" for v in events
    )
    execution.save(STATE, job)
    record()


def note(message):
    link = " [v13実行証拠](artifacts/retraining_20261103/v13/run.json)"
    message += link
    action = (
        "学習v13の入力・12時間期限・stepと、1 epoch完了・保存adapterを検証する。定期監視はPAUSED。"
        + link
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


def record():
    job = load(STATE)
    status = job.get("observation", {}).get("version_status", {}).get("status", "unobserved")
    evidence = {"execution.retraining_v13_20261103": job}
    if job.get("measured_gpus"):
        evidence["kaggle.gpus"] = [
            dict(name=g["name"], memory_total_mib=g["memory_mib"]) for g in job["measured_gpus"]
        ]
        evidence["kaggle.resource"] = "NvidiaL4"
    execution.record(
        evidence, status="failed" if status in {"ERROR", "CANCEL_ACKNOWLEDGED"} else "running"
    )
    note(
        f"{now()} 学習v13を{job['pushed_at_jst']}に1回push。Kaggle状態={status}。"
        "quotaで期限を短縮せず12時間を設定。"
        f"修復後教師の実機検証={job.get('repaired_supervision_verified', False)}、"
        f"通常学習率での更新証拠={job.get('first_update_verified', False)}。"
        "学習完了・最終adapterは未検証。"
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
                    "first_update_verified",
                    "reported_deadline_unix",
                )
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["preflight", "launch", "observe", "record"])
    globals()[parser.parse_args().action]()
