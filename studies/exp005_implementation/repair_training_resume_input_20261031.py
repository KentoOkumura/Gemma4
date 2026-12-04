"""Repair the operational checkpoint mount without changing the v9 training source."""

import argparse
import copy
import json
import re

import resume_training_v9_20261031 as resume
import training_retry_control_20261030 as retry

first = retry.first
DIRECTORY = first.ART / "training_resume_input_repair_20261031"
PREPARED = DIRECTORY / "prepared.json"
HOOK = [
    "\n# Validate the saved input before dependency installation or model loading.\n",
    "from training_resume_input import prepare_resume_input\n",
    "prepare_resume_input()\n",
]


def configure():
    assert not retry.paths(11)[0].exists(), "Already dispatched"
    run, receipt = resume.verified_inputs()
    config = first.execution.config()
    before = copy.deepcopy(config)
    contract = first.load(resume.preservation.DIRECTORY / "evidence/exp005_contract.json")
    assert first.sha(first.SOURCE) == contract["contract"]["source_sha256"]
    scientific = copy.deepcopy(config["training"])
    scientific.pop("resume_from", None)
    scientific.pop("job_deadline_unix", None)
    scientific["real_example_count"] = 2047
    assert scientific == contract["contract"]["training"]
    policy = dict(
        checkpoint=receipt["checkpoint"],
        manifest_sha256=receipt["manifest_sha256"],
        receipt_sha256=run["receipt_sha256"],
        receipt=receipt,
        files=first.load(resume.preservation.DIRECTORY / "preservation_manifest.json")["files"],
        contract_sha256=receipt["contract_sha256"],
        optimizer_steps=95,
        total_optimizer_steps=128,
        sampler_position=1520,
    )
    config["runtime"]["training_resume_input"] = policy
    config["training"]["resume_from"] = "/tmp/exp005-training-resume/checkpoint-95"
    files = config["runtime"]["kaggle"]["train"]["bootstrap_files"]
    if "training_resume_input.py" not in files:
        files.append("training_resume_input.py")
    first.execution.write_config(config)
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    if not (DIRECTORY / "before_config.json").exists():
        first.execution.save(DIRECTORY / "before_config.json", before)
    failure = first.load(retry.paths(10)[0])
    assert failure["observation"]["version_status"]["status"] == "ERROR"
    first.execution.save(
        DIRECTORY / "failure.json",
        dict(
            at_jst=first.now(),
            version=10,
            observation=failure["observation"],
            log=failure["log"],
            reason="configured resume path is absent; actual Kaggle mount path unconfirmed",
            optimizer_steps_saved=95,
            new_optimizer_steps=0,
            preserved_checkpoint=run,
        ),
    )
    retry.record(10)
    print("Operational input repair configured; training source and scientific contract unchanged.")


def prepare():
    checks = {}
    for kind, marker in (
        ("test", "passed"),
        ("check", "files already formatted"),
        ("validate", "experiment validation passed (strict)"),
    ):
        path = DIRECTORY / f"{kind}.log"
        text = path.read_text()
        assert marker in text and "FAILED" not in text and " failed" not in text
        checks[kind] = dict(path=str(path), sha256=first.sha(path))
    proof = dict(
        at_jst=first.now(),
        checks=checks,
        config_sha256=first.sha(first.EXP / "config.yaml"),
        source_sha256=first.sha(first.SOURCE),
        notebook_sha256=first.sha(first.SOURCE.with_suffix(".ipynb")),
        helper_sha256=first.sha(first.EXP / "training_resume_input.py"),
        prior_failure=str(DIRECTORY / "failure.json"),
        scientific_contract_unchanged=True,
    )
    first.execution.save(PREPARED, proof)
    retry.prepare(11, PREPARED)
    plan_path = retry.paths(11)[1]
    plan = first.load(plan_path)
    path = first.PACKAGE / plan["metadata"]["code_file"]
    notebook = first.load(path)
    runtime = first.execution.config()["runtime"]["kaggle"]["train"]
    support = resume.packaging.collect_support_files(
        first.EXP,
        False,
        runtime["bootstrap_files"],
        runtime.get("bootstrap_dependency_files"),
        runtime.get("include_experiment_sources", True),
    )
    assert notebook["cells"][0] == resume.packaging.make_support_cell(support)
    notebook["cells"][0]["source"].extend(HOOK)
    first.execution.save(path, notebook)
    expected = resume.packaging.make_support_cell(support)
    expected["source"].extend(HOOK)
    assert first.load(path)["cells"][0] == expected
    metadata, package = retry.inspect_package(first.execution.config())
    assert metadata == plan["metadata"]
    preserved = first.read_with_deadline(
        lambda: first.inspect(
            dict(kind="training_checkpoint_v9", kernel=resume.RESUME_KERNEL, version=1)
        ),
        90,
    )
    assert (
        preserved["matches_latest_version"] and preserved["version_status"]["status"] == "COMPLETE"
    )
    plan.update(
        package=package,
        input_bootstrap_hook=HOOK,
        checkpoint_observation=preserved,
        helper_sha256=first.sha(first.EXP / "training_resume_input.py"),
        resume_optimizer_steps=95,
        remaining_optimizer_steps=33,
        resume_contract_sha256=first.execution.config()["runtime"]["training_resume_input"][
            "contract_sha256"
        ],
    )
    first.execution.save(plan_path, plan)
    print(json.dumps(dict(verified=True, source_unchanged=True, package=package)))


def record():
    job = first.load(retry.paths(11)[0])
    job.update(
        resume_optimizer_steps=95, remaining_optimizer_steps=33, resume_input_repair=str(PREPARED)
    )
    first.execution.save(retry.paths(11)[0], job)
    retry.record(11)
    job = first.load(retry.paths(11)[0])
    text = first.Path(job["log"]["path"]).read_text()
    events = []
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(value, dict) and str(value.get("stage", "")).startswith("training_resume_"):
            events.append(value)
    job["resume_input_events"] = events
    input_proof = next(
        (e for e in events if e["stage"] == "training_resume_checkpoint_input_verified"), None
    )
    policy = first.execution.config()["runtime"]["training_resume_input"]
    job["resume_input_verified"] = bool(input_proof) and all(
        input_proof.get(key) == expected
        for key, expected in {
            "manifest_sha256": policy["manifest_sha256"],
            "contract_sha256": policy["contract_sha256"],
            "files_verified": 26,
            "optimizer_steps_saved": 95,
            "total_optimizer_steps": 128,
            "sampler_position": 1520,
        }.items()
    )
    if job["resume_input_verified"]:
        failure = first.load(DIRECTORY / "failure.json")
        failure.update(
            reason=(
                "Kaggle mounted the notebook under /kaggle/input/SLUG, "
                "not /kaggle/input/notebooks/OWNER/SLUG"
            ),
            actual_checkpoint_path=input_proof["input_checkpoint"],
            actual_mount_verified_at_jst=job["observed_at_jst"],
            input_proof=input_proof,
        )
        first.execution.save(DIRECTORY / "failure.json", failure)
    first.execution.save(retry.paths(11)[0], job)
    partial_path = first.ART / "training_partial_20261031.json"
    partial = first.load(partial_path)
    partial.update(
        phase="continuation_dispatched",
        continuation_version=11,
        continuation_evidence=str(retry.paths(11)[0]),
        continued_at_jst=job["pushed_at_jst"],
        previous_continuation_failed_before_training=True,
    )
    first.execution.save(partial_path, partial)
    first.execution.record(
        {
            "execution.training_v11_run_20261030": job,
            "execution.training_partial_20261031": partial,
            "execution.training_resume_input_repair_20261031": first.load(PREPARED),
        }
    )
    message = (
        f"{first.now()} v10はcheckpoint入力パスの誤りで更新前にERROR。"
        "保存済み95 stepsは保持。manifest/receipt SHAと全26ファイルの照合で実際の入力先を検出し、"
        "固定aliasを作る起動処理へ修正。学習source/教師/モデル/optimizer/scheduler等は維持。"
        f"v11を{job['pushed_at_jst']}に1回push、"
        f"最新状態={job['observation']['version_status'].get('status', '未確認')}。"
        f"全26ファイルと再開位置の入力照合={job['resume_input_verified']}。"
        "入力検証と実際のcheckpoint復元・step 96以降の更新は区別して確認する。"
        " [修正証拠](artifacts/training_resume_input_repair_20261031/prepared.json)"
        "・[v11実行証拠](artifacts/training_v11_run_20261030.json)"
    )
    action = (
        "学習v11の全26ファイル照合・checkpoint-95の復元・step 96以降の更新・"
        "総128 stepsと最終adapterの保存/再読込を確認する。定期automationはPAUSED。"
    )
    for name, heading, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        path = first.EXP / name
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
        path.write_text(text.replace(f"## {history}\n\n", f"## {history}\n\n- {message}\n\n", 1))
    path = first.EXP / "README.md"
    path.write_text(
        re.sub(
            r"^- 次:.*$",
            "- 次: " + action + " [実行証拠](artifacts/training_v11_run_20261030.json)",
            path.read_text(),
            count=1,
            flags=re.M,
        )
    )
    print(message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["configure", "prepare", "record"])
    args = parser.parse_args()
    globals()[args.action]()
