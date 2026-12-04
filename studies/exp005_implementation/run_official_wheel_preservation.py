"""Launch the new preservation job once, or verify it and attach its exact bytes."""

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
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
)

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution
from kaggle_outputs import download_artifacts
from worker_inputs import check_input_limit

KIND = "official_wheels"


def main(action):
    with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
        metrics = json.loads((EXP / "metrics.json").read_text())
        history = metrics["evidence"]["execution"].get("jobs", {}).get(KIND, {})
        api = KaggleApi()
        api.authenticate()
        if action == "launch":
            assert not history, "Already launched; additional pushes are forbidden"
            package = EXP / "kaggle" / KIND
            metadata = json.loads((package / "kernel-metadata.json").read_text())
            assert metadata["is_private"] and metadata["enable_internet"]
            assert not metadata["enable_gpu"] and not metadata["enable_tpu"]
            assert not metadata["kernel_sources"] and not metadata["model_sources"]
            owner, slug = metadata["id"].split("/")
            with api.build_kaggle_client() as client:
                request = ApiGetKernelRequest()
                request.user_name, request.kernel_slug = owner, slug
                try:
                    client.kernels.kernels_api_client.get_kernel(request)
                except requests.HTTPError as error:
                    if error.response is None or error.response.status_code not in {403, 404}:
                        raise
                    # Kaggle also returns kernels.get denied for a not-yet-created
                    # slug. Verify the same authenticated owner can read our data
                    # job, and check the exact planned identity in owned results.
                    known = ApiGetKernelRequest()
                    known.user_name = owner
                    known.kernel_slug = metrics["evidence"]["execution"]["jobs"]["data"]["1"][
                        "kernel"
                    ].split("/")[1]
                    client.kernels.kernels_api_client.get_kernel(known)
                    owned = api.kernels_list(mine=True, search=metadata["title"], page_size=100)
                    assert not any(
                        row and row.ref == metadata["id"] for row in owned or []
                    ), "Planned kernel already exists"
                else:
                    raise RuntimeError("A remote job already exists; do not push again")
            notes = EXP / "SESSION_NOTES.md"
            notes.write_text(notes.read_text().replace(
                "## 次のアクション",
                "- " + datetime.now(UTC).isoformat()
                + " official_wheels初回push前確認: private・CPU・GPU/TPU無効・internet有効。"
                "公式Dataset v29のSHAで固定した41ファイルだけをKaggle内で保存する。"
                "固定Docker・Dataset2本・competition1本。dataの追加pushは行わない。\n\n"
                "## 次のアクション", 1))
            result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
            match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert match, "Push was not confirmed; inspect before any retry"
            version = int(match.group(1))
            execution.event(
                "notebook_started", kind=KIND, kernel=metadata["id"],
                version=version, metadata=metadata
            )
            execution.verify_remote_metadata(KIND, metadata, version)
            print(json.dumps({"kind": KIND, "version": version, "kernel": metadata["id"]}))
            return
        assert len(history) == 1
        job = next(iter(history.values()))
        owner, slug = job["kernel"].split("/")
        with api.build_kaggle_client() as client:
            request = ApiGetKernelSessionStatusRequest()
            request.user_name, request.kernel_slug = owner, slug
            request.version_label = f"v{job['version']}"
            remote = client.kernels.kernels_api_client.get_kernel_session_status(request).to_dict()
        print(json.dumps({"version": job["version"], "remote": remote}), flush=True)
        if remote["status"] != "COMPLETE":
            return
        value = execution.config()
        output = execution.ARTIFACTS / "kaggle_outputs" / f"{KIND}-v{job['version']}"
        selected = ["artifacts/official_wheels/input_manifest.json",
                    "artifacts/official_wheels/verification.json"]
        download_artifacts(
            job["kernel"], output, required_files=selected, selected_files=selected,
            listing_policy=value["runtime"]["kaggle_output_listing"], version=job["version"]
        )
        manifest_path = output / selected[0]
        sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        manifest = json.loads(manifest_path.read_text())
        proof = json.loads((output / selected[1]).read_text())
        assert manifest["files"] == value["runtime"]["original_wheel_sha256"]
        assert manifest["version"] == value["runtime"]["official_wheelhouse_version"]
        assert proof["manifest_sha256"] == sha
        assert proof["all_files_verified"] is True
        assert proof["verified_files"] == len(manifest["files"])
        wheel_dir = "/kaggle/input/notebooks/" + job["kernel"] + "/artifacts/official_wheels"
        value["runtime"]["wheelhouse_dir"] = wheel_dir
        for kind in ("data", "inference"):
            target = value["runtime"]["kaggle"][kind]
            if job["kernel"] not in target["kernel_sources"]:
                target["kernel_sources"].append(job["kernel"])
            check_input_limit(
                {**target, "competition_sources": ["gemma-4-developer-agent"]},
                value["runtime"]["kaggle_max_data_sources"]
            )
        execution.write_config(value)
        evidence = {
            "at": datetime.now(UTC).isoformat(), "kernel": job["kernel"],
            "version": job["version"], "manifest_sha256": sha,
            "verification": proof, "sources": manifest["sources"],
            "wheelhouse_dir": wheel_dir, "data_retry": "awaiting_user_approval",
        }
        path = execution.ARTIFACTS / "official_wheel_preservation_verified_20261020.json"
        execution.save(path, evidence)
        execution.record({
            f"execution.jobs.{KIND}.{job['version']}.outcome": "complete",
            "execution.official_wheel_preservation": evidence,
        })
        print(json.dumps({"evidence": str(path), "verified_files": proof["verified_files"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["launch", "verify"])
    main(parser.parse_args().action)
