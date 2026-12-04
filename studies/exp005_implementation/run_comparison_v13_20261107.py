"""Bind and dispatch one fresh paired comparison using the verified train v13."""

import argparse
import ast
import base64
import copy
import hashlib
import io
import json
import os
import re
import subprocess
import zipfile

import run_comparison_20261031 as prior
import verify_training_completion_20261030 as outputs
from kaggle.api.kaggle_api_extended import KaggleApi
from retry_teacher_worker003_v4_20261023 import read_process

EXP, execution = prior.EXP, prior.execution
ART = prior.ART / "comparison_v13_20261107"
STATE, PLAN, BINDING = (ART / name for name in ("run.json", "preflight.json", "binding.json"))
TRAIN = prior.ART / "retraining_20261103/v13"
REPAIR = prior.ART / "corpus_repair_20261102/assessment.json"
KERNEL = "kentookumura/exp005-external-rebench-edit-sft-inference"
AUTHORIZATION = "2026-11-07 user: v13 adapterの有無による比較評価について『次に進んでください。』"
load, sha, now, read = prior.load, prior.sha, prior.now, prior.read_with_deadline


def prepare():
    assert not BINDING.exists() and not STATE.exists(), "Preparation or dispatch already recorded"
    completion = load(TRAIN / "completion.json")
    proof = load(TRAIN / "completion_evidence/verification.json")
    assert sha(TRAIN / "completion_evidence/verification.json") == completion["verification_sha256"]
    assert completion["version"] == 13 and completion["complete"]
    assert completion["repaired_supervision_verified"] and completion["fresh_base"]
    for item in proof["evidence"].values():
        assert sha(prior.Path(item["path"])) == item["sha256"]
    ART.mkdir(exist_ok=True)
    before = execution.config()
    (ART / "before_config.yaml").write_bytes((EXP / "config.yaml").read_bytes())
    cfg = copy.deepcopy(before)
    adapter = cfg["comparison"]["adapter_input"]
    adapter.update(
        version=13,
        manifest_sha256=sha(TRAIN / "completion_evidence/training/adapter_manifest.json"),
        contract_sha256=load(TRAIN / "completion_evidence/training/adapter_manifest.json")[
            "contract_sha256"
        ],
    )
    cfg["comparison"]["corpus_input"] = copy.deepcopy(cfg["training"]["corpus_input"])
    cfg["comparison"]["corpus_dir"] = cfg["comparison"]["corpus_input"]["input_dirs"][0]
    cfg["comparison"].pop("resume_input", None)
    assert cfg["runtime"]["resume_dir"] is None
    assert cfg["runtime"]["gpu_session_limit_seconds"] == 43200
    settings = cfg["runtime"]["kaggle"]["inference"]
    old_corpus = before["comparison"]["corpus_input"]["kernel"]
    old_resume = before["comparison"]["resume_input"]["kernel"]
    new_corpus = cfg["comparison"]["corpus_input"]["kernel"]
    settings["kernel_sources"] = [
        new_corpus if item == old_corpus else item
        for item in settings["kernel_sources"]
        if item != old_resume
    ]
    repaired = load(REPAIR)
    old_contract = load(
        prior.ART / "training_v11_completion_evidence_20261030/exp005_contract.json"
    )
    new_manifest = load(TRAIN / "input_evidence/artifacts/training_corpus/input_manifest.json")
    for name in ("eligible_tasks.json", "split_manifest.json"):
        assert new_manifest["files"][name] == old_contract["contract"]["corpus"]["files"][name]
        assert new_manifest["files"][name] == repaired["proof"]["unchanged_files"][name]
    execution.write_config(cfg)
    proof = dict(
        at_jst=now(),
        authorization=AUTHORIZATION,
        adapter=adapter,
        corpus=cfg["comparison"]["corpus_input"],
        public_tasks=129,
        confirmation_tasks=38,
        initial_generations=334,
        inherited_results=0,
        variants=["base", "adapter"],
        inference_source_sha256=sha(prior.SOURCE),
        inference_notebook_sha256=sha(prior.SOURCE.with_suffix(".ipynb")),
        training_source_sha256=sha(EXP / f"{EXP.name}_train.py"),
        config_sha256=sha(EXP / "config.yaml"),
        evaluation_task_membership_and_split_unchanged=True,
        generation_and_grading_code_unchanged=True,
        training_completion_sha256=sha(TRAIN / "completion.json"),
        further_retry_authorized=False,
        automation_status="PAUSED",
    )
    execution.save(BINDING, proof)
    print(json.dumps(proof, ensure_ascii=False))


def small_evidence(job, names, directory):
    files = outputs.inventory(job)
    original = outputs.SMALL_FILES
    outputs.SMALL_FILES = original | {prior.Path(name).name for name in names}
    result = {}
    try:
        for name, expected in names.items():
            assert name in files
            directory.mkdir(parents=True, exist_ok=True)
            outputs.small_json(files[name], prior.Path(name).name, directory)
            digest = sha(directory / prior.Path(name).name)
            assert digest == expected, f"Input changed: {name}"
            result[name] = dict(sha256=digest, path=str(directory / prior.Path(name).name))
    finally:
        outputs.SMALL_FILES = original
    return result


def preflight():
    assert not STATE.exists(), "Dispatch already attempted"
    cfg, binding = execution.config(), load(BINDING)
    assert sha(EXP / "config.yaml") == binding["config_sha256"]
    previous = dict(kind="inference", kernel=KERNEL, version=2)
    previous = read(lambda: prior.inspect(previous), 90)
    assert previous["matches_latest_version"] and previous["version_status"]["status"] == "COMPLETE"
    observations, evidence = {}, {}
    for key in ("adapter_input", "corpus_input"):
        policy = cfg["comparison"][key]
        job = dict(kind=key, kernel=policy["kernel"], version=policy["version"])
        remote = read(lambda job=job: prior.inspect(job), 90)
        assert remote["matches_latest_version"] and remote["version_status"]["status"] == "COMPLETE"
        observations[key] = remote
        if key == "adapter_input":
            names = {"artifacts/training/adapter_manifest.json": policy["manifest_sha256"]}
        else:
            # Membership is bound by the manifest and the existing full corpus audit.
            # The Notebook hashes eligible_tasks.json and validates all 38 IDs/repos.
            names = {"artifacts/training_corpus/input_manifest.json": policy["manifest_sha256"]}
        evidence[key] = small_evidence(job, names, ART / "input_evidence" / key)
    api = KaggleApi()
    api.authenticate()
    pages = read(lambda: api.competition_list_pages("gemma-4-developer-agent"), 90)
    guidance = next(page.content for page in pages if "accelerator" in page.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
    raw = subprocess.run(
        ["uv", "run", "kaggle", "quota", "--format", "json"],
        cwd=prior.ROOT,
        env=execution.ENV,
        capture_output=True,
        text=True,
        check=True,
        timeout=90,
    ).stdout
    quota = json.loads(raw[raw.index("[") :])
    plan = dict(
        at_jst=now(),
        version=3,
        kernel=KERNEL,
        authorization=AUTHORIZATION,
        previous=previous,
        inputs=observations,
        downloaded_evidence=evidence,
        quota=quota,
        quota_multiplier=2,
        quota_used_as_deadline=False,
        notebook_session_seconds=43200,
        official_guidance=guidance,
        official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
        variants=["base", "adapter"],
        model_configs=1,
        new_training_runs=0,
        folds=1,
        cross_validation=False,
        control_retraining=False,
        booster_count=0,
        public_tasks=129,
        confirmation_tasks=38,
        initial_generations=334,
        maximum_full_paired_repeats=3,
        inherited_results=0,
    )
    execution.save(PLAN, plan)
    print(json.dumps(dict(version=3, inputs_verified=True, quota=quota, session_seconds=43200)))


def package():
    binding, cfg = load(BINDING), execution.config()
    assert sha(EXP / "config.yaml") == binding["config_sha256"]
    assert sha(prior.SOURCE) == binding["inference_source_sha256"]
    assert sha(prior.SOURCE.with_suffix(".ipynb")) == binding["inference_notebook_sha256"]
    assert sha(EXP / f"{EXP.name}_train.py") == binding["training_source_sha256"]
    execution.make(
        "prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook inference --no-src --run-on-push"
    )
    metadata = load(prior.PACKAGE / "kernel-metadata.json")
    assert metadata["id"] == KERNEL and metadata["machine_shape"] == "NvidiaL4"
    assert metadata["enable_gpu"] and metadata["is_private"]
    assert not metadata["enable_internet"] and not metadata["enable_tpu"]
    assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
    assert metadata["kernel_sources"] == cfg["runtime"]["kaggle"]["inference"]["kernel_sources"]
    notebook = load(prior.PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == load(prior.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    with zipfile.ZipFile(
        io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))
    ) as archive:
        assert set(archive.namelist()) == {"config.yaml", "project.yml", prior.SOURCE.name}
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = archive.read(name)
            assert len(raw) == expected["bytes"]
            assert hashlib.sha256(raw).hexdigest() == expected["sha256"]
        assert archive.read("config.yaml") == (EXP / "config.yaml").read_bytes()
        assert archive.read(prior.SOURCE.name) == prior.SOURCE.read_bytes()
    proof = dict(
        metadata=metadata,
        package_sha256=sha(prior.PACKAGE / metadata["code_file"]),
        metadata_sha256=sha(prior.PACKAGE / "kernel-metadata.json"),
        config_sha256=sha(EXP / "config.yaml"),
        source_sha256=sha(prior.SOURCE),
        all_embedded_files_verified=True,
    )
    execution.save(ART / "package.json", proof)
    print(json.dumps(proof))
    return proof


def validation():
    result = {}
    for target, marker in (
        ("check-exp", "files already formatted"),
        ("test-exp", " passed"),
        ("validate-exp", "experiment validation passed (strict)"),
    ):
        path = ART / f"{target}.log"
        text = path.read_text()
        assert marker in text and not any(
            word in text for word in ("FAILED", " failed", "Traceback")
        )
        result[target] = dict(path=str(path), sha256=sha(path))
        if target == "test-exp":
            count = int(re.search(r"(\d+) passed", text)[1])
            assert count >= 837
            result[target]["passed"] = count
    return result


def note(message, action):
    link = "[v13 adapter比較の実行証拠](artifacts/comparison_v13_20261107/run.json)"
    message += " " + link
    for name, heading, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(## 現在の作業\n).*?(?=\n## )",
                lambda match: match[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda match: match[1] + "\n" + action + " " + link + "\n",
            text,
            count=1,
            flags=re.S,
        )
        marker = f"## {history}\n\n"
        assert marker in text
        path.write_text(text.replace(marker, marker + "- " + message + "\n\n", 1))
    path = EXP / "README.md"
    path.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + action + " " + link, path.read_text(), count=1, flags=re.M)
    )


def launch():
    with execution.execution_lock(prior.ART / "execution.lock"):
        assert not STATE.exists(), "Already attempted; observe without pushing again"
        checks = validation()
        preflight()
        plan = load(PLAN)
        proof = package()
        gpu = next(row for row in plan["quota"] if row["resource"] == "GPU")
        preflight_message = (
            f"{now()} v13 adapter比較の送信前確認: "
            "L4×4・private・internet/TPU無効・コンペ接続あり。"
            f"GPU quota残量={gpu['remaining']}、refreshAt={gpu['refreshAt']}"
            "（API表記）、公式倍率2。"
            "quotaを期限に換算せず12時間上限を使用。adapter有無2条件・model/config各1・"
            "固定評価集合1組・交差検証なし・追加学習/対照再学習/booster 0。"
            "公開129・外部確認38課題を両条件で新規生成する。既存契約の条件成立時のみ最大3反復。"
            "入力manifestと評価課題一覧を照合済み。定期automationはPAUSED。"
        )
        note(
            preflight_message,
            "承認済み比較inference v3を1回送信し、入力検証とadapter適用を確認する。",
        )
        job = dict(
            at_jst=now(),
            kind="inference",
            kernel=KERNEL,
            version=3,
            phase="dispatching",
            launcher_pid=os.getpid(),
            package=proof,
            validation=checks,
            authorization=AUTHORIZATION,
            preflight=str(PLAN),
            adapter_version=13,
            inherited_results=0,
            further_retry_authorized=False,
            automation_status="PAUSED",
        )
        execution.save(STATE, job)
        try:
            response = execution.make("push-kaggle-notebook", "NOTEBOOK=inference")
            match = re.search(r"Kernel version (\d+) successfully pushed", response.stdout)
            assert match and int(match[1]) == 3, "Unknown push result; inspect without retry"
            job.update(phase="submitted", pushed_at_jst=now())
            execution.save(STATE, job)
            read(lambda: execution.verify_remote_metadata("inference", proof["metadata"], 3), 90)
            job["remote_metadata_verified"] = True
        except Exception as error:
            job.update(phase="dispatch_requires_inspection", error_type=type(error).__name__)
            execution.save(STATE, job)
            raise
        execution.save(STATE, job)
    observe()


def observe():
    job = load(STATE)
    before = read(lambda: prior.inspect(job), 90)
    assert before["matches_latest_version"] and before["latest_version"] == 3
    code, stdout, stderr, expired = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", KERNEL],
        35,
    )
    log = ART / "inference_v3.log"
    log.write_text(stdout)
    log.with_suffix(".stderr").write_text(stderr)
    after = read(lambda: prior.inspect(job), 90)
    assert after["matches_latest_version"] and after["latest_version"] == 3
    stages = re.findall(r'"stage":\s*"([^\"]+)"', stdout)
    events = []
    for line in stdout.splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            value, _ = json.JSONDecoder().raw_decode(line[start:])
        except ValueError:
            continue
        if isinstance(value, dict) and "stage" in value:
            events.append(value)
    hardware = next((item for item in events if item["stage"] == "comparison_runtime_setup"), {})
    status = after.get("version_status", {}).get("status", "unknown")
    job.update(
        phase="kaggle_" + status.lower(),
        observed_at_jst=now(),
        remote=after,
        log_path=str(log),
        log_sha256=sha(log),
        log_read_returncode=code,
        log_read_window_expired=expired,
        latest_stage=stages[-1] if stages else None,
        input_verification_confirmed="comparison_inputs_verified" in stages,
        adapter_probability_check_confirmed="comparison_serving_ready" in stages,
        measured_gpus=hardware.get("gpus"),
        startup_events=events,
    )
    execution.save(STATE, job)
    compact = {key: value for key, value in job.items() if key not in {"remote", "startup_events"}}
    compact["remote_status"] = status
    evidence = {
        "execution.comparison_v13_20261107": compact,
        "execution.jobs.inference.3": compact,
    }
    if job["measured_gpus"]:
        evidence["kaggle.gpus"] = [
            dict(name=gpu["name"], memory_total_mib=gpu["memory_total_mib"])
            for gpu in job["measured_gpus"]
        ]
        evidence["kaggle.resource"] = "NvidiaL4"
    execution.record(
        evidence, status="failed" if status in {"ERROR", "CANCEL_ACKNOWLEDGED"} else "running"
    )
    note(
        f"{job['observed_at_jst']} 保存済みtrain v13 adapterを使う比較inference v3を"
        f"{job.get('pushed_at_jst', '送信記録参照')}に1回push。version指定状態={status}、"
        f"最新起動段階={job['latest_stage']}、入力検証確認={job['input_verification_confirmed']}、"
        f"出力確率へのadapter適用確認={job['adapter_probability_check_confirmed']}。"
        "公開129・外部38課題を各条件で新規生成する。課題別結果・比較効果は引き続き確認する。",
        "比較inference v3の入力照合、adapter適用、課題別結果と保存manifestを確認する。"
        "定期監視はPAUSED。",
    )
    print(
        json.dumps(
            {
                key: job[key]
                for key in (
                    "kernel",
                    "version",
                    "phase",
                    "latest_stage",
                    "input_verification_confirmed",
                    "adapter_probability_check_confirmed",
                    "measured_gpus",
                )
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "preflight", "package", "launch", "observe"])
    globals()[parser.parse_args().action]()
