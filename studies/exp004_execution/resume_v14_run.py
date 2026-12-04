"""Verify, launch-record, and inspect the authorized four-task v14 continuation."""

import argparse
import copy
import hashlib
import json
import re
import runpy
import zipfile
from datetime import UTC, datetime

import yaml
from prepare_v14_resume import DATASET, DEST, EXP, SOURCE, save, sha
from seven_minute_generation_run import KERNEL, PACKAGE, cells


def verify():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    proof = json.loads((DEST / "restore_preflight.json").read_text())
    assert proof["all_first_attempts_identical_after_restore"]
    assert sha(EXP / "config.yaml") == proof["config_sha256"]
    assert sha(SOURCE) == proof["source_sha256"]
    with zipfile.ZipFile(EXP / "assets/execution_seven_minute_v8_source.zip") as archive:
        previous = yaml.safe_load(archive.read("config.yaml"))
        for name in archive.namelist():
            if name != "config.yaml":
                assert archive.read(name) == (EXP / name).read_bytes(), name
    normalized = copy.deepcopy(config)
    normalized["runtime"]["resume_dir"] = None
    normalized["runtime"].pop("resume_checkpoint")
    infer = normalized["runtime"]["kaggle"]["inference"]
    infer["dataset_sources"].remove(DATASET + "/1")
    infer["bootstrap_files"].remove("assets/resume_dataset_v14_sha256.json")
    assert normalized == previous, "Changes beyond resume inputs"
    nb = runpy.run_path(str(SOURCE))
    hashes = {
        name: hashlib.sha256(text.encode()).hexdigest()
        for name, text in nb["render_variant_files"](config, EXP).items()
    }
    assert hashes == proof["agent_file_sha256"]
    proof["generation_limits"] = nb["common_contract"](config)["generation_limits"]
    assert proof["generation_limits"]["max_time_minutes"] == 7
    proof["sampling"] = config["agent"]["sampling"]
    return config, proof


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["package", "preflight", "launch", "progress"])
    parser.add_argument("--log")
    parser.add_argument("--pull-dir")
    parser.add_argument("--tests-passed", type=int)
    args = parser.parse_args()
    config, proof = verify()
    now = datetime.now(UTC).isoformat()
    from pathlib import Path

    if args.action == "package":
        metadata = json.loads((PACKAGE / "kernel-metadata.json").read_text())
        assert metadata["id"] == KERNEL and metadata["machine_shape"] == "NvidiaL4"
        assert metadata["enable_gpu"] and metadata["is_private"] and metadata["run_on_push"]
        assert not metadata["enable_internet"] and not metadata["enable_tpu"]
        assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
        assert sha(PACKAGE / "config.yaml") == proof["config_sha256"]
        assert DATASET + "/1" in metadata["dataset_sources"]
        with zipfile.ZipFile(EXP / "assets/execution_seven_minute_v8_source.zip") as old:
            names = old.namelist() + ["assets/resume_dataset_v14_sha256.json"]
        snapshot = EXP / "assets/execution_seven_minute_resume_v14_source.zip"
        if not snapshot.exists():
            with zipfile.ZipFile(snapshot, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in names:
                    archive.write(EXP / name, name)
        with zipfile.ZipFile(snapshot) as archive:
            assert all(archive.read(name) == (EXP / name).read_bytes() for name in names)
        proof.update(
            metadata=metadata,
            source_archive=str(snapshot.relative_to(EXP)),
            source_archive_sha256=sha(snapshot),
            package_notebook_sha256=sha(PACKAGE / metadata["code_file"]),
        )
        save(DEST / "package_preflight.json", proof)
        print(json.dumps({"package_verified": True, "new_tasks": 4}))
        return
    if args.action == "preflight":
        from kaggle import api

        text = (DEST / "quota_cli.log").read_text()
        quota = json.loads(text[text.index("[") :])
        gpu = next(row for row in quota if row["resource"] == "GPU")
        assert float(gpu["remaining"].removesuffix("h")) > 0
        pages = [
            p
            for p in api.competition_list_pages("gemma-4-developer-agent")
            if "upgraded" in p.name.lower()
        ]
        assert len(pages) == 1
        assert "twice the rate" in pages[0].content and "internet disabled" in pages[0].content
        save(DEST / "accelerator_page.json", {"observed_at": now, "content": pages[0].content})
        assert args.tests_passed and args.tests_passed >= 169
        proof.update(
            observed_at=now,
            quota=quota,
            resource="NvidiaL4",
            l4_quota_multiplier=2,
            local_tests_passed=args.tests_passed,
            session_budget_seconds=None,
        )
        save(DEST / "preflight.json", proof)
        with (EXP / "SESSION_NOTES.md").open("a") as handle:
            handle.write(
                f"\n### {now}: version 14からの4課題再開・実行前確認\n\n"
                f"- GPU quota残量{gpu['remaining']}、使用{gpu['used']}、refreshAt "
                f"{gpu['refreshAt']}（API timezone未取得）。公式Upgraded Acceleratorsで"
                "L4×4・internet無効・消費倍率2倍を確認。独自セッション上限は設定しない。\n"
                f"- {args.tests_passed}テストと対象実験の検証が通過。終了124件・中断1件を保持し、"
                "同じ7分設定で未開始4課題だけを実行する。対照生成・公式提出なし。\n"
            )
        print(json.dumps({"preflight_verified": True, "gpu": gpu}))
        return
    metrics_path = EXP / "metrics.json"
    metrics = json.loads(metrics_path.read_text())
    before = copy.deepcopy(metrics)
    if args.action == "launch":
        text = Path(args.log).read_text()
        match = re.search(r"Kernel version (\d+) successfully pushed", text)
        assert match and "Maximum batch" not in text
        version = int(match[1])
        local = json.loads((PACKAGE / "kernel-metadata.json").read_text())
        remote_dir = Path(args.pull_dir)
        remote = json.loads((remote_dir / "kernel-metadata.json").read_text())
        assert cells(PACKAGE / local["code_file"]) == cells(remote_dir / remote["code_file"])
        for name in (
            "id",
            "machine_shape",
            "enable_gpu",
            "enable_internet",
            "is_private",
            "competition_sources",
            "model_sources",
            "docker_image",
        ):
            assert remote[name] == local[name], name
        assert {"/".join(s.split("/")[:2]) for s in local["dataset_sources"]} == set(
            remote["dataset_sources"]
        )
        package = json.loads((DEST / "package_preflight.json").read_text())
        for name in ("source_sha256", "config_sha256", "agent_file_sha256"):
            assert package[name] == proof[name], name
        dataset = json.loads((DEST / "dataset_verification.json").read_text())
        assert dataset["is_private"] and dataset["all_remote_file_names_and_sizes_match"]
        key = f"inference_v{version}_full_generation_v8_resume"
        assert key not in metrics["evidence"]["execution_runs"], "Run already recorded"
        run = {
            **proof,
            "observed_at": now,
            "kernel_id": KERNEL,
            "kernel_version": version,
            "generation_revision": "v8",
            "worker_status": "PUSHED",
            "execution_finished": False,
            "model_generation_started": False,
            "gpus": None,
            "new_candidate_attempts": 4,
            "session_budget_seconds": None,
            "parser_progress_guard_enabled": False,
            "pulled_source_cells_match": True,
            "pulled_metadata_match": True,
            "dataset_version_numbers_returned_by_pull": False,
            "output_dir": config["runtime"]["output_dir"],
            "dataset_verification": str((DEST / "dataset_verification.json").relative_to(EXP)),
            "preflight": str((DEST / "preflight.json").relative_to(EXP)),
        }
        save(DEST / "launch.json", {"execution_run": key, **run})
        metrics["evidence"]["execution_runs"][key] = run
        metrics["evidence"]["resume_preparation_v14"].update(
            pending_user_upload_authorization=False,
            user_authorization="アップロードして4課題を再開する",
            upload_executed=True,
            new_kaggle_run_started=True,
            execution_run=key,
            dataset_verification=str((DEST / "dataset_verification.json").relative_to(EXP)),
        )
        metrics["status"] = "running"
    else:
        text = Path(args.log).read_text()
        key = json.loads((DEST / "launch.json").read_text())["execution_run"]
        gpus = [
            json.loads(line)["gpus"] for line in text.splitlines() if line.startswith('{"gpus":')
        ]
        started = list(
            dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", text))
        )
        assert set(started) <= set(proof["pending_task_ids"]), "Unexpected new task"
        retained = set(re.findall(r"(\S+): retain first attempt finished", text))
        interrupted = set(re.findall(r"(\S+): retain first attempt interrupted", text))
        limits = [
            json.loads(line)["generation_limits"]
            for line in text.splitlines()
            if line.startswith('{"experiment":') and '"generation_limits"' in line
        ]
        if limits:
            assert limits[-1] == proof["generation_limits"]
        if started:
            assert len(retained) == 124 and interrupted == {"rich_3067"}
        assert "Parser progress guard installed" not in text
        observed = {
            "observed_at": now,
            "started_task_ids": started,
            "model_generation_started": bool(started),
            "notebook_execution_observed": bool(gpus),
            "gpus": gpus[-1] if gpus else None,
            "all_resume_input_sha_verified_on_kaggle": bool(limits),
            "retained_finished_tasks_in_log": len(retained),
            "retained_interrupted_task_ids_in_log": sorted(interrupted),
            "source_log_sha256": sha(Path(args.log)),
        }
        status_path = DEST / "status.log"
        if status_path.exists():
            status_text = status_path.read_text()
            status_match = re.search(r'has status "KernelWorkerStatus\.([A-Z_]+)"', status_text)
            if status_match and KERNEL in status_text:
                observed["worker_status"] = status_match[1]
                observed["worker_status_evidence"] = str(status_path.relative_to(EXP))
        if gpus:
            assert len(gpus[-1]) == 4 and all(row["name"] == "NVIDIA L4" for row in gpus[-1])
            metrics["evidence"].setdefault("kaggle", {}).update(
                resource="NvidiaL4", gpus=gpus[-1], execution_run=key, observed_at=now
            )
        metrics["evidence"]["execution_runs"][key].update(observed)
        save(DEST / "progress.json", observed)
    for name in ("cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(name) == before.get(name)
    save(metrics_path, metrics)
    print(json.dumps({"action": args.action, "recorded": True}))


if __name__ == "__main__":
    main()
