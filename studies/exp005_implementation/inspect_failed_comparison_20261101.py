"""Read small version-pinned comparison evidence, never model weights or full traces."""

import hashlib
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath

import requests
import run_comparison_20261031 as run
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

PREFIX = "artifacts/comparison/"
OUTPUT = run.ART / "comparison_v1_evidence_20261101"
CORE = {
    "comparison_manifest.json",
    "comparison_sha256.json",
    "paired_results.json",
    "adapter_probability_check.json",
}


def fetch(item):
    name, url = item
    relative = PurePosixPath(name.removeprefix(PREFIX))
    if not name.startswith(PREFIX) or relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Unsafe evidence path")
    if str(relative) not in CORE and relative.name not in {"result.json", "started.json"}:
        raise ValueError("Not a small evidence file")
    try:
        with requests.get(url, timeout=(15, 60), stream=True) as response:
            if response.status_code != 200:
                raise ValueError(f"Evidence HTTP {response.status_code}")
            data = bytearray()
            for block in response.iter_content(65536):
                data.extend(block)
                if len(data) > 2 * 1024 * 1024:
                    raise ValueError("Evidence exceeded 2 MiB")
    except requests.RequestException as error:
        raise RuntimeError(type(error).__name__) from None
    value = json.loads(data)
    path = OUTPUT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(relative), value, hashlib.sha256(data).hexdigest(), len(data)


def main():
    job = run.load(run.STATE)
    before = run.read_with_deadline(lambda: run.inspect(job), 90)
    assert before["matches_latest_version"] and before["version_status"]["status"] == "ERROR"
    api = KaggleApi()
    api.authenticate()
    rows, files, token, wanted = [], set(), None, {PREFIX + name for name in CORE}
    with api.build_kaggle_client() as client:
        for page in range(100):
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = job["kernel"].split("/")
            request.version_label, request.page_size = "v1", 200
            if token:
                request.page_token = token
            try:
                response = run.read_with_deadline(
                    lambda request=request: (
                        client.kernels.kernels_api_client.list_kernel_session_output(request)
                    ),
                    60,
                )
            except requests.HTTPError as error:
                if error.response.status_code == 429:
                    raise RuntimeError(
                        "Kaggle rate limited output listing; stop requests"
                    ) from None
                raise
            selected = {}
            for item in response.files or []:
                name = item.file_name
                files.add(name)
                if name.startswith(PREFIX) and (
                    name.removeprefix(PREFIX) in CORE
                    or (
                        "/repeat_" in name
                        and PurePosixPath(name).name in {"result.json", "started.json"}
                    )
                ):
                    selected[name] = item.url
            with ThreadPoolExecutor(max_workers=4) as pool:
                rows.extend(pool.map(fetch, selected.items()))
            assert sum(row[3] for row in rows) <= 24 * 1024 * 1024
            known = {name: value for name, value, _, _ in rows}
            if "comparison_sha256.json" in known:
                wanted.update(
                    PREFIX + name
                    for name in known["comparison_sha256.json"]
                    if name.startswith("repeat_")
                    and PurePosixPath(name).name in {"result.json", "started.json"}
                )
            print(
                json.dumps({"page": page + 1, "listed": len(files), "evidence_files": len(rows)}),
                flush=True,
            )
            token = response.next_page_token
            if wanted <= files or not token:
                break
            time.sleep(2)
        else:
            raise ValueError("Output evidence exceeds page bound")
    assert wanted <= files, "Required small evidence missing from published output"
    assert sum(row[3] for row in rows) <= 24 * 1024 * 1024
    values = {name: value for name, value, _, _ in rows}
    hashes = {name: digest for name, _, digest, _ in rows}
    manifest = values["comparison_manifest.json"]
    receipt = values["comparison_sha256.json"]
    assert manifest["source_sha256"] == job["package"]["source_sha256"]
    assert (
        manifest["adapter_manifest"]["files"]
        == run.load(run.ART / "training_v11_completion_evidence_20261030/adapter_manifest.json")[
            "files"
        ]
    )
    checked, unsealed, summaries = [], [], {}
    for name, value in values.items():
        if name in receipt:
            assert hashes[name] == receipt[name], f"Published evidence hash mismatch: {name}"
            checked.append(name)
        else:
            unsealed.append(name)
        if not name.startswith("repeat_") or not name.endswith("/result.json"):
            continue
        parts = PurePosixPath(name).parts
        group = parts[1] + "/" + ("public" if parts[4] == "agent" else "external")
        row = summaries.setdefault(
            group, {"records": 0, "resolved": 0, "states": Counter(), "errors": []}
        )
        row["records"] += 1
        row["resolved"] += bool(value.get("resolved"))
        row["states"][value["state"]] += 1
        if value.get("state") not in {"completed", "finished"} or (
            value.get("error") or value.get("error_message")
        ):
            row["errors"].append(
                {
                    "instance_id": value["instance_id"],
                    "state": value["state"],
                    "error": value.get("error") or value.get("error_message"),
                }
            )
    after = run.read_with_deadline(lambda: run.inspect(job), 90)
    assert after["matches_latest_version"]
    assessment = dict(
        observed_at_jst=run.now(),
        kernel=job["kernel"],
        version=1,
        status="ERROR",
        cause="SameFileError in server-log preservation after planned partial save",
        deadline_partial=values["paired_results.json"][-1]["partial"],
        adapter_probability_check=values["adapter_probability_check.json"],
        results=summaries,
        public_denominator=len(manifest["public_ids"]),
        external_denominator=len(manifest["confirm_ids"]),
        manifest_sha256=hashes["comparison_manifest.json"],
        checksum_manifest_sha256=hashes["comparison_sha256.json"],
        listed_files=len(files),
        sealed_files=len(receipt),
        inventory_scope="Through all required small evidence; large bodies not inspected",
        downloaded_evidence_files=len(rows),
        downloaded_bytes=sum(row[3] for row in rows),
        verified_small_files=len(checked),
        unsealed_small_files=unsealed,
        all_large_files_verified=False,
        weights_or_traces_downloaded=False,
    )
    run.execution.save(OUTPUT / "assessment.json", assessment)
    run.execution.save(OUTPUT / "evidence_sha256.json", hashes)
    print(json.dumps(assessment, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
