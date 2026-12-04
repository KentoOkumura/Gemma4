# %% [markdown]
# # Preserve the original official wheel bytes
# 1. Imports and configuration
# 2. Verify mounted wheels or recover the pinned historical file
# 3. Publish a complete manifest after checking every saved file

# %%
import hashlib
import json
import shutil
from pathlib import Path
from urllib.parse import quote

import requests
import yaml


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


# %% [markdown]
# ## Verify and preserve the fixed wheel set
# All computation and large transfers run on Kaggle CPU. A changed historical
# download fails the original SHA check; no replacement package is accepted.


# %%
def preserve_official_wheels(config, destination):
    runtime = config["runtime"]
    policy = runtime["official_wheel_preservation"]
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    expected = runtime["original_wheel_sha256"]
    total = 0
    sources = {}
    for name, digest in expected.items():
        if Path(name).name != name or not name.endswith(".whl"):
            raise ValueError("Unsafe wheel filename")
        target = destination / name
        source = Path(runtime["wheelhouse_dir"]) / name
        if name in runtime.get("official_override_wheels", {}):
            source = Path(runtime["evaluation_environment"]["wheelhouse_dir"]) / (
                "official__" + name
            )
        if source.is_file() and sha256_file(source) == digest:
            size = source.stat().st_size
            if (
                total + size > policy["max_bytes"]
                or size + policy["reserve_bytes"] > shutil.disk_usage(destination).free
            ):
                raise RuntimeError("Insufficient preservation capacity")
            shutil.copyfile(source, target)
            sources[name] = "verified_attached_file"
        else:
            url = policy["download_base_url"].rstrip("/") + "/" + quote(name, safe="")
            partial = target.with_suffix(".partial")
            try:
                with requests.get(
                    url,
                    params={"datasetVersionNumber": runtime["official_wheelhouse_version"]},
                    stream=True,
                    timeout=policy["request_timeout_seconds"],
                ) as response:
                    response.raise_for_status()
                    size = 0
                    with partial.open("wb") as stream:
                        for block in response.iter_content(1024 * 1024):
                            size += len(block)
                            if (
                                total + size > policy["max_bytes"]
                                or len(block) + policy["reserve_bytes"]
                                > shutil.disk_usage(destination).free
                            ):
                                raise RuntimeError("Insufficient preservation capacity")
                            stream.write(block)
                if sha256_file(partial) != digest:
                    raise ValueError("Historical wheel SHA mismatch: " + name)
                partial.replace(target)
            finally:
                partial.unlink(missing_ok=True)
            sources[name] = "verified_historical_download"
        if sha256_file(target) != digest:
            raise ValueError("Saved wheel SHA mismatch: " + name)
        total += target.stat().st_size
        print(
            json.dumps(
                {
                    "stage": "official_wheel_preserved",
                    "file": name,
                    "verified_files": len(sources),
                    "source": sources[name],
                    "output_bytes": total,
                }
            ),
            flush=True,
        )
    manifest = {
        "dataset": policy["dataset"],
        "version": runtime["official_wheelhouse_version"],
        "files": expected,
        "sources": sources,
        "output_bytes": total,
    }
    path = destination / "input_manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    proof = {
        "all_files_verified": True,
        "verified_files": len(expected),
        "manifest_sha256": sha256_file(path),
        "output_bytes": total,
    }
    (destination / "verification.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps({"stage": "official_wheels_complete", **proof}), flush=True)
    return proof


# %% [markdown]
# ## Run and retain verification evidence

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Official wheel preservation runs only on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    preserve_official_wheels(CONFIG, Path.cwd() / "artifacts/official_wheels")
