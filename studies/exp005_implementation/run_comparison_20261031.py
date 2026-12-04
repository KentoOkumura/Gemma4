"""Prepare, launch once, and inspect the authorized paired evaluation of train v11."""

import argparse
import ast
import base64
import hashlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import jupytext
import yaml
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelRequest

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402
from api_deadline import read_with_deadline  # noqa: E402
from inspect_output_inventory import inspect  # noqa: E402

SOURCE = EXP / f"{EXP.name}_inference.py"
PACKAGE = EXP / "kaggle/inference"
PREFLIGHT = ART / "comparison_preflight_20261031.json"
STATE = ART / "comparison_run_20261031.json"


def now():
    return datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sync():
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    execution.make(
        "prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook inference --no-src --run-on-push"
    )


def preflight():
    assert not STATE.exists(), "A dispatch was already attempted; observe instead"
    api = KaggleApi()
    api.authenticate()
    config = execution.config()
    metadata = load(PACKAGE / "kernel-metadata.json")
    pages = read_with_deadline(lambda: api.competition_list_pages("gemma-4-developer-agent"), 90)
    guidance = next(p.content for p in pages if "accelerator" in p.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower(), "Policy changed"
    raw = execution.kaggle("quota", "--format", "json").stdout
    quota = json.loads(raw[raw.index("[") :])
    limit = execution.quota_seconds(
        quota, 2, config["runtime"]["notebook_time_limit_hours"] * 3600, 600
    )
    inputs = []
    for key in ("adapter_input", "corpus_input"):
        policy = config["comparison"][key]
        job = dict(kind=key, kernel=policy["kernel"], version=policy["version"])
        row = read_with_deadline(lambda job=job: inspect(job), 90)
        assert row["matches_latest_version"] and row["version_status"]["status"] == "COMPLETE"
        inputs.append(row)
    with api.build_kaggle_client() as client:
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = metadata["id"].split("/")
        try:
            read_with_deadline(lambda: client.kernels.kernels_api_client.get_kernel(request), 90)
        except Exception as error:
            response = getattr(error, "response", None)
            code = response.status_code if response is not None else None
            if code not in {403, 404}:
                raise
        else:
            raise RuntimeError("Comparison Notebook already exists; inspect before any push")
    owned = read_with_deadline(
        lambda: api.kernels_list(mine=True, search=metadata["title"], page_size=100), 90
    )
    assert not any(row and row.ref == metadata["id"] for row in owned or [])
    config["runtime"]["gpu_session_limit_seconds"] = limit
    execution.write_config(config)
    execution.save(
        PREFLIGHT,
        dict(
            at_jst=now(),
            kernel=metadata["id"],
            new_kernel_checked=True,
            kernel_read_http_status=code,
            inputs=inputs,
            quota=quota,
            multiplier=2,
            official_guidance=guidance,
            official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
            gpu_session_limit_seconds=limit,
            variants=["base", "adapter"],
            new_training_runs=0,
            public_tasks=129,
            confirmation_tasks=38,
            initial_generations=334,
            maximum_full_paired_repeats=3,
            cross_validation=False,
            control_retraining=False,
            authorization=load(ART / "comparison_setup_20261031.json")["authorization"],
        ),
    )
    sync()
    quota_gpu = next(q for q in quota if q["resource"] == "GPU")
    message = (
        f"{now()} 保存済みtrain v11 adapterで比較評価を準備。adapter有無の2条件、公開129課題・"
        "外部確認38課題を各条件で新規生成し採点する。初回334推論、既存契約の再比較条件のみ最大3反復。"
        "model/config各1、CVなし、追加学習0・booster 0・対照再学習なし。"
        f"private、L4×4、internet/TPU無効、コンペ接続あり。GPU残量{quota_gpu['remaining']}、"
        f"refreshAt={quota_gpu['refreshAt']}（API表記）、公式倍率2、期限上限{limit}秒。"
        "manifest SHAと消費入力を検証してから推論する。定期automationはPAUSED。"
        " [送信前確認](artifacts/comparison_preflight_20261031.json)"
    )
    path = EXP / "SESSION_NOTES.md"
    path.write_text(
        path.read_text().replace(
            "## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1
        )
    )
    print(json.dumps(dict(kernel=metadata["id"], gpu=quota_gpu, limit=limit, inputs_complete=True)))


def verify_package():
    preflight = load(PREFLIGHT)
    assert preflight["new_kernel_checked"]
    metadata = load(PACKAGE / "kernel-metadata.json")
    assert metadata["id"] == preflight["kernel"]
    assert metadata["enable_gpu"] and metadata["machine_shape"] == "NvidiaL4"
    assert not metadata["enable_internet"] and not metadata["enable_tpu"] and metadata["is_private"]
    assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
    notebook = load(PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == load(SOURCE.with_suffix(".ipynb"))["cells"]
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
        assert set(archive.namelist()) == {"config.yaml", "project.yml", SOURCE.name}
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = archive.read(name)
            assert (
                len(raw) == expected["bytes"]
                and hashlib.sha256(raw).hexdigest() == expected["sha256"]
            )
        assert yaml.safe_load(archive.read("config.yaml")) == execution.config()
        assert archive.read(SOURCE.name) == SOURCE.read_bytes()
    for target, marker in (
        ("check-exp", "files already formatted"),
        ("test-exp", " passed"),
        ("validate-exp", "experiment validation passed (strict)"),
    ):
        text = (ART / f"comparison_{target}_20261031.log").read_text()
        assert (
            marker in text
            and "FAILED" not in text
            and " failed" not in text
            and "Traceback" not in text
        )
    protected = load(ART / "comparison_setup_20261031.json")["protected_training_sha256"]
    assert all(sha(ROOT / path) == digest for path, digest in protected.items())
    proof = dict(
        at_jst=now(),
        all_embedded_files_verified=True,
        package_sha256=sha(PACKAGE / metadata["code_file"]),
        metadata_sha256=sha(PACKAGE / "kernel-metadata.json"),
        source_sha256=sha(SOURCE),
        config_sha256=sha(EXP / "config.yaml"),
    )
    execution.save(ART / "comparison_package_20261031.json", proof)
    return metadata, proof


def launch():
    with execution.execution_lock(ART / "execution.lock"):
        assert not STATE.exists(), "Dispatch already attempted; never repeat without inspection"
        metadata, proof = verify_package()
        job = dict(
            at_jst=now(),
            kind="inference",
            kernel=metadata["id"],
            version=1,
            phase="dispatching",
            launcher_pid=os.getpid(),
            package=proof,
            authorization=load(PREFLIGHT)["authorization"],
            additional_retry_authorized=False,
            automation_status="PAUSED",
        )
        execution.save(STATE, job)
        try:
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=inference")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            assert match and int(match[1]) == 1, (
                "Unknown dispatch result; inspect without repeating"
            )
            job.update(phase="submitted", pushed_at_jst=now())
            execution.save(STATE, job)
            read_with_deadline(
                lambda: execution.verify_remote_metadata("inference", metadata, 1), 90
            )
            job["remote_metadata_verified"] = True
        except Exception as error:
            job.update(
                phase="dispatch_requires_inspection",
                error_type=type(error).__name__,
                error_detail=str(error)[-1500:],
            )
            execution.save(STATE, job)
            raise
        execution.save(STATE, job)
    observe()


def observe():
    job = load(STATE)
    before = read_with_deadline(lambda: inspect(job), 90)
    assert before.get("matches_latest_version"), "Do not mix versions"
    log = ART / "comparison_v1_20261031.log"
    with log.open("w") as stdout, log.with_suffix(".stderr").open("w") as stderr:
        process = subprocess.Popen(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]],
            cwd=ROOT,
            env=execution.ENV,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
        )
        try:
            process.wait(timeout=45)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
    remote = read_with_deadline(lambda: inspect(job), 90)
    assert remote.get("matches_latest_version"), "Version changed while reading logs"
    text = log.read_text()
    stages = re.findall(r'"stage":\s*"([^"]+)"', text)
    job.update(
        observed_at_jst=now(),
        remote=remote,
        log_sha256=sha(log),
        latest_stage=stages[-1] if stages else None,
        input_verification_confirmed='"stage": "comparison_inputs_verified"' in text,
        log_error=log.with_suffix(".stderr").read_text()[-1500:],
    )
    status = remote.get("version_status", {}).get("status", "unknown")
    job["phase"] = "kaggle_" + status.lower()
    execution.save(STATE, job)
    record(job)
    print(
        json.dumps(
            {
                k: job[k]
                for k in (
                    "kernel",
                    "version",
                    "phase",
                    "latest_stage",
                    "input_verification_confirmed",
                    "observed_at_jst",
                )
            }
        )
    )


def record(job):
    compact = {k: v for k, v in job.items() if k != "remote"}
    compact["remote_status"] = job["remote"].get("version_status", {}).get("status", "unknown")
    status = "failed" if compact["remote_status"] in {"ERROR", "CANCEL_ACKNOWLEDGED"} else "running"
    execution.record({"execution.comparison_20261031": compact}, status)
    # Do not replace a version-specific failure diagnosis with generic polling text.
    if (ART / "comparison_failure_20261101.json").exists():
        return
    message = (
        f"{job['observed_at_jst']} train v11の最終adapterを使う比較inference v1を"
        f"{job.get('pushed_at_jst', '送信記録参照')}に1回push。"
        f"version指定状態={compact['remote_status']}、最新起動段階={job.get('latest_stage')}。"
        "公開129課題・外部確認38課題をadapterなし/ありで新規生成し、同じ採点条件で比較する。"
        "実際のadapter適用と解決数の比較結果は引き続き確認する。"
        " [比較実行証拠](artifacts/comparison_run_20261031.json)"
    )
    path = EXP / "SESSION_NOTES.md"
    text = re.sub(
        r"(?<=## 現在の作業\n).*?(?=\n## コマンドログ)",
        "\n- " + message + "\n",
        path.read_text(),
        flags=re.S,
    )
    text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1)
    if "## 次のアクション" in text:
        text = re.sub(
            r"(?<=## 次のアクション\n).*",
            "\n- v1の入力SHA照合、adapterの出力確率への適用、"
            "課題別結果と保存manifestを確認する。"
            "期限で途中保存した場合は欠落分を確認して継続する。"
            "定期automationはPAUSED。 "
            "[比較実行証拠](artifacts/comparison_run_20261031.json)\n",
            text,
            flags=re.S,
        )
    path.write_text(text)
    path = EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$",
        "- 次: 比較inference v1の入力検証・adapter適用・課題別採点と保存出力を確認する。"
        "定期automationはPAUSED。 [比較実行証拠](artifacts/comparison_run_20261031.json)",
        path.read_text(),
        count=1,
        flags=re.M,
    )
    path.write_text(text)
    path = EXP / "result.md"
    path.write_text(
        path.read_text().replace("## 実行証拠\n\n", "## 実行証拠\n\n- " + message + "\n\n", 1)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sync", "preflight", "verify", "launch", "observe"])
    args = parser.parse_args()
    {
        "sync": sync,
        "preflight": preflight,
        "verify": verify_package,
        "launch": launch,
        "observe": observe,
    }[args.command]()
