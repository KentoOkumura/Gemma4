"""Download exact v13 evidence, retaining SHA-identical v12 checkpoint files."""

import hashlib
import json
import runpy
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiListKernelSessionOutputRequest,
)
from prepare_v12_resume import DEST, EXP, OLD, save, sha

ROOT = EXP / "artifacts/kaggle_inference_v13"
PREFIX = "artifacts/full_generation_v7/budget_control_local_edit/"
OUT = ROOT / PREFIX


def main():
    hashes = {}
    urls = {}
    reused = []
    with api.build_kaggle_client() as client:

        def pinned(name):
            path = OUT / name
            path.resolve().relative_to(OUT.resolve())
            if not path.exists():
                request = ApiDownloadKernelOutputRequest()
                request.owner_slug = "kentookumura"
                request.kernel_slug = "exp004-budget-control-local-edit-inference"
                request.version_number = 13
                request.file_path = PREFIX + name
                raw = client.kernels.kernels_api_client.download_kernel_output(request).content
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            hashes[name] = sha(path)
            return json.loads(path.read_text())

        manifest = pinned("manifest.json")
        seal = pinned("checkpoint_sha256.json")
        run = json.loads((DEST / "launch.json").read_text())
        assert manifest["contract"]["source_sha256"] == run["source_sha256"]
        assert manifest["contract"]["agent_file_sha256"] == run["agent_file_sha256"]
        for name in (
            "summary.json",
            "task_results.json",
            "official_compile.json",
            "metrics.json",
            "evaluation_environment.json",
            "pytest_plugin_preflight.json",
            "reused_environment_audit.json",
        ):
            pinned(name)
        rows = pinned("task_results.json")
        summary = pinned("summary.json")
        print(json.dumps({"kernel_version": 13, "summary": summary}), flush=True)
        key = hashlib.sha256(b"rich_3278").hexdigest()[:24]
        started = pinned(f"tasks/{key}/agent/attempt_001/started.json")
        session = started["session"]
        session_prefix = f"sessions/{session}/"
        for name in ("runtime.json", "finished.json", "raw_calls_sha256.json"):
            pinned(session_prefix + name)
        raw_seal = pinned(session_prefix + "raw_calls_sha256.json")
        wanted = dict(seal)
        wanted.update({session_prefix + "raw_calls/" + k: v for k, v in raw_seal.items()})
        extras = [session_prefix + "server_health.jsonl", session_prefix + "vllm.log"]
        missing = set(extras)
        for name, digest in wanted.items():
            path = OUT / name
            if not path.exists() and (OLD / name).exists() and sha(OLD / name) == digest:
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(OLD / name, path)
                reused.append(name)
            if path.exists():
                assert sha(path) == digest, name
                hashes[name] = digest
            else:
                missing.add(name)
        print(f"Reused {len(reused)} v12 files; downloading {len(missing)} new files", flush=True)
        token = None
        seen = set()
        verified_listing_manifest = False
        while not missing <= urls.keys():
            request = ApiListKernelSessionOutputRequest()
            request.user_name = "kentookumura"
            request.kernel_slug = "exp004-budget-control-local-edit-inference"
            api._set_paging(request, 200, token)
            for attempt in range(6):
                try:
                    result = client.kernels.kernels_api_client.list_kernel_session_output(request)
                    break
                except requests.HTTPError as error:
                    if error.response.status_code != 429 or attempt == 5:
                        raise
                    time.sleep(min(10 * (attempt + 1), 50))
            for item in result.files or []:
                name = item.file_name.removeprefix(PREFIX)
                if name in missing:
                    urls[name] = item.url
                if item.file_name == PREFIX + "manifest.json":
                    response = requests.get(item.url, timeout=(15, 90))
                    response.raise_for_status()
                    assert hashlib.sha256(response.content).hexdigest() == hashes["manifest.json"]
                    verified_listing_manifest = True
            token = result.next_page_token
            if not token:
                break
            assert token not in seen
            seen.add(token)
            time.sleep(1)
        assert verified_listing_manifest and missing <= urls.keys()
        local = threading.local()

        def fetch(name):
            path = OUT / name
            path.resolve().relative_to(OUT.resolve())
            if not path.exists():
                if not hasattr(local, "session"):
                    local.session = requests.Session()
                for attempt in range(5):
                    response = local.session.get(urls[name], timeout=(15, 120))
                    if response.status_code not in (429, 500, 502, 503) or attempt == 4:
                        response.raise_for_status()
                        break
                    time.sleep(5)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(response.content)
            actual = sha(path)
            if name in wanted:
                assert actual == wanted[name], name
            hashes[name] = actual

        with ThreadPoolExecutor(max_workers=4) as pool:
            for index, _ in enumerate(pool.map(fetch, sorted(missing)), 1):
                if index % 50 == 0:
                    print(f"New files verified: {index}/{len(missing)}", flush=True)
    nb = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"))
    assert nb["validate_checkpoint"](OUT) == seal
    old_rows = json.loads((OLD / "task_results.json").read_text())
    by_id = {row["instance_id"]: row for row in rows}
    assert len(by_id) == len(rows) == 129
    assert all(by_id[r["instance_id"]] == r for r in old_rows if r["state"] == "finished")
    assert by_id["rich_3052"]["state"] == "interrupted"
    assert sha(nb["attempt_dir"](OUT, "rich_3052") / "started.json") == sha(
        nb["attempt_dir"](OLD, "rich_3052") / "started.json"
    )
    shutil.copyfile(DEST / "final.log", ROOT / "final.log")
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel_version": 13,
        "full_checkpoint_verified": True,
        "checkpoint_files_verified": len(seal),
        "raw_files_verified": len(raw_seal),
        "session": session,
        "files_reused_from_v12_after_sha_verification": len(reused),
        "retained_117_result_rows_identical": True,
        "interrupted_first_attempt_preserved": True,
        "source_and_agent_sha_verified": True,
        "summary": summary,
        "files_sha256": hashes,
    }
    save(ROOT / "download_full_audit.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "files_sha256"}), flush=True)


if __name__ == "__main__":
    main()
