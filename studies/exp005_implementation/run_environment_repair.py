"""Launch each authorized repair stage once; fetch only bounded JSON evidence."""

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
)

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution

KINDS = ("env_prepare", "env_verify")
STATE = execution.ARTIFACTS / "environment_repair_run_20261020.json"
PLAN_KEY = "environment_repair"
VALIDATION_KEY = "environment_repair_validation"
EVIDENCE_KEY = "environment_repair_run"
AUTHORIZATION = "2026-10-20 user: 次に進んでください"


def configure_compatibility():
    global KINDS, STATE, PLAN_KEY, VALIDATION_KEY, EVIDENCE_KEY, AUTHORIZATION
    KINDS = ("env_compat_prepare", "env_compat_verify")
    STATE = execution.ARTIFACTS / "environment_compatibility_run_20261020.json"
    PLAN_KEY = "environment_compatibility_repair"
    VALIDATION_KEY = "environment_compatibility_validation"
    EVIDENCE_KEY = "environment_compatibility_run"
    AUTHORIZATION = (
        "2026-10-20 user: 次に進んでください; Sphinxも修復する. "
        "One new preparation and offline verification, no repeat dispatch."
    )


def now():
    return datetime.now(UTC).isoformat()


def remote_state(api, kernel, version):
    owner, slug = kernel.split("/")
    with api.build_kaggle_client() as client:
        service = client.kernels.kernels_api_client
        get = ApiGetKernelRequest()
        get.user_name, get.kernel_slug = owner, slug
        latest = service.get_kernel(get).metadata.to_dict()["currentVersionNumber"]
        request = ApiGetKernelSessionStatusRequest()
        request.user_name, request.kernel_slug = owner, slug
        request.version_label = f"v{version}"
        status = service.get_kernel_session_status(request).to_dict()
    return {"latest_version": latest, "version": version, "status": status, "at": now()}


def fetch_json(api, kernel, version, name, output):
    owner, slug = kernel.split("/")
    with api.build_kaggle_client() as client:
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug, request.kernel_slug = owner, slug
        request.version_number, request.file_path = version, name
        response = client.kernels.kernels_api_client.download_kernel_output(request)
        try:
            data = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                data.extend(chunk)
                if len(data) > 2_000_000:
                    raise ValueError("Repair metadata exceeds bounded download size")
        finally:
            response.close()
    result = json.loads(data)
    target = output / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return result, hashlib.sha256(data).hexdigest()


def ensure_new_kernel(api, metadata):
    owner, slug = metadata["id"].split("/")
    with api.build_kaggle_client() as client:
        service = client.kernels.kernels_api_client
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = owner, slug
        try:
            service.get_kernel(request)
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code not in {403, 404}:
                raise
            request.kernel_slug = "exp005-external-rebench-edit-sft-data"
            service.get_kernel(request)
            owned = api.kernels_list(mine=True, search=metadata["title"], page_size=100)
            assert not any(r and r.ref == metadata["id"] for r in owned or [])
        else:
            raise RuntimeError("Repair job already exists; inspect before any additional push")


def main(action, kind):
    with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
        value = execution.config()
        plan = value["external_data"][PLAN_KEY]
        assert not plan.get("unresolved_decisions")
        teacher_path = execution.ARTIFACTS / "teacher_preparation_state.json"
        teacher_before = teacher_path.read_bytes()
        teacher = json.loads(teacher_before)
        assert teacher["data"]["version"] == 3 and teacher["data"]["phase"] == "blocked"
        state = (
            json.loads(STATE.read_text())
            if STATE.exists()
            else {
                "authorization": AUTHORIZATION,
                "plan_sha256": plan["plan_sha256"],
                "jobs": {},
                "data_retry_performed": False,
            }
        )
        assert state["plan_sha256"] == plan["plan_sha256"]
        api = KaggleApi()
        api.authenticate()
        if action == "launch":
            assert kind not in state["jobs"], "No automatic additional push"
            metrics = json.loads((EXP / "metrics.json").read_text())
            assert not metrics["evidence"]["execution"].get("jobs", {}).get(kind)
            if kind == KINDS[1]:
                assert state["jobs"][KINDS[0]]["phase"] == "verified"
                assert value["external_data"][VALIDATION_KEY]["prepared_manifest_sha256"]
            execution.make("validate-exp")
            kernel_id = value["runtime"]["kaggle"][kind].get("kernel_id")
            identity = f" --kernel-id {kernel_id}" if kernel_id else ""
            execution.make(
                "prepare-kaggle-notebooks",
                f"EXTRA_ARGS=--notebook {kind} --no-src --run-on-push{identity}",
            )
            metadata = json.loads((EXP / "kaggle" / kind / "kernel-metadata.json").read_text())
            assert (
                metadata["is_private"] and not metadata["enable_gpu"] and not metadata["enable_tpu"]
            )
            assert not metadata.get("machine_shape") and not metadata["model_sources"]
            assert metadata["enable_internet"] == (kind == KINDS[0])
            assert metadata["kernel_sources"] == value["runtime"]["kaggle"][kind]["kernel_sources"]
            ensure_new_kernel(api, metadata)
            notes = EXP / "SESSION_NOTES.md"
            notes.write_text(
                notes.read_text().replace(
                    "## コマンドログ\n\n",
                    "## コマンドログ\n\n"
                    f"- {now()} `{kind}` push前確認: private・CPU・GPU/TPU無効・"
                    f"internet={metadata['enable_internet']}。固定Docker・入力SHAを使用。"
                    "GPU quota消費なし。既存worker・data v3は再pushしない。\n\n",
                    1,
                )
            )
            state["jobs"][kind] = {"phase": "dispatching", "at": now(), "metadata": metadata}
            execution.save(STATE, state)
            result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + kind)
            match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            if not match:
                raise RuntimeError("Push result uncertain; inspect remotely before any retry")
            version = int(match[1])
            job = state["jobs"][kind]
            job.update(phase="running", version=version, kernel=metadata["id"], pushed_at=now())
            execution.save(STATE, state)
            execution.event(
                "notebook_started",
                kind=kind,
                kernel=metadata["id"],
                version=version,
                metadata=metadata,
            )
            execution.record(
                {
                    f"execution.{EVIDENCE_KEY}": {
                        "state": str(STATE),
                        "plan_sha256": plan["plan_sha256"],
                        "stage": kind,
                        "data_retry_performed": False,
                    }
                },
                status="running",
            )
            execution.verify_remote_metadata(kind, metadata, version)
            print(
                json.dumps({"kind": kind, "version": version, "kernel": metadata["id"]}), flush=True
            )
        else:
            job = state["jobs"][kind]
            observation = remote_state(api, job["kernel"], job["version"])
            job["observation"] = observation
            execution.save(STATE, state)
            print(json.dumps(observation), flush=True)
            assert observation["latest_version"] == job["version"]
            remote = observation["status"]["status"]
            if remote != "COMPLETE":
                if remote in {"ERROR", "CANCEL_ACKNOWLEDGED"}:
                    job["phase"] = "failed"
                    execution.save(STATE, state)
                    execution.record({f"execution.jobs.{kind}.{job['version']}.outcome": "failed"})
                return
            output = execution.ARTIFACTS / "kaggle_outputs" / f"{kind}-v{job['version']}"
            folder = (
                "artifacts/environment_repair"
                if kind == KINDS[0]
                else "artifacts/environment_verification"
            )
            manifest, sha = fetch_json(
                api, job["kernel"], job["version"], folder + "/input_manifest.json", output
            )
            assert manifest["plan_sha256"] == plan["plan_sha256"]
            if kind == KINDS[0]:
                proof, _ = fetch_json(
                    api, job["kernel"], job["version"], folder + "/verification.json", output
                )
                assert proof["manifest_sha256"] == sha and proof["all_files_verified"]
                assert proof["verified_files"] == len(manifest["files"])
                assert manifest["tasks"] == plan["task_ids"]
                assert (
                    manifest["preparation_source_sha256"] == plan["next_preparation_source_sha256"]
                )
                assert set(manifest["ready_tasks"]) | set(manifest["failed_tasks"]) == set(
                    plan["task_ids"]
                )
                receipts = []
                for issue in plan["task_ids"]:
                    name = "dependency_receipts/" + issue + ".json"
                    receipt, receipt_sha = fetch_json(
                        api, job["kernel"], job["version"], folder + "/" + name, output
                    )
                    assert receipt_sha == manifest["files"][name]
                    assert receipt["instance_id"] == issue
                    assert (issue in manifest["ready_tasks"]) == receipt["ready"]
                    receipts.append(receipt)
                job.update(
                    ready_tasks=manifest["ready_tasks"], failed_tasks=manifest["failed_tasks"]
                )
                if manifest["ready_tasks"]:
                    value["external_data"][VALIDATION_KEY] = {
                        "prepared_manifest_sha256": sha,
                        "kernel": job["kernel"],
                        "version": job["version"],
                    }
                    execution.write_config(value)
                else:
                    job["phase"] = "failed"
                    execution.save(STATE, state)
                    raise RuntimeError(
                        "All preparation attempts failed; review diagnostics before retry"
                    )
            else:
                summary, summary_sha = fetch_json(
                    api, job["kernel"], job["version"], folder + "/summary.json", output
                )
                assert summary_sha == manifest["files"]["summary.json"]
                assert summary["plan_sha256"] == plan["plan_sha256"]
                assert not summary["internet_enabled"]
                assert [r["instance_id"] for r in summary["tasks"]] == plan["task_ids"]
                job["summary"] = summary
            job.update(phase="verified", manifest_sha256=sha, verified_at=now(), output=str(output))
            execution.save(STATE, state)
            execution.record(
                {
                    f"execution.jobs.{kind}.{job['version']}.outcome": "complete",
                    f"execution.jobs.{kind}.{job['version']}.repair_output": job,
                }
            )
            print(
                json.dumps(
                    {
                        "kind": kind,
                        "verified": True,
                        "manifest_sha256": sha,
                        "ready_tasks": job.get("ready_tasks"),
                        "summary": job.get("summary"),
                    }
                ),
                flush=True,
            )
        assert teacher_path.read_bytes() == teacher_before


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compatibility", action="store_true")
    parser.add_argument("action", choices=["launch", "observe"])
    parser.add_argument("kind", choices=(*KINDS, "env_compat_prepare", "env_compat_verify"))
    args = parser.parse_args()
    if args.compatibility:
        configure_compatibility()
    assert args.kind in KINDS
    main(args.action, args.kind)
