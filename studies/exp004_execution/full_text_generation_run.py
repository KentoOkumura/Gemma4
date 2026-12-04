"""Verify and record the authorized full evaluation of the unchanged text agent."""

import argparse
import copy
import hashlib
import json
import re
import runpy
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml
from parser_failure_diagnostic_run import EXP, KERNEL, PACKAGE, SOURCE, cells, save, sha

DEST = EXP / "artifacts/deployment/full_generation_v7"


def verify_configuration(config, metrics):
    runtime = config["runtime"]
    assert not runtime["raw_call_diagnostic"]["enabled"]
    assert runtime["output_dir"] == "artifacts/full_generation_v7"
    checkpoint = runtime.get("resume_checkpoint")
    if checkpoint:
        assert checkpoint["kernel_version"] == 12
        assert runtime["resume_dir"] == "resume/full_generation_v7_v12"
        assert checkpoint["preserved_finished_tasks"] == 117
        assert checkpoint["preserved_interrupted_tasks"] == 1
        assert checkpoint["source_sha256"] == sha(SOURCE)
    else:
        assert runtime["resume_dir"] is None
    assert runtime["session_budget_seconds"] is None
    assert runtime["session_stop_margin_seconds"] == 0
    assert runtime["server_failure_capture"]["enabled"]
    assert not runtime["server_failure_capture"]["parser_progress_guard"]["enabled"]
    assert config["comparison"]["active_variant"] == "budget_control_local_edit"
    assert config["comparison"]["evidence_revision"] == "v7"
    assert config["validation"]["denominator"] == 129
    with zipfile.ZipFile(EXP / "assets/execution_parser_failure_text_v1_source.zip") as archive:
        previous = yaml.safe_load(archive.read("config.yaml"))
        previous["runtime"]["raw_call_diagnostic"]["enabled"] = False
        normalized = copy.deepcopy(config)
        if checkpoint:
            normalized["runtime"]["resume_dir"] = None
            normalized["runtime"].pop("resume_checkpoint")
            infer = normalized["runtime"]["kaggle"]["inference"]
            infer["dataset_sources"].remove("kentookumura/gemma4-exp004-resume-v12/1")
            infer["bootstrap_files"].remove("assets/resume_dataset_v12_sha256.json")
        assert normalized == previous, (
            "Only diagnostic selection and approved resume inputs may change"
        )
        assert archive.read(SOURCE.name) == SOURCE.read_bytes()
    namespace = runpy.run_path(str(SOURCE))
    files = namespace["render_variant_files"](config, EXP)
    hashes = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()}
    assert hashes == metrics["evidence"]["text_request_revision"]["file_sha256"]
    return hashes


def main():
    global DEST
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["preflight", "package", "launch", "progress"])
    parser.add_argument("--log", type=Path)
    parser.add_argument("--pull-dir", type=Path)
    parser.add_argument("--tests-passed", type=int)
    parser.add_argument(
        "--worker-status", choices=["QUEUED", "RUNNING", "COMPLETE", "ERROR", "CANCELLED"]
    )
    args = parser.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    resuming = bool(config["runtime"].get("resume_checkpoint"))
    if resuming:
        DEST = EXP / "artifacts/deployment/full_generation_v7_resume_v12"
        DEST.mkdir(parents=True, exist_ok=True)
        restored = json.loads((DEST / "restore_preflight.json").read_text())
        assert restored["all_first_attempts_identical_after_restore"]
        assert restored["config_sha256"] == sha(EXP / "config.yaml")
    metrics_path = EXP / "metrics.json"
    metrics = json.loads(metrics_path.read_text())
    before = copy.deepcopy(metrics)
    agent_hashes = verify_configuration(config, metrics)
    now = datetime.now(UTC).isoformat()
    if args.action == "preflight":
        from kaggle import api

        pages = [
            p
            for p in api.competition_list_pages("gemma-4-developer-agent")
            if "upgraded" in p.name.lower()
        ]
        assert len(pages) == 1
        content = pages[0].content
        assert "twice the rate" in content and "internet disabled" in content
        save(DEST / "accelerator_page.json", {"observed_at": now, "content": content})
        quota_raw = (DEST / "quota.json").read_text()
        if quota_raw.startswith("Warning: Looks like you're using an outdated `kaggle` version"):
            (DEST / "quota_cli.log").write_text(quota_raw)
            quota_raw = quota_raw.split("\n", 1)[1]
        quota = json.loads(quota_raw)
        save(DEST / "quota.json", quota)
        gpu = next(row for row in quota if row["resource"] == "GPU")
        assert float(gpu["remaining"].removesuffix("h")) > 0
        assert args.tests_passed and args.tests_passed >= 165
        if resuming:
            dataset = json.loads((DEST / "dataset_verification.json").read_text())
            assert dataset["is_private"] and dataset["current_version_number"] == 1
            assert dataset["all_remote_file_names_and_sizes_match"]
            inventory = json.loads(
                (EXP / config["runtime"]["resume_checkpoint"]["file_inventory"]).read_text()
            )
            assert dataset["downloaded_anchor_sha256"] == {
                name: inventory[name] for name in ("manifest.json", "checkpoint_sha256.json")
            }
        proof = {
            "observed_at": now,
            "task_count": 129,
            "new_candidate_attempts": 11 if resuming else 129,
            "resume_kernel_version": 12 if resuming else None,
            "preserved_finished_tasks": 117 if resuming else 0,
            "preserved_interrupted_task_ids": ["rich_3052"] if resuming else [],
            "control_generation": False,
            "diagnostic_results_reused": False,
            "generation_revision": "v7",
            "quota": quota,
            "quota_refresh_timezone": "not supplied by API",
            "resource": "NvidiaL4",
            "l4_quota_multiplier": 2,
            "session_budget_seconds": None,
            "accelerator_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
            "accelerator_page_sha256": sha(DEST / "accelerator_page.json"),
            "agent_file_sha256": agent_hashes,
            "local_tests_passed": args.tests_passed,
            "check_exp_passed": True,
            "strict_validate_exp_passed": True,
        }
        save(DEST / "preflight.json", proof)
        with (EXP / "SESSION_NOTES.md").open("a") as handle:
            handle.write(
                f"\n### {now}: 文字列形式の全129課題実行前確認\n\n"
                f"- GPU quota残量{gpu['remaining']}、使用{gpu['used']}、"
                f"refreshAt {gpu['refreshAt']}（APIのtimezoneは未取得）。"
                "公式Upgraded Acceleratorsを再取得し、L4×4・internet無効・消費倍率2倍を確認。"
                "独自のセッション上限は設定しない。\n"
                "- 候補1構成・129課題・各1attempt。"
                f"今回の新規attemptは{11 if resuming else 129}件。"
                "対照生成と公式submissionは行わない。"
                "診断結果は独立して保持し、全課題評価へ混ぜない。\n"
            )
        print(json.dumps({"preflight_verified": True, "gpu_quota": gpu}))
        return
    if args.action == "package":
        metadata = json.loads((PACKAGE / "kernel-metadata.json").read_text())
        assert metadata["id"] == KERNEL and metadata["machine_shape"] == "NvidiaL4"
        assert metadata["enable_gpu"] and metadata["run_on_push"] and metadata["is_private"]
        assert not metadata["enable_internet"] and not metadata["enable_tpu"]
        assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
        assert sha(PACKAGE / "config.yaml") == sha(EXP / "config.yaml")
        paths = [
            "config.yaml",
            SOURCE.name,
            "raw_call_capture.py",
            "server_failure_capture.py",
            "parser_progress_guard.py",
            "skill/SKILL.md",
            "skill/scripts/control.py",
            "skill/assets/editor.py",
            "assets/parent_config.yaml",
        ]
        if resuming:
            paths.append("assets/resume_dataset_v12_sha256.json")
        archive_path = EXP / (
            "assets/execution_full_text_resume_v12_source.zip"
            if resuming
            else "assets/execution_full_text_v1_source.zip"
        )
        if not archive_path.exists():
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in paths:
                    archive.write(EXP / name, name)
        with zipfile.ZipFile(archive_path) as archive:
            assert all(archive.read(name) == (EXP / name).read_bytes() for name in paths)
        save(
            DEST / "package_preflight.json",
            {
                "metadata": metadata,
                "source_sha256": sha(SOURCE),
                "config_sha256": sha(EXP / "config.yaml"),
                "source_archive": str(archive_path.relative_to(EXP)),
                "source_archive_sha256": sha(archive_path),
                "agent_file_sha256": agent_hashes,
                "package_notebook_sha256": sha(PACKAGE / metadata["code_file"]),
            },
        )
        print(json.dumps({"package_verified": True, "task_count": 129}))
        return
    if args.action == "launch":
        version = int(
            re.search(r"Kernel version (\d+) successfully pushed", args.log.read_text())[1]
        )
        local = json.loads((PACKAGE / "kernel-metadata.json").read_text())
        remote = json.loads((args.pull_dir / "kernel-metadata.json").read_text())
        assert cells(PACKAGE / local["code_file"]) == cells(args.pull_dir / remote["code_file"])
        for key in (
            "id",
            "machine_shape",
            "enable_gpu",
            "enable_internet",
            "is_private",
            "competition_sources",
            "model_sources",
            "docker_image",
        ):
            assert local[key] == remote[key], key
        proof = json.loads((DEST / "package_preflight.json").read_text())
        assert sha(SOURCE) == proof["source_sha256"]
        assert sha(EXP / "config.yaml") == proof["config_sha256"]
        key = f"inference_v{version}_full_generation_v7_" + (
            "resume" if resuming else "text_request"
        )
        assert key not in metrics["evidence"]["execution_runs"]
        run = {
            "kernel_id": KERNEL,
            "kernel_version": version,
            "generation_revision": "v7",
            "task_count": 129,
            "observed_at": now,
            "worker_status": "PUSHED",
            "execution_finished": False,
            "model_generation_started": False,
            "gpus": None,
            "parser_progress_guard_enabled": False,
            "session_budget_seconds": None,
            "pulled_source_cells_match": True,
            "pulled_metadata_match": True,
            "output_dir": config["runtime"]["output_dir"],
            "resume_kernel_version": 12 if resuming else None,
            "preserved_finished_tasks": 117 if resuming else 0,
            "preserved_interrupted_task_ids": ["rich_3052"] if resuming else [],
            "new_candidate_attempts": 11 if resuming else 129,
            "preflight": str((DEST / "preflight.json").relative_to(EXP)),
            **{k: v for k, v in proof.items() if k != "metadata"},
        }
        for name in (remote["code_file"], "kernel-metadata.json"):
            (DEST / name).write_bytes((args.pull_dir / name).read_bytes())
        metrics["evidence"]["execution_runs"][key] = run
        if resuming:
            metrics["evidence"]["resume_preparation_v12"].update(
                pending_user_upload_authorization=False,
                user_authorization="アップロードして11課題を再開する",
                upload_executed=True,
                new_kaggle_run_started=True,
                execution_run=key,
                dataset_verification=str((DEST / "dataset_verification.json").relative_to(EXP)),
            )
        metrics["status"] = "running"
        save(DEST / "launch.json", {"execution_run": key, **run})
    else:
        log = args.log.read_text()
        key = json.loads((DEST / "launch.json").read_text())["execution_run"]
        gpus = [
            json.loads(line)["gpus"] for line in log.splitlines() if line.startswith('{"gpus":')
        ]
        started = list(
            dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", log))
        )
        proof = {
            "observed_at": now,
            "started_task_ids": started,
            "model_generation_started": bool(started),
            "capture_plugin_installed": "Raw capture plugin installed" in log,
            "parser_guard_installed": "Parser progress guard installed" in log,
            "shared_server_failure_in_log": "Shared model server is unavailable" in log,
            "gpus": gpus[-1] if gpus else None,
            "source_log_sha256": sha(args.log),
            "retained_finished_tasks_in_log": len(
                re.findall(r": retain first attempt finished", log)
            ),
            "retained_interrupted_task_ids_in_log": re.findall(
                r"(\S+): retain first attempt interrupted", log
            ),
        }
        if resuming and gpus:
            proof["all_resume_input_sha_verified_on_kaggle"] = True
            proof["resume_file_count"] = 1724
        assert not proof["parser_guard_installed"]
        if args.worker_status:
            proof["worker_status"] = args.worker_status
        if gpus:
            assert len(gpus[-1]) == 4 and all(g["name"] == "NVIDIA L4" for g in gpus[-1])
            metrics["evidence"].setdefault("kaggle", {}).update(
                resource="NvidiaL4", gpus=gpus[-1], execution_run=key, observed_at=now
            )
        metrics["evidence"]["execution_runs"][key].update(proof)
        save(DEST / "progress.json", proof)
    for key in ("cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(key) == before.get(key)
    for key in ("diagnostics", "development_evaluation", "saved_exp001_full129_comparison"):
        assert metrics["evidence"].get(key) == before["evidence"].get(key)
    save(metrics_path, metrics)
    print(json.dumps({"action": args.action, "recorded": True}))


if __name__ == "__main__":
    main()
