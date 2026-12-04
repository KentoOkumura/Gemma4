"""Fetch and verify the stopped v12 checkpoint before resuming untouched tasks."""

import hashlib
import json
import runpy
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiListKernelSessionOutputRequest,
)

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v12"
PREFIX = "artifacts/full_generation_v7/budget_control_local_edit/"
OUTPUT = ROOT / PREFIX


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    urls = {}
    files = {}
    with api.build_kaggle_client() as client:

        def pinned(name):
            request = ApiDownloadKernelOutputRequest()
            request.owner_slug = "kentookumura"
            request.kernel_slug = "exp004-budget-control-local-edit-inference"
            request.version_number = 12
            request.file_path = PREFIX + name
            return client.kernels.kernels_api_client.download_kernel_output(request).content

        manifest_raw = pinned("manifest.json")
        seal_raw = pinned("checkpoint_sha256.json")
        manifest = json.loads(manifest_raw)
        seal = json.loads(seal_raw)
        run = json.loads((EXP / "artifacts/deployment/full_generation_v7/launch.json").read_text())
        assert manifest["contract"]["source_sha256"] == run["source_sha256"]
        assert manifest["contract"]["agent_file_sha256"] == run["agent_file_sha256"]
        token = None
        seen = set()
        page = 0
        last_key = hashlib.sha256(b"rich_3052").hexdigest()[:24]
        while True:
            request = ApiListKernelSessionOutputRequest()
            request.user_name = "kentookumura"
            request.kernel_slug = "exp004-budget-control-local-edit-inference"
            api._set_paging(request, 200, token)
            for attempt in range(8):
                try:
                    response = client.kernels.kernels_api_client.list_kernel_session_output(request)
                    break
                except requests.HTTPError as error:
                    if error.response.status_code != 429 or attempt == 7:
                        raise
                    delay = min(10 * (attempt + 1), 60)
                    print(
                        f"Rate limited; waiting {delay}s before retrying page {page + 1}",
                        flush=True,
                    )
                    time.sleep(delay)
            page += 1
            before_count = len(urls)
            for item in response.files or []:
                if item.file_name.startswith(PREFIX):
                    urls[item.file_name.removeprefix(PREFIX)] = item.url
            token = response.next_page_token
            print(
                f"Listed page {page}: {len(response.files or [])} files, {len(urls)} matched",
                flush=True,
            )
            # All sealed evidence is already enumerated. Avoid walking the unrelated
            # working repositories and wheel cache. Check an unsealed terminal result
            # separately through the version-pinned download endpoint below.
            if (
                len(urls) == before_count
                and set(seal) <= set(urls)
                and f"tasks/{last_key}/agent/attempt_001/started.json" in urls
                and "reused_environment_audit.json" in urls
            ):
                try:
                    pinned(f"tasks/{last_key}/agent/attempt_001/result.json")
                except requests.HTTPError as error:
                    assert error.response.status_code == 404
                else:
                    raise AssertionError("Interrupted task has a result; inspect before resuming")
                break
            if not token:
                break
            assert token not in seen
            seen.add(token)
            time.sleep(2)
        print(f"Listed {len(urls)} files for the v12 output directory", flush=True)
        for name, expected in (
            ("manifest.json", manifest_raw),
            ("checkpoint_sha256.json", seal_raw),
        ):
            response = requests.get(urls[name], timeout=(15, 90))
            response.raise_for_status()
            assert response.content == expected, "Latest output differs from pinned version 12"
        assert set(seal) <= set(urls)
        # Preserve all task files, including the last started attempt not yet sealed.
        wanted = set(seal) | {name for name in urls if name.startswith("tasks/")}
        wanted.update(name for name in urls if "/" not in name and name.endswith(".json"))
        wanted.update(
            name
            for name in urls
            if name.startswith("sessions/")
            and "/raw_calls/" not in name
            and not name.endswith("vllm.log")
        )

        def fetch(name):
            path = OUTPUT / name
            path.resolve().relative_to(OUTPUT.resolve())
            expected = seal.get(name)
            if path.exists():
                raw = path.read_bytes()
            else:
                for attempt in range(4):
                    try:
                        response = requests.get(urls[name], timeout=(15, 90))
                        response.raise_for_status()
                        raw = response.content
                        break
                    except requests.RequestException as error:
                        status = error.response.status_code if error.response is not None else None
                        if attempt == 3 or status not in (None, 429, 500, 502, 503):
                            raise RuntimeError(f"Download failed HTTP {status}: {name}") from None
                        time.sleep(5)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            actual = digest(raw)
            if expected:
                assert actual == expected, name
            files[name] = actual

        with ThreadPoolExecutor(max_workers=4) as pool:
            for index, _ in enumerate(pool.map(fetch, sorted(wanted)), 1):
                if index % 200 == 0:
                    print(f"Verified {index}/{len(wanted)} checkpoint files", flush=True)
    assert (OUTPUT / "manifest.json").read_bytes() == manifest_raw
    assert (OUTPUT / "checkpoint_sha256.json").read_bytes() == seal_raw
    nb = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"))
    inventory = nb["validate_checkpoint"](OUTPUT)
    results = json.loads((OUTPUT / "task_results.json").read_text())
    assert [row["instance_id"] for row in results] == manifest["contract"]["task_ids"]
    tasks = [SimpleNamespace(instance_id=row["instance_id"], repo=row["repo"]) for row in results]
    actual = [nb["primary_record"](OUTPUT, task) for task in tasks]
    finished = [row for row in actual if row["state"] == "finished"]
    interrupted = [row["instance_id"] for row in actual if row["state"] == "interrupted"]
    pending = [row["instance_id"] for row in actual if row["state"] == "unattempted"]
    assert len(finished) == 117 and interrupted == ["rich_3052"]
    assert len(pending) == 11 and pending[0] == "rich_3278"
    assert all(
        new == old for new, old in zip(actual, results, strict=True) if new["state"] == "finished"
    )
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel_version": 12,
        "manifest_sha256": digest(manifest_raw),
        "full_checkpoint_verified": True,
        "sealed_files_verified": len(seal),
        "checkpoint_files_verified": len(inventory),
        "downloaded_files": len(files),
        "finished_tasks": 117,
        "resolved_tasks": sum(row["resolved"] for row in finished),
        "interrupted_tasks": interrupted,
        "pending_task_ids": pending,
        "interrupted_attempt_files": [
            name for name in files if nb["task_key"]("rich_3052") in name and "/agent/" in name
        ],
        "all_finished_result_rows_identical": True,
        "listed_session_files": sorted(name for name in urls if name.startswith("sessions/")),
        "files_sha256": files,
    }
    (ROOT / "download_full_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                key: value
                for key, value in report.items()
                if key not in {"files_sha256", "listed_session_files"}
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
