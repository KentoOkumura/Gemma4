"""Copy pinned v1 outputs on Kaggle, rehash every file, and preserve all results."""

import hashlib
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import requests
from comparison_resume import comparison_file_digest, comparison_safe_file, comparison_saved_records
from evaluation import seal_comparison


def preserve_comparison(output, plan, catalog):
    output = Path(output)
    if output.exists() or set(catalog) != set(plan["files"]):
        raise ValueError("preservation_destination_or_catalog_mismatch")
    output.mkdir(parents=True)
    target_root = output / "comparison"
    target_root.mkdir()
    if shutil.disk_usage(output).free < 4 * 1024**3:
        raise ValueError("insufficient_preservation_space")

    def retrieve(name):
        url = catalog[name]
        if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in {
            "www.kaggleusercontent.com",
            "storage.googleapis.com",
        }:
            raise ValueError("unexpected_output_download_host")
        target = comparison_safe_file(target_root, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            try:
                with requests.get(url, stream=True, timeout=(20, 90)) as response:
                    if response.status_code != 200:
                        raise RuntimeError(f"Output HTTP {response.status_code}")
                    digest, size = hashlib.sha256(), 0
                    with target.open("wb") as stream:
                        for block in response.iter_content(1024 * 1024):
                            size += len(block)
                            if size > plan["maximum_file_bytes"]:
                                raise ValueError("output_file_size_bound_exceeded")
                            stream.write(block)
                            digest.update(block)
                break
            except (requests.RequestException, RuntimeError):
                if attempt == 2:
                    raise RuntimeError(f"Output retrieval failed: {name}") from None
                time.sleep(2)
        expected = plan["files"][name].get("sha256")
        if expected and digest.hexdigest() != expected:
            raise ValueError(f"Original output checksum mismatch: {name}")
        if comparison_file_digest(target) != digest.hexdigest():
            raise ValueError(f"Preservation copy mismatch: {name}")
        return name, dict(bytes=size, sha256=digest.hexdigest())

    verified = {}
    with ThreadPoolExecutor(max_workers=plan["download_workers"]) as pool:
        for name, value in pool.map(retrieve, sorted(catalog)):
            verified[name] = value
            if len(verified) % 100 == 0 or len(verified) == len(catalog):
                print(
                    json.dumps(
                        dict(
                            stage="comparison_output_verified",
                            files=len(verified),
                            total_files=len(catalog),
                        )
                    ),
                    flush=True,
                )
    old = target_root / "comparison_sha256.json"
    if comparison_file_digest(old) != plan["checksum_sha256"]:
        raise ValueError("original_checksum_manifest_changed")
    sealed = json.loads(old.read_text())
    if len(sealed) != plan["sealed_files"] or any(
        verified[name]["sha256"] != digest for name, digest in sealed.items()
    ):
        raise ValueError("original_sealed_files_mismatch")
    manifest = target_root / "comparison_manifest.json"
    if comparison_file_digest(manifest) != plan["manifest_sha256"]:
        raise ValueError("original_contract_manifest_changed")
    contract = json.loads(manifest.read_text())
    if contract["source_sha256"] != plan["source_sha256"]:
        raise ValueError("original_source_changed")
    records = comparison_saved_records(target_root, contract)
    if {key: len(value) for key, value in records.items()} != plan["expected_records"]:
        raise ValueError("saved_result_counts_changed")
    shutil.copyfile(old, output / "original_comparison_sha256.json")
    # The final partial readout was written after the last v1 seal. Its exact
    # downloaded hash is pinned in the plan; add it without changing old results.
    seal_comparison(target_root)
    files = {}
    for path in sorted(output.rglob("*")):
        if path.is_file():
            files[str(path.relative_to(output))] = dict(
                bytes=path.stat().st_size, sha256=comparison_file_digest(path)
            )
    stored = output / "preservation_manifest.json"
    stored.write_text(json.dumps(dict(files=files), sort_keys=True))
    receipt = dict(
        source_kernel=plan["source_kernel"],
        source_version=plan["source_version"],
        source_sha256=plan["source_sha256"],
        all_files_verified=True,
        source_files_verified=len(verified),
        sealed_files_verified=len(sealed),
        original_checksum_sha256=plan["checksum_sha256"],
        original_manifest_sha256=plan["manifest_sha256"],
        original_readout_sha256=verified["paired_results.json"]["sha256"],
        manifest_sha256=comparison_file_digest(stored),
        files_preserved=len(files),
        bytes_preserved=sum(v["bytes"] for v in files.values()),
        records=records,
        result_sha256={
            name: value["sha256"]
            for name, value in verified.items()
            if name.endswith("/result.json")
        },
    )
    (output / "verification.json").write_text(json.dumps(receipt, sort_keys=True))
    return receipt
