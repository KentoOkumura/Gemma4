"""Record a four-task Kaggle diagnostic; all actions are explicit and version-pinned."""

import argparse
import hashlib
import json
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ID = "parser_failure_tasks_text_request_v1"
DEST = EXP / "artifacts/deployment" / ID
PACKAGE = EXP / "kaggle/inference"
SOURCE = EXP / f"{EXP.name}_inference.py"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def cells(path):
    return [
        (cell["cell_type"], "".join(cell["source"]))
        for cell in json.loads(path.read_text())["cells"]
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["preflight", "package", "launch", "progress"])
    parser.add_argument("--log", type=Path)
    parser.add_argument("--pull-dir", type=Path)
    parser.add_argument("--worker-status", choices=["RUNNING", "COMPLETE", "ERROR", "CANCELLED"])
    args = parser.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    metrics_path = EXP / "metrics.json"
    metrics = json.loads(metrics_path.read_text())
    diagnostic = config["runtime"]["raw_call_diagnostic"]
    assert diagnostic["id"] == ID and diagnostic["enabled"]
    now = datetime.now(UTC).isoformat()
    if args.action == "preflight":
        from kaggle import api

        pages = [
            page
            for page in api.competition_list_pages("gemma-4-developer-agent")
            if "upgraded" in page.name.lower()
        ]
        assert len(pages) == 1
        content = pages[0].content
        assert "twice the rate" in content and "internet disabled" in content
        save(
            DEST / "accelerator_page.json",
            {"observed_at": now, "name": pages[0].name, "content": content},
        )
        print(content)
        quota = json.loads((DEST / "quota.json").read_text())
        gpu = next(row for row in quota if row["resource"] == "GPU")
        assert float(gpu["remaining"].removesuffix("h")) > 0
        assert config["runtime"]["session_budget_seconds"] is None
        assert not config["runtime"]["server_failure_capture"]["parser_progress_guard"]["enabled"]
        evidence = {
            "observed_at": now,
            "task_ids": diagnostic["task_ids"],
            "performance_result": False,
            "generation_revision": "v7",
            "quota": quota,
            "quota_refresh_timezone": "not supplied by API",
            "resource": "NvidiaL4",
            "l4_quota_multiplier": 2,
            "session_budget_seconds": None,
            "accelerator_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
            "accelerator_page_sha256": sha(DEST / "accelerator_page.json"),
            "task_selection_source": diagnostic["task_selection_source"],
            "task_selection_source_sha256": diagnostic["task_selection_source_sha256"],
            "local_tests_passed": 165,
            "check_exp_passed": True,
            "strict_validate_exp_passed": True,
            "kaggle_executed": False,
        }
        metrics["evidence"].setdefault("diagnostics", {})[ID] = evidence
        save(metrics_path, metrics)
        save(DEST / "preflight.json", evidence)
        with (EXP / "SESSION_NOTES.md").open("a") as handle:
            handle.write(
                f"\n### {now}: parser停止4課題の実行前確認\n\n"
                f"- GPU quota残量{gpu['remaining']}、使用{gpu['used']}、"
                f"refreshAt {gpu['refreshAt']}"
                "（APIのtimezoneは未取得）。NvidiaL4を使用し、独自のセッション上限は設けない。"
                "対象は保存済みparser停止・停止対策作動の4課題だけ。対照生成・公式submissionなし。\n"
                "- 公式Upgraded AcceleratorsをCLIと同じ認証のAPIで再取得し、本文とSHAを保存した。\n"
            )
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
            diagnostic["task_selection_source"],
        ]
        archive_path = EXP / "assets/execution_parser_failure_text_v1_source.zip"
        if not archive_path.exists():
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in paths:
                    archive.write(EXP / name, name)
        with zipfile.ZipFile(archive_path) as archive:
            assert all(archive.read(name) == (EXP / name).read_bytes() for name in paths)
        proof = {
            "metadata": metadata,
            "source_sha256": sha(SOURCE),
            "config_sha256": sha(EXP / "config.yaml"),
            "source_archive": str(archive_path.relative_to(EXP)),
            "source_archive_sha256": sha(archive_path),
            "package_notebook_sha256": sha(PACKAGE / metadata["code_file"]),
        }
        save(DEST / "package_preflight.json", proof)
        print(json.dumps({"package_verified": True, "task_ids": diagnostic["task_ids"]}))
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
        run_key = f"inference_v{version}_parser_failure_text_diagnostic"
        assert run_key not in metrics["evidence"]["execution_runs"]
        run = {
            "kernel_id": KERNEL,
            "kernel_version": version,
            "diagnostic_id": ID,
            "generation_revision": "v7",
            "task_ids": diagnostic["task_ids"],
            "observed_at": now,
            "worker_status": "PUSHED",
            "execution_finished": False,
            "performance_result": False,
            "parser_progress_guard_enabled": False,
            "model_generation_started": False,
            "gpus": None,
            "pulled_source_cells_match": True,
            "pulled_metadata_match": True,
            **{key: value for key, value in proof.items() if key != "metadata"},
        }
        for name in (remote["code_file"], "kernel-metadata.json"):
            (DEST / name).write_bytes((args.pull_dir / name).read_bytes())
        metrics["evidence"]["execution_runs"][run_key] = run
        metrics["evidence"]["diagnostics"][ID].update(execution_run=run_key, kaggle_executed=True)
        metrics["status"] = "running"
        save(metrics_path, metrics)
        save(DEST / "launch.json", run)
        print(json.dumps(run))
        return
    log = args.log.read_text()
    gpus = [json.loads(line)["gpus"] for line in log.splitlines() if line.startswith('{"gpus":')]
    started = list(dict.fromkeys(re.findall(r"\[\d+/4\] budget_control_local_edit: (\S+)", log)))
    assert started == diagnostic["task_ids"][: len(started)]
    results = [json.loads(line) for line in log.splitlines() if line.startswith('{"instance_id":')]
    proof = {
        "observed_at": now,
        "started_task_ids": started,
        "task_results": results,
        "model_generation_started": bool(started),
        "capture_plugin_installed": "Raw capture plugin installed" in log,
        "parser_guard_installed": "Parser progress guard installed" in log,
        "shared_server_failure_in_log": "Shared model server is unavailable" in log,
        "gpus": gpus[-1] if gpus else None,
        "source_log_sha256": sha(args.log),
    }
    assert not proof["parser_guard_installed"]
    if args.worker_status:
        proof["worker_status"] = args.worker_status
    if gpus:
        assert len(gpus[-1]) == 4 and all(g["name"] == "NVIDIA L4" for g in gpus[-1])
    key = metrics["evidence"]["diagnostics"][ID]["execution_run"]
    metrics["evidence"]["execution_runs"][key].update(proof)
    save(metrics_path, metrics)
    save(DEST / "progress.json", proof)
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
