"""One authorized CPU preservation and one inference v2 dispatch, with pinned evidence."""
# ruff: noqa: I001 -- run_comparison sets the experiment import path first.

import argparse
import ast
import base64
import hashlib
import io
import json
import os
import re
import time
import zipfile

import requests
import run_comparison_20261031 as run
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

from build_comparison_preservation_20261101 import ASSET, DATASET, SOURCE
from prepare_comparison_preservation_20261101 import DIRECTORY, KIND, KERNEL
from prepare_comparison_v2_20261101 import V2
from retry_teacher_worker003_v4_20261023 import read_process
from run_audits_20261026 import chain


def checks():
    evidence = {}
    for target, marker in (
        ("check-exp", "files already formatted"),
        ("test-exp", " passed"),
        ("validate-exp", "experiment validation passed (strict)"),
    ):
        path = run.ART / f"comparison_resume_{target}_20261101.log"
        text = path.read_text()
        assert marker in text and "FAILED" not in text and " failed" not in text
        evidence[target] = dict(sha256=run.sha(path), path=str(path.relative_to(run.ROOT)))
    protected = run.load(run.ART / "comparison_setup_20261031.json")["protected_training_sha256"]
    assert all(run.sha(run.ROOT / path) == digest for path, digest in protected.items())
    return evidence


def package(kind):
    kernel_id = KERNEL if kind == KIND else run.load(run.STATE)["kernel"]
    run.execution.make(
        "prepare-kaggle-notebooks",
        f"EXTRA_ARGS=--notebook {kind} --no-src --run-on-push --kernel-id {kernel_id}",
    )
    folder = run.EXP / "kaggle" / kind
    metadata = run.load(folder / "kernel-metadata.json")
    source = SOURCE if kind == KIND else run.SOURCE
    expected_config = ASSET if kind == KIND else run.EXP / "config.yaml"
    notebook = run.load(folder / metadata["code_file"])
    assert notebook["cells"][1:] == run.load(source.with_suffix(".ipynb"))["cells"]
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
        assert set(archive.namelist()) == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = archive.read(name)
            assert (
                len(raw) == expected["bytes"]
                and hashlib.sha256(raw).hexdigest() == expected["sha256"]
            )
        assert archive.read("config.yaml") == expected_config.read_bytes()
        if kind == "inference":
            assert archive.read(run.SOURCE.name) == run.SOURCE.read_bytes()
    assert metadata["is_private"] and not metadata["enable_tpu"]
    assert metadata["id"] == kernel_id
    assert (folder / metadata["code_file"]).stat().st_size < 900_000
    if kind == KIND:
        assert (
            metadata["id"] == KERNEL and not metadata["enable_gpu"] and metadata["enable_internet"]
        )
        assert not metadata["kernel_sources"] and not metadata["model_sources"]
        assert metadata["dataset_sources"] == [DATASET]
    else:
        assert metadata["enable_gpu"] and metadata["machine_shape"] == "NvidiaL4"
        assert not metadata["enable_internet"] and KERNEL in metadata["kernel_sources"]
        assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
    return metadata, dict(
        all_embedded_files_verified=True,
        source_sha256=run.sha(source),
        config_sha256=run.sha(expected_config),
        package_sha256=run.sha(folder / metadata["code_file"]),
        metadata_sha256=run.sha(folder / "kernel-metadata.json"),
    )


def note(message):
    path = run.EXP / "SESSION_NOTES.md"
    text = re.sub(
        r"(?<=## 現在の作業\n).*?(?=\n## コマンドログ)",
        "\n- " + message + "\n",
        path.read_text(),
        flags=re.S,
    )
    text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1)
    path.write_text(text)


def launch(kind, cpu_retry=False):
    directory, version = (DIRECTORY, 2 if cpu_retry else 1) if kind == KIND else (V2, 2)
    state = directory / "run.json"
    with run.execution.execution_lock(run.ART / "execution.lock"):
        if cpu_retry:
            assert kind == KIND and run.load(DIRECTORY / "host_repair.json")["retry_authorized"]
            previous = run.load(state)
            assert previous["version"] == 1 and previous["phase"] == "failed"
            prior_remote = run.read_with_deadline(lambda: run.inspect(previous), 90)
            assert (
                prior_remote["matches_latest_version"]
                and prior_remote["version_status"]["status"] == "ERROR"
            )
            assert run.sha(SOURCE) == run.load(DIRECTORY / "host_repair.json")["source_after"]
            run.execution.save(DIRECTORY / "v1_before_host_repair/run.json", previous)
        else:
            assert not state.exists(), "Prior dispatch attempted; observe instead of pushing again"
        api = KaggleApi()
        api.authenticate()
        validation = checks()
        original = run.load(run.STATE)
        parent = run.read_with_deadline(lambda: run.inspect(original), 90)
        assert parent["matches_latest_version"] and parent["version_status"]["status"] == "ERROR"
        if kind == KIND:
            assert run.load(DIRECTORY / "dataset_registration.json")["ready"]
            assert api.dataset_status(DATASET) == "ready"
        else:
            saved = run.load(DIRECTORY / "run.json")
            assert saved["phase"] == "verified"
            remote = run.read_with_deadline(lambda: run.inspect(saved), 90)
            assert (
                remote["matches_latest_version"]
                and remote["version_status"]["status"] == "COMPLETE"
            )
            binding = run.load(V2 / "binding.json")
            assert binding["policy"] == run.execution.config()["comparison"]["resume_input"]
            assert run.sha(run.SOURCE) == binding["policy"]["resumed_source_sha256"]
            pages = run.read_with_deadline(
                lambda: api.competition_list_pages("gemma-4-developer-agent"), 90
            )
            guidance = next(page.content for page in pages if "accelerator" in page.name.lower())
            assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
            raw = run.execution.kaggle("quota", "--format", "json").stdout
            quota = json.loads(raw[raw.index("[") :])
            config = run.execution.config()
            limit = run.execution.quota_seconds(
                quota, 2, config["runtime"]["notebook_time_limit_hours"] * 3600, 600
            )
            config["runtime"]["gpu_session_limit_seconds"] = limit
            run.execution.write_config(config)
            run.execution.save(
                V2 / "preflight.json",
                dict(
                    at_jst=run.now(),
                    quota=quota,
                    multiplier=2,
                    guidance=guidance,
                    gpu_session_limit_seconds=limit,
                    inherited=147,
                    remaining=187,
                ),
            )
            note(
                f"{run.now()} 比較v2の送信前確認: 保存済み147件を継承し未処理187件を同条件で継続。"
                f"L4×4・internet無効・private・コンペ接続あり。GPU quota={quota}、公式倍率2、"
                f"実行上限{limit}秒。追加学習0、model/config各1、adapter有無2条件、"
                "初回比較の不足分のみ。既存の再比較条件を維持。 "
                "[再開前確認](artifacts/comparison_v2_resume_20261101/preflight.json)"
            )
        metadata, proof = package(kind)
        if kind == KIND:
            if not cpu_retry:
                run.read_with_deadline(lambda: chain.repair.ensure_new_kernel(api, metadata), 90)
            note(
                f"{run.now()} v1保存出力2,111ファイルの検証・保存をCPU Notebookで実行。"
                "private、internet有効、非公開カタログから同アカウントのv1出力だけを取得。"
                "GPU quotaはCPUのため対象外。 "
                "[保存検証](artifacts/comparison_preservation_v1_20261101/plan.json)"
            )
        job = dict(
            kind=kind,
            kernel=metadata["id"],
            version=version,
            phase="dispatching",
            at_jst=run.now(),
            launcher_pid=os.getpid(),
            package=proof,
            checks=validation,
            authorization="2026-11-01 user: 全ファイル検証後に147件を引き継ぎ修正版v2を1回実行",
            further_retry_authorized=False,
            automation_status="PAUSED",
        )
        run.execution.save(state, job)
        pushed = run.execution.make("push-kaggle-notebook", "NOTEBOOK=" + kind)
        match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
        assert match and int(match[1]) == version, (
            "Unknown push result; inspect instead of retrying"
        )
        job.update(phase="submitted", pushed_at_jst=run.now())
        run.execution.save(state, job)
        run.read_with_deadline(
            lambda: run.execution.verify_remote_metadata(kind, metadata, version), 90
        )
        job["remote_metadata_verified"] = True
        run.execution.save(state, job)
    observe(kind)


def read_small(url, target):
    try:
        with requests.get(url, stream=True, timeout=(20, 90)) as response:
            if response.status_code != 200:
                raise RuntimeError(f"Evidence HTTP {response.status_code}")
            raw = bytearray()
            for chunk in response.iter_content(65536):
                raw.extend(chunk)
                if len(raw) > 2 * 1024**2:
                    raise ValueError("Small evidence exceeds bound")
    except requests.RequestException as error:
        raise RuntimeError(type(error).__name__) from None
    target.write_bytes(raw)
    return json.loads(raw)


def verify_saved(job):
    api = KaggleApi()
    api.authenticate()
    prefix = "artifacts/comparison_preservation/"
    files, token = {}, None
    with api.build_kaggle_client() as client:
        for _ in range(50):
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = job["kernel"].split("/")
            request.version_label, request.page_size = f"v{job['version']}", 200
            if token:
                request.page_token = token
            result = run.read_with_deadline(
                lambda request=request: (
                    client.kernels.kernels_api_client.list_kernel_session_output(request)
                ),
                90,
            )
            files.update({item.file_name: item.url for item in result.files or []})
            token = result.next_page_token
            if not token:
                break
            time.sleep(2)
        else:
            raise ValueError("Preservation inventory too large")
    proof = read_small(files[prefix + "verification.json"], DIRECTORY / "verification.json")
    manifest = read_small(
        files[prefix + "preservation_manifest.json"], DIRECTORY / "preservation_manifest.json"
    )
    assert proof["manifest_sha256"] == run.sha(DIRECTORY / "preservation_manifest.json")
    assert proof["all_files_verified"] and proof["source_files_verified"] == 2111
    assert proof["sealed_files_verified"] == 2108
    assert proof["source_version"] == 1 and proof["source_kernel"] == run.load(run.STATE)["kernel"]
    for name in manifest["files"]:
        assert prefix + name in files
    original = run.load(run.ART / "comparison_v1_evidence_20261101/evidence_sha256.json")
    result_hashes = {
        name: digest for name, digest in original.items() if name.endswith("/result.json")
    }
    expected_results = {
        name: value["sha256"]
        for name, value in run.load(DIRECTORY / "plan.json")["files"].items()
        if name.endswith("/result.json")
    }
    assert proof["result_sha256"] == expected_results
    comparison_results = {
        name: digest
        for name, digest in proof["result_sha256"].items()
        if name.startswith("repeat_")
    }
    assert comparison_results == result_hashes and len(result_hashes) == 147
    assert {key: len(value) for key, value in proof["records"].items()} == {
        "base/public": 129,
        "base/external": 18,
    }
    assert proof["files_preserved"] == len(manifest["files"])
    job.update(
        phase="verified",
        receipt_sha256=run.sha(DIRECTORY / "verification.json"),
        verified_files=2111,
        inherited_results=147,
        published_files_present=True,
    )


def observe(kind):
    directory = DIRECTORY if kind == KIND else V2
    state = directory / "run.json"
    job = run.load(state)
    remote = run.read_with_deadline(lambda: run.inspect(job), 90)
    assert remote["matches_latest_version"]
    job.update(remote=remote, observed_at_jst=run.now())
    status = remote["version_status"]["status"]
    if kind == KIND and status == "COMPLETE":
        verify_saved(job)
    else:
        _, stdout, stderr, expired = read_process(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
        )
        after = run.read_with_deadline(lambda: run.inspect(job), 90)
        assert after["matches_latest_version"], "Version changed while reading logs"
        job["remote"] = after
        status = after["version_status"]["status"]
        log = directory / f"v{job['version']}.log"
        log.write_text(stdout)
        log.with_suffix(".stderr").write_text(stderr)
        job.update(
            log_sha256=run.sha(log),
            log_observation_timeout=expired,
            phase=(
                "failed"
                if status in {"ERROR", "CANCEL_ACKNOWLEDGED"}
                else (job["phase"] if job["phase"] == "partial_saved" else "finished")
                if status == "COMPLETE"
                else "running"
            ),
        )
        job["resume_confirmed"] = '"stage": "comparison_resumed"' in stdout
        job["catalog_confirmed"] = '"stage": "comparison_catalog_verified"' in stdout
    run.execution.save(state, job)
    compact = {k: v for k, v in job.items() if k != "remote"}
    compact["remote_status"] = status
    run.execution.record(
        {"execution.comparison_resume_20261101." + kind: compact},
        "failed"
        if job["phase"] == "failed"
        else ("debug_completed" if job["phase"] in {"partial_saved", "finished"} else "running"),
    )
    print(
        json.dumps(
            dict(
                kernel=job["kernel"],
                version=job["version"],
                phase=job["phase"],
                status=status,
                resume_confirmed=job.get("resume_confirmed"),
                at_jst=run.now(),
            )
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "launch", "observe", "retry-preservation"])
    parser.add_argument("kind", choices=[KIND, "inference"])
    args = parser.parse_args()
    if args.action == "prepare":
        _, proof = package(args.kind)
        print(json.dumps(proof))
    elif args.action == "retry-preservation":
        launch(args.kind, cpu_retry=True)
    else:
        {"launch": launch, "observe": observe}[args.action](args.kind)
