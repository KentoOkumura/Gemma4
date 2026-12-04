"""Audit and record the authorized v8 seven-minute, 129-task Kaggle run."""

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

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
SOURCE = EXP / f"{EXP.name}_inference.py"
PACKAGE = EXP / "kaggle/inference"
DEST = EXP / "artifacts/deployment/full_generation_v8"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def cells(path):
    return [
        (c["cell_type"], "".join(c["source"])) for c in json.loads(Path(path).read_text())["cells"]
    ]


def audit():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    old = yaml.safe_load((EXP / "assets/budget_7min_parent_config.yaml").read_text())
    assert config["candidate"]["evaluation"] == {"max_time_minutes": 7}
    assert config["runtime"]["output_dir"] == "artifacts/full_generation_v8"
    assert config["runtime"]["resume_dir"] is None
    assert "resume_checkpoint" not in config["runtime"]
    assert config["comparison"]["revision"] == config["comparison"]["evidence_revision"] == "v8"
    assert not config["runtime"]["raw_call_diagnostic"]["enabled"]
    assert config["runtime"]["session_budget_seconds"] is None
    assert config["runtime"]["session_stop_margin_seconds"] == 0
    normalized = copy.deepcopy(config)
    normalized["candidate"].pop("evaluation")
    normalized["candidate"]["instruction"] = normalized["candidate"]["instruction"].replace(
        "7-minute", "8-minute"
    )
    normalized["implementation_file_sha256"]["skill/SKILL.md"] = old["implementation_file_sha256"][
        "skill/SKILL.md"
    ]
    for key in ("revision", "evidence_revision"):
        normalized["comparison"][key] = old["comparison"][key]
    for key in ("output_dir", "resume_dir", "resume_checkpoint"):
        normalized["runtime"][key] = old["runtime"][key]
    for key in ("dataset_sources", "bootstrap_files"):
        current = config["runtime"]["kaggle"]["inference"][key]
        removed = (
            "kentookumura/gemma4-exp004-resume-v12/1"
            if key == "dataset_sources"
            else "assets/resume_dataset_v12_sha256.json"
        )
        assert current == [v for v in old["runtime"]["kaggle"]["inference"][key] if v != removed]
        normalized["runtime"]["kaggle"]["inference"][key] = old["runtime"]["kaggle"]["inference"][
            key
        ]
    assert normalized == old, "Unapproved configuration change"
    nb = runpy.run_path(str(SOURCE), run_name="v8_audit")
    files = nb["render_variant_files"](config, EXP)
    with zipfile.ZipFile(EXP / "assets/submission_v13.zip") as archive:
        previous = {name: archive.read(name).decode() for name in archive.namelist()}
    expected = dict(previous)
    expected["eval_config.yaml"] = expected["eval_config.yaml"].replace(
        "max_time_minutes: 8", "max_time_minutes: 7"
    )
    for name in ("prompts/system.md", "skills/budget-control/SKILL.md"):
        expected[name] = expected[name].replace("8-minute", "7-minute")
    assert files == expected, "Agent changed beyond time and matching descriptions"
    frozen = runpy.run_path(str(DEST / "parent_inference.py"), run_name="v7_audit")
    assert nb["evaluation_source_sha"]() == frozen["evaluation_source_sha"]()
    directory, archive = nb["package_agent"](config, DEST / "agent", base_dir=EXP)
    assert config["validation"]["denominator"] == 129
    proof = {
        "source_sha256": sha(SOURCE),
        "config_sha256": sha(EXP / "config.yaml"),
        "parent_config_sha256": sha(EXP / "assets/budget_7min_parent_config.yaml"),
        "parent_agent_sha256": sha(EXP / "assets/submission_v13.zip"),
        "agent_archive": str(archive.relative_to(EXP)),
        "agent_sha256": sha(archive),
        "agent_file_sha256": {name: sha(directory / name) for name in files},
        "generation_limits": nb["effective_evaluation"](config),
        "sampling": config["agent"]["sampling"],
        "evaluation_source_sha256": nb["evaluation_source_sha"](),
        "only_time_limit_and_its_descriptions_changed": True,
        "all_other_configuration_preserved_except_new_run_paths_and_revision": True,
        "task_count": 129,
        "new_candidate_attempts": 129,
        "control_generation": False,
        "session_budget_seconds": None,
        "old_results_reused": False,
    }
    return config, proof


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["audit", "preflight", "package", "launch", "progress"])
    parser.add_argument("--log", type=Path)
    parser.add_argument("--pull-dir", type=Path)
    parser.add_argument("--tests-passed", type=int)
    args = parser.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    config, proof = audit()
    now = datetime.now(UTC).isoformat()
    proof["observed_at"] = now
    metrics_path = EXP / "metrics.json"
    metrics = json.loads(metrics_path.read_text())
    before = copy.deepcopy(metrics)
    if args.action == "audit":
        save(DEST / "time_only_audit.json", proof)
        metrics["evidence"]["time_budget_revision_v8"] = proof
    elif args.action == "preflight":
        from kaggle import api

        quota_text = (DEST / "quota_cli.log").read_text()
        quota = json.loads(quota_text[quota_text.index("[") :])
        gpu = next(row for row in quota if row["resource"] == "GPU")
        assert float(gpu["remaining"].removesuffix("h")) > 0, "GPU quota exhausted"
        pages = api.competition_list_pages("gemma-4-developer-agent")
        pages = [p for p in pages if "upgraded" in p.name.lower()]
        assert len(pages) == 1
        content = pages[0].content
        assert "twice the rate" in content and "internet disabled" in content
        save(DEST / "accelerator_page.json", {"observed_at": now, "content": content})
        assert args.tests_passed and args.tests_passed >= 169
        proof.update(
            quota=quota,
            local_tests_passed=args.tests_passed,
            resource="NvidiaL4",
            l4_quota_multiplier=2,
            quota_refresh_timezone="not supplied by API",
            accelerator_source="https://www.kaggle.com/competitions/"
            "gemma-4-developer-agent/overview/upgraded-accelerators",
        )
        save(DEST / "preflight.json", proof)
        with (EXP / "SESSION_NOTES.md").open("a") as handle:
            handle.write(
                f"\n### {now}: 7分構成の実行前確認\n\n"
                f"- GPU quota残量{gpu['remaining']}、使用{gpu['used']}、refreshAt "
                f"{gpu['refreshAt']}（API timezone未取得）。公式案内でL4×4・internet無効・"
                "消費倍率2倍を再確認。独自のセッション上限は設定しない。\n"
                f"- 対象実験の{args.tests_passed}テスト、check-exp、validate-expが通過。"
                "候補1構成・全129課題・各1attempt。旧結果の継ぎ足し・対照生成・公式提出は行わない。\n"
            )
        print(json.dumps({"preflight_verified": True, "gpu": gpu}))
        return
    elif args.action == "package":
        metadata = json.loads((PACKAGE / "kernel-metadata.json").read_text())
        assert metadata["id"] == KERNEL and metadata["machine_shape"] == "NvidiaL4"
        assert metadata["enable_gpu"] and metadata["is_private"] and metadata["run_on_push"]
        assert not metadata["enable_internet"] and not metadata["enable_tpu"]
        assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
        assert sha(PACKAGE / "config.yaml") == proof["config_sha256"]
        proof.update(
            metadata=metadata, package_notebook_sha256=sha(PACKAGE / metadata["code_file"])
        )
        names = [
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
        snapshot = EXP / "assets/execution_seven_minute_v8_source.zip"
        if not snapshot.exists():
            with zipfile.ZipFile(snapshot, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in names:
                    archive.write(EXP / name, name)
        with zipfile.ZipFile(snapshot) as archive:
            assert all(archive.read(name) == (EXP / name).read_bytes() for name in names)
        proof.update(
            source_archive=str(snapshot.relative_to(EXP)), source_archive_sha256=sha(snapshot)
        )
        save(DEST / "package_preflight.json", proof)
        print(json.dumps({"package_verified": True, "metadata": metadata}))
        return
    elif args.action == "launch":
        log = args.log.read_text()
        match = re.search(r"Kernel version (\d+) successfully pushed", log)
        assert match and "Maximum batch" not in log, "Push not confirmed"
        version = int(match[1])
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
        assert {"/".join(value.split("/")[:2]) for value in local["dataset_sources"]} == set(
            remote["dataset_sources"]
        ), "Dataset owner/slug differs"
        packaged = json.loads((DEST / "package_preflight.json").read_text())
        assert proof["config_sha256"] == packaged["config_sha256"]
        assert proof["source_sha256"] == packaged["source_sha256"]
        key = f"inference_v{version}_full_generation_v8_seven_minutes"
        assert key not in metrics["evidence"]["execution_runs"], "Run already recorded"
        proof.update(
            kernel_id=KERNEL,
            kernel_version=version,
            generation_revision="v8",
            worker_status="PUSHED",
            execution_finished=False,
            model_generation_started=False,
            gpus=None,
            output_dir=config["runtime"]["output_dir"],
            pulled_source_cells_match=True,
            pulled_metadata_match=True,
            pulled_dataset_owner_slugs_match=True,
            dataset_version_numbers_returned_by_pull=False,
            dataset_content_verification="pinned SHA checks run before task generation",
            parser_progress_guard_enabled=False,
            package_preflight=str((DEST / "package_preflight.json").relative_to(EXP)),
        )
        save(DEST / "launch.json", {"execution_run": key, **proof})
        metrics["evidence"]["execution_runs"][key] = proof
        metrics["status"] = "running"
    else:
        log = args.log.read_text()
        key = json.loads((DEST / "launch.json").read_text())["execution_run"]
        gpus = [
            json.loads(line)["gpus"] for line in log.splitlines() if line.startswith('{"gpus":')
        ]
        limits = [
            json.loads(line)["generation_limits"]
            for line in log.splitlines()
            if line.startswith('{"experiment":') and '"generation_limits"' in line
        ]
        if limits:
            assert limits[-1]["max_time_minutes"] == 7
        started = list(
            dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", log))
        )
        assert "retain first attempt" not in log
        assert "Parser progress guard installed" not in log
        progress = {
            "observed_at": now,
            "started_task_ids": started,
            "model_generation_started": bool(started),
            "notebook_execution_observed": bool(gpus),
            "runtime_input_sha_checks_passed_before_generation": bool(started),
            "gpus": gpus[-1] if gpus else None,
            "logged_generation_limits": limits[-1] if limits else None,
            "source_log_sha256": sha(args.log),
        }
        if gpus:
            assert len(gpus[-1]) == 4 and all(g["name"] == "NVIDIA L4" for g in gpus[-1])
            metrics["evidence"].setdefault("kaggle", {}).update(
                resource="NvidiaL4", gpus=gpus[-1], execution_run=key, observed_at=now
            )
        metrics["evidence"]["execution_runs"][key].update(progress)
        save(DEST / "progress.json", progress)
    for key in ("cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(key) == before.get(key)
    assert metrics["evidence"].get("generation_revisions") == before["evidence"].get(
        "generation_revisions"
    )
    save(metrics_path, metrics)
    print(
        json.dumps(
            {
                "action": args.action,
                "recorded": True,
                "generation_limits": proof["generation_limits"],
            }
        )
    )


if __name__ == "__main__":
    main()
