"""Dispatch the explicitly authorized env_verify v2 once, retaining v1 evidence."""

import argparse
import copy
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import continue_environment_repair as continuation
import run_environment_repair as repair
from kaggle.api.kaggle_api_extended import KaggleApi

execution = repair.execution
EXP = repair.EXP
REPORT = execution.ARTIFACTS / "env_verify_v2_retry_20261020.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(resume_local_validation=False):
    with execution.execution_lock(continuation.LOCK):
        with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
            state = json.loads(repair.STATE.read_text())
            prior_attempt = None
            if REPORT.exists():
                if not resume_local_validation:
                    raise RuntimeError("This single retry authorization is already recorded")
                prior_attempt = json.loads(REPORT.read_text())
                assert prior_attempt["phase"] == "dispatching"
                assert "pushed_at" not in prior_attempt and "version" not in prior_attempt
                assert "local_validation_recovery" not in prior_attempt
                failed_log = execution.ARTIFACTS / "env_verify_v2_retry_20261020.log"
                failure = failed_log.read_text()
                assert "Kaggle metadata validation failed: prepared package is stale" in failure
                assert ".venv/bin/kaggle kernels push" not in failure
                assert state["jobs"]["env_verify"]["phase"] == "dispatching"
                previous = copy.deepcopy(state["history"]["env_verify"]["1"])
            else:
                assert not resume_local_validation
                previous = copy.deepcopy(state["jobs"]["env_verify"])
            prepared = copy.deepcopy(state["jobs"]["env_prepare"])
            assert previous["phase"] == "failed" and previous["version"] == 1
            assert prepared["phase"] == "verified" and prepared["version"] == 1
            value = execution.config()
            plan = value["external_data"]["environment_repair"]
            assert state["plan_sha256"] == plan["plan_sha256"]
            protected = {
                path: path.read_bytes()
                for path in [
                    EXP / "config.yaml",
                    execution.ARTIFACTS / "teacher_preparation_state.json",
                    execution.ARTIFACTS / "dependency_parallel_state.json",
                ]
            }
            teacher = json.loads(protected[execution.ARTIFACTS / "teacher_preparation_state.json"])
            assert teacher["data"]["phase"] == "blocked" and teacher["data"]["version"] == 3
            metrics = json.loads((EXP / "metrics.json").read_text())
            history = metrics["evidence"]["execution"]["jobs"]["env_verify"]
            assert set(history) == {"1"} and history["1"]["outcome"] == "failed"
            previous_metrics = copy.deepcopy(history["1"])
            fixed = json.loads(
                (execution.ARTIFACTS / "env_verify_v1_failure_repair_20261020.json").read_text()
            )
            for name, expected in fixed["source_sha256"].items():
                assert sha(EXP / name) == expected, name
            for check in fixed["checks"].values():
                assert sha(Path(check["path"])) == check["sha256"]
            package = EXP / "kaggle/env_verify"
            # Record updates after the prior validation changed embedded metrics.
            # Regenerate from the exact tested sources before attempting any push.
            execution.make(
                "prepare-kaggle-notebooks",
                "EXTRA_ARGS=--notebook env_verify --no-src --run-on-push",
            )
            metadata = json.loads((package / "kernel-metadata.json").read_text())
            package_sha = sha(package / metadata["code_file"])
            assert metadata == previous["metadata"]
            assert metadata["is_private"] and metadata["run_on_push"]
            assert not any(metadata[k] for k in ("enable_gpu", "enable_tpu", "enable_internet"))
            assert not metadata.get("machine_shape") and not metadata["model_sources"]
            assert (
                metadata["kernel_sources"]
                == value["runtime"]["kaggle"]["env_verify"]["kernel_sources"]
            )

            api = KaggleApi()
            api.authenticate()
            old_remote = repair.remote_state(api, previous["kernel"], 1)
            assert old_remote["latest_version"] == 1 and old_remote["status"]["status"] == "ERROR"
            prepare_remote = repair.remote_state(api, prepared["kernel"], 1)
            assert prepare_remote["latest_version"] == 1
            assert prepare_remote["status"]["status"] == "COMPLETE"
            output = execution.ARTIFACTS / "kaggle_outputs/env_prepare-v1"
            folder = "artifacts/environment_repair/"
            manifest, manifest_sha = repair.fetch_json(
                api, prepared["kernel"], 1, folder + "input_manifest.json", output
            )
            proof, _ = repair.fetch_json(
                api, prepared["kernel"], 1, folder + "verification.json", output
            )
            assert manifest_sha == prepared["manifest_sha256"] == proof["manifest_sha256"]
            assert (
                manifest_sha
                == value["external_data"]["environment_repair_validation"][
                    "prepared_manifest_sha256"
                ]
            )
            assert (
                proof["all_files_verified"]
                and proof["verified_files"] == len(manifest["files"]) == 5590
            )
            assert manifest["tasks"] == manifest["ready_tasks"] == plan["task_ids"]
            assert not manifest["failed_tasks"]
            assert manifest["plan_sha256"] == plan["plan_sha256"]
            at = repair.now()
            report = {
                "authorized_at": at,
                "authorization": "User: 再実行してください; one repaired env_verify v2 only",
                "authorized_kernel": previous["kernel"],
                "authorized_version": 2,
                "max_additional_pushes": 1,
                "phase": "dispatching",
                "previous_job": previous,
                "remote_before": old_remote,
                "preparation_remote": prepare_remote,
                "prepared_manifest_sha256": manifest_sha,
                "prepared_verified_files": proof["verified_files"],
                "repair_evidence": fixed,
                "dispatched_package_sha256": package_sha,
                "metadata": metadata,
                "recurring_monitor": "PAUSED",
                "data_retry_performed": False,
            }
            if prior_attempt:
                report["authorized_at"] = prior_attempt["authorized_at"]
                report["local_validation_recovery"] = {
                    "at": at,
                    "failure_log": str(failed_log),
                    "failure_log_sha256": sha(failed_log),
                    "reason": "Stale embedded metrics; validation rejected before Kaggle push",
                    "remote_version_still_one": old_remote,
                }
            execution.save(REPORT, report)
            state.setdefault("history", {}).setdefault("env_verify", {})["1"] = previous
            state["jobs"]["env_verify"] = {
                "phase": "dispatching",
                "at": at,
                "metadata": metadata,
                "authorization_evidence": str(REPORT),
                "expected_version": 2,
            }
            execution.save(repair.STATE, state)
            notes = EXP / "SESSION_NOTES.md"
            at_jst = datetime.fromisoformat(at).astimezone(ZoneInfo("Asia/Tokyo")).isoformat()
            notes.write_text(
                notes.read_text().replace(
                    "## コマンドログ\n\n",
                    "## コマンドログ\n\n"
                    f"- {at_jst} "
                    "`env_verify v2`の1回再実行をユーザーが承認。push前にprivate CPU・"
                    "internet無効・GPU/TPU無効・固定Dockerと入力SHAを照合。"
                    "準備用v1の4課題・全5,590ファイルの検証証拠を再確認。GPU quota消費なし。\n\n",
                    1,
                )
            )
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=env_verify")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            if not match:
                raise RuntimeError("Push result uncertain; no further automatic push")
            version = int(match[1])
            report.update(phase="pushed", version=version, pushed_at=repair.now())
            execution.save(REPORT, report)
            assert version == 2, "Unexpected version; inspect without another push"
            job = state["jobs"]["env_verify"]
            job.update(
                phase="running",
                version=version,
                kernel=metadata["id"],
                pushed_at=report["pushed_at"],
            )
            execution.save(repair.STATE, state)
            execution.event(
                "notebook_started",
                kind="env_verify",
                kernel=metadata["id"],
                version=version,
                metadata=metadata,
            )
            execution.record(
                {
                    "execution.env_verify_v2_retry_20261020": report,
                    "execution.environment_repair_run": {
                        "state": str(repair.STATE),
                        "stage": "env_verify",
                        "plan_sha256": plan["plan_sha256"],
                        "data_retry_performed": False,
                    },
                },
                status="running",
            )
            execution.verify_remote_metadata("env_verify", metadata, version)
            report["remote_after"] = repair.remote_state(api, metadata["id"], version)
            assert report["remote_after"]["latest_version"] == version
            report["remote_metadata_verified"] = True
            report["protected_state_unchanged"] = all(
                path.read_bytes() == content for path, content in protected.items()
            )
            assert report["protected_state_unchanged"]
            assert state["jobs"]["env_prepare"] == prepared
            current = json.loads((EXP / "metrics.json").read_text())
            assert current["evidence"]["execution"]["jobs"]["env_verify"]["1"] == previous_metrics
            execution.save(REPORT, report)
            execution.record({"execution.env_verify_v2_retry_20261020": report})
            continuation.current_note(
                "修正版`env_verify v2`を承認に基づき1回起動。保存済み4課題で"
                "internet無効の検証を進める。定期監視はPAUSEDを維持する。"
            )
            print(
                json.dumps(
                    {
                        "version": version,
                        "kernel": metadata["id"],
                        "evidence": str(REPORT),
                        "remote": report["remote_after"],
                        "protected_state_unchanged": True,
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume-local-validation", action="store_true")
    main(parser.parse_args().resume_local_validation)
