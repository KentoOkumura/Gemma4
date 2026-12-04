# %% [markdown]
# # Verify and preserve comparison v1 on Kaggle CPU
#
# Verify all sealed files plus the exact partial readout and server log.
# Preserve the original contract and 147 task results. Do not run any generation.

# %% [markdown]
# ## 1. Imports and safe file operations
# %%
import hashlib
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import requests
import yaml


def comparison_safe_file(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("unsafe_comparison_path")
    path = Path(root) / relative
    if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("comparison_path_escape")
    return path


def comparison_file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def comparison_saved_records(root, contract):
    records = {}
    seen = set()
    for path in sorted(Path(root).glob("repeat_*/**/result.json")):
        relative = path.relative_to(root)
        parts = relative.parts
        if len(parts) != 7 or parts[0] != "repeat_01" or parts[4] not in {"agent", "external"}:
            raise ValueError("unexpected_comparison_result_path")
        if parts[1] not in {"base", "adapter"} or parts[5] != "attempt_001":
            raise ValueError("unexpected_comparison_attempt")
        value = json.loads(path.read_text())
        expected = contract["public_ids" if parts[4] == "agent" else "confirm_ids"]
        identity = (parts[1], parts[4], value["instance_id"])
        if identity in seen or value["instance_id"] not in expected:
            raise ValueError("unexpected_or_duplicate_comparison_result")
        if value["state"] not in {"finished", "completed"}:
            raise ValueError("unfinished_comparison_result")
        if not (path.parent / "started.json").is_file():
            raise ValueError("comparison_result_start_missing")
        seen.add(identity)
        group = parts[1] + "/" + ("public" if parts[4] == "agent" else "external")
        records.setdefault(group, []).append(value["instance_id"])
    starts = list(Path(root).glob("repeat_*/**/started.json"))
    if len(starts) != len(seen):
        raise ValueError("interrupted_comparison_attempt")
    return {key: sorted(value) for key, value in records.items()}


def comparison_files(root):
    root = Path(root)
    files = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or path.name in {"comparison_sha256.json", "vllm.log"}:
            continue
        if (
            "workspace" in relative.parts
            or "agent_base" in relative.parts
            or "agent_adapter" in relative.parts
        ):
            continue
        with path.open("rb") as stream:
            files[str(relative)] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def seal_comparison(root):
    target = Path(root) / "comparison_sha256.json"
    target.write_text(json.dumps(comparison_files(root), sort_keys=True))


# %% [markdown]
# ## 2. Bounded retrieval and full file verification
# %%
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


# %% [markdown]
# ## 3. Verify the private catalog and original version
# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full preservation must run on Kaggle")
    POLICY = yaml.safe_load(Path("config.yaml").read_text())["comparison_preservation"]
    CANDIDATES = {
        Path(root).resolve() / "comparison_urls.json"
        for root in POLICY["catalog_dirs"]
        if (Path(root) / "comparison_urls.json").is_file()
    }
    MATCHES = [
        path for path in CANDIDATES if comparison_file_digest(path) == POLICY["catalog_sha256"]
    ]
    if len(MATCHES) != 1:
        raise ValueError("Private output catalog missing or changed")
    CATALOG = json.loads(MATCHES[0].read_text())
    PLAN = POLICY["plan"]
    print(
        json.dumps(
            {
                "stage": "comparison_catalog_verified",
                "files": len(CATALOG),
                "source_version": PLAN["source_version"],
            }
        ),
        flush=True,
    )

# %% [markdown]
# ## 4. Copy all pinned output files and verify saved task identities
# %%
if __name__ == "__main__":
    PROOF = preserve_comparison(Path("artifacts/comparison_preservation"), PLAN, CATALOG)

# %% [markdown]
# ## 5. Save verification receipt for inference v2
# %%
if __name__ == "__main__":
    print(
        json.dumps(
            {
                "stage": "comparison_preservation_complete",
                "all_files_verified": True,
                "source_files": PROOF["source_files_verified"],
                "records": {key: len(value) for key, value in PROOF["records"].items()},
                "manifest_sha256": PROOF["manifest_sha256"],
            }
        ),
        flush=True,
    )
