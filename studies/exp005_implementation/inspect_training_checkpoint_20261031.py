"""Inspect pinned checkpoint metadata without downloading tensor bodies locally."""

import base64
import concurrent.futures
import hashlib
import json
from pathlib import PurePosixPath

import requests
import run_training_20261030 as first
import verify_training_completion_20261030 as completion

DIRECTORY = first.ART / "training_checkpoint_v9_20261031"
PREFIX = "artifacts/training/"
CHECKPOINT = PREFIX + "checkpoint-95/"
SIDECARS = {
    "adapter_config.json",
    "adapter_model.safetensors",
    "exp005_contract.json",
    "first_update.json",
    "resume_required.json",
    "runtime.json",
    "axolotl.yaml",
}


def describe(entry):
    name, url = entry
    try:
        # Kaggle download URLs do not support HEAD. A streamed one-byte range
        # follows GET redirects, and the response body is never consumed here.
        with requests.get(
            url, headers={"Range": "bytes=0-0"}, timeout=(15, 60), stream=True
        ) as response:
            if response.status_code not in {200, 206}:
                raise ValueError(f"Header request status {response.status_code}: {name}")
            size = int(
                response.headers["Content-Range"].rsplit("/", 1)[1]
                if response.status_code == 206
                else response.headers["Content-Length"]
            )
            hashes = dict(
                value.strip().split("=", 1)
                for value in response.headers.get("x-goog-hash", "").split(",")
                if "=" in value
            )
            md5 = base64.b64decode(hashes["md5"]).hex() if "md5" in hashes else None
            return name, {"bytes": size, "md5": md5}
    except requests.RequestException as error:
        raise RuntimeError(f"Header transport failure: {name}: {type(error).__name__}") from None


def main():
    DIRECTORY.mkdir(exist_ok=True)
    job = first.load(first.ART / "training_v9_run_20261030.json")
    before = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert before["matches_latest_version"] and before["version_status"]["status"] == "COMPLETE"
    files = completion.inventory(job)
    selected = {
        name: url
        for name, url in files.items()
        if name.startswith(CHECKPOINT) or name in {PREFIX + n for n in SIDECARS}
    }
    assert len([n for n in selected if n.startswith(CHECKPOINT)]) == 19
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        inventory = dict(pool.map(describe, sorted(selected.items())))
    small = {}
    for name in sorted(selected):
        if not name.endswith(".json"):
            continue
        relative = PurePosixPath(name).relative_to(PREFIX)
        path = DIRECTORY / "evidence" / str(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with requests.get(selected[name], timeout=(15, 60), stream=True) as response:
                if response.status_code != 200:
                    raise ValueError(f"Evidence status {response.status_code}: {name}")
                data = bytearray()
                for chunk in response.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 2 * 1024 * 1024:
                        raise ValueError(f"Evidence too large: {name}")
        except requests.RequestException as error:
            raise RuntimeError(f"Evidence transport failure: {type(error).__name__}") from None
        value = json.loads(data)
        assert len(data) == inventory[name]["bytes"]
        if inventory[name]["md5"]:
            assert hashlib.md5(data).hexdigest() == inventory[name]["md5"]
        path.write_bytes(data)
        inventory[name]["sha256"] = hashlib.sha256(data).hexdigest()
        small[str(relative)] = value
    after = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert after["matches_latest_version"] and after["version_status"]["status"] == "COMPLETE"
    contract = small["exp005_contract.json"]
    assert small["checkpoint-95/exp005_contract.json"] == contract
    assert (
        contract["sha256"]
        == hashlib.sha256(json.dumps(contract["contract"], sort_keys=True).encode()).hexdigest()
    )
    assert small["checkpoint-95/trainer_state.json"]["global_step"] == 95
    assert small["checkpoint-95/exp005_progress.json"]["optimizer_steps"] == 95
    result = {
        "at_jst": first.now(),
        "kernel": job["kernel"],
        "version": 9,
        "remote": after,
        "checkpoint": "checkpoint-95",
        "optimizer_steps": 95,
        "total_optimizer_steps": 128,
        "contract_sha256": contract["sha256"],
        "files": inventory,
        "bytes": sum(v["bytes"] for v in inventory.values()),
        "all_files_hashed_on_kaggle": False,
    }
    first.execution.save(DIRECTORY / "inventory.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"remote", "files"}}))
    for name, info in inventory.items():
        print(json.dumps({"name": name, **info}))


if __name__ == "__main__":
    main()
