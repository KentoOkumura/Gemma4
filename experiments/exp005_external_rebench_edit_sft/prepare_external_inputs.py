"""Acquire immutable external inputs; run via uv from the repository root."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError

import yaml
from data_pipeline import file_sha, patch_sections, save_json


def get_json(url):
    if url.startswith("https://api.github.com/") and shutil.which("gh"):
        result = subprocess.run(
            ["gh", "api", url.removeprefix("https://api.github.com/")],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return json.loads(result.stdout)
    request = urllib.request.Request(url, headers={"User-Agent": "Gemma4-exp005"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def repository_metadata(url):
    try:
        info = get_json(url)
        return {
            "verified": True,
            "source": info.get("source", info)["full_name"],
            "license": (info.get("license") or {}).get("spdx_id"),
            "id": info["id"],
            "url": info["html_url"],
        }
    except HTTPError as error:
        if error.code != 404:
            raise
        return {
            "verified": False,
            "source": url.removeprefix("https://api.github.com/repos/"),
            "unavailable_reason": "github_repository_http_404",
            "url": url,
        }


def prepare(config, destination):
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    source = config["external_data"]
    api = f"https://huggingface.co/api/datasets/{source['dataset']}/revision/{source['revision']}?blobs=true"
    metadata = get_json(api)
    if metadata["sha"] != source["revision"]:
        raise ValueError("dataset_revision_mismatch")
    save_json(destination / "dataset_metadata.json", metadata)
    rows, source_files = [], {}
    for sibling in metadata["siblings"]:
        name = sibling["rfilename"]
        if not name.startswith("data/") or not name.endswith(".parquet"):
            continue
        path = destination / "raw" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            url = f"https://huggingface.co/datasets/{source['dataset']}/resolve/"
            temporary = path.with_suffix(path.suffix + ".part")
            urllib.request.urlretrieve(url + source["revision"] + "/" + name, temporary)
            temporary.replace(path)
        source_files[name] = file_sha(path)
        if sibling.get("lfs", {}).get("sha256") != source_files[name]:
            raise ValueError(f"pinned_parquet_content_mismatch: {name}")
        parquet = pq.ParquetFile(path)
        columns = [
            name
            for name in parquet.schema_arrow.names
            if name not in {"interface", "pr_description"}
        ]
        for batch in parquet.iter_batches(
            batch_size=source["parquet_batch_size"], columns=columns, use_threads=False
        ):
            selected = batch.filter(pc.equal(batch.column("language"), "python"))
            rows.extend(selected.to_pylist())
        print(json.dumps({"stage": "parquet_loaded", "python_tasks": len(rows)}), flush=True)
    public = [
        json.loads(line) for line in Path(source["public_tasks_path"]).read_text().splitlines()
    ]
    if file_sha(source["public_tasks_path"]) != config["validation"]["tasks_sha256"]:
        raise ValueError("public_tasks_mismatch")
    ancestry_file = destination / "ancestry.json"
    ancestry = json.loads(ancestry_file.read_text()) if ancestry_file.exists() else {}
    repositories = sorted({row["repo"].lower() for row in [*rows, *public]})
    pending = [repo for repo in repositories if repo not in ancestry]
    workers = source["repository_workers"]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for offset in range(0, len(pending), workers):
            batch = pending[offset : offset + workers]
            urls = ["https://api.github.com/repos/" + repo for repo in batch]
            for repo, info in zip(batch, executor.map(repository_metadata, urls), strict=True):
                ancestry[repo] = info
                save_json(ancestry_file, ancestry)
            print(
                json.dumps(
                    {
                        "stage": "repository_metadata",
                        "completed": len(ancestry),
                        "total": len(repositories),
                    }
                ),
                flush=True,
            )
    # Git mirrors are acquisition caches, not included in the offline bundle.
    mirrors = destination.parent / "git-cache"
    mirrors.mkdir(exist_ok=True)
    preparation = []
    public_ids = {row["instance_id"] for row in public}
    all_tasks = [*rows, *public]
    receipts = destination.parent / "snapshot-receipts"
    receipts.mkdir(exist_ok=True)
    repository_locks = {name: threading.Lock() for name in repositories}

    def prepare_row(row):
        original_sha = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        receipt = receipts / (hashlib.sha256(row["instance_id"].encode()).hexdigest() + ".json")
        if receipt.is_file():
            saved = json.loads(receipt.read_text())
            if saved["source_sha256"] == original_sha and all(
                (destination / name).is_file() and file_sha(destination / name) == expected
                for name, expected in saved["files"].items()
            ):
                row.update(saved["row"])
                return saved["outcome"]
        with repository_locks[row["repo"].lower()]:
            try:
                is_public = row["instance_id"] in public_ids
                if not ancestry[row["repo"].lower()].get("verified"):
                    raise ValueError("unverified_repository_metadata")
                if not re.fullmatch(r"[\w.-]+", row["instance_id"]) or row["instance_id"] == "..":
                    raise ValueError("unsafe_instance_id")
                if not re.fullmatch(r"[a-fA-F0-9]{40}", row["base_commit"]):
                    raise ValueError("invalid_base_commit")
                if not is_public and row["license"] not in source["licenses"]:
                    return None
                if not is_public and ancestry[row["repo"].lower()]["license"] != row["license"]:
                    raise ValueError("repository_license_requires_review")
                # Unsupported teacher operations can still be confirmation tasks.
                sections = [
                    {"path": name}
                    for name in re.findall(r"^--- a/(.+)$", row["patch"], re.MULTILINE)
                ]
                mirror = mirrors / (row["repo"].replace("/", "__") + ".git")
                if not mirror.exists():
                    subprocess.run(["git", "init", "--bare", "-q", str(mirror)], check=True)
                present = subprocess.run(
                    [
                        "git",
                        "--git-dir",
                        str(mirror),
                        "cat-file",
                        "-e",
                        row["base_commit"] + "^{commit}",
                    ],
                    capture_output=True,
                )
                if present.returncode:
                    subprocess.run(
                        [
                            "git",
                            "--git-dir",
                            str(mirror),
                            "fetch",
                            "--depth=1",
                            "--no-tags",
                            "https://github.com/" + row["repo"],
                            row["base_commit"] + ":refs/exp005/" + row["base_commit"],
                        ],
                        check=True,
                        capture_output=True,
                    )
                snapshot = destination / "snapshots" / (row["instance_id"] + ".tar.gz")
                snapshot.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    [
                        "git",
                        "--git-dir",
                        str(mirror),
                        "archive",
                        "--format=tar.gz",
                        "--output",
                        str(snapshot),
                        row["base_commit"],
                    ],
                    check=True,
                )
                fingerprints = []
                for section in sections:
                    result = subprocess.run(
                        [
                            "git",
                            "--git-dir",
                            str(mirror),
                            "show",
                            row["base_commit"] + ":" + section["path"],
                        ],
                        check=True,
                        capture_output=True,
                    )
                    fingerprints.append(hashlib.sha256(result.stdout).hexdigest())
                    try:
                        parsed = next(
                            item
                            for item in patch_sections(row["patch"])
                            if item["path"] == section["path"]
                        )
                        content = result.stdout.decode("utf-8")
                        for hunk in parsed["hunks"]:
                            if hunk["old"] and hunk["old"] in content:
                                normalized = " ".join(re.findall(r"\w+|[^\w\s]", hunk["old"]))
                                fingerprints.append(hashlib.sha256(normalized.encode()).hexdigest())
                    except (ValueError, StopIteration, UnicodeDecodeError):
                        pass
                row["base_code_fingerprints"] = fingerprints
                row["snapshot_sha256"] = file_sha(snapshot)
                row["snapshot_file"] = str(snapshot.relative_to(destination))
                # Licenses at the actual base commit are retained for attribution/review.
                listing = subprocess.run(
                    ["git", "--git-dir", str(mirror), "ls-tree", "--name-only", row["base_commit"]],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                licenses = [
                    name
                    for name in listing.stdout.splitlines()
                    if name.lower().startswith(("license", "copying"))
                ]
                if not licenses:
                    raise ValueError("base_license_file_missing")
                for name in licenses:
                    content = subprocess.run(
                        ["git", "--git-dir", str(mirror), "show", row["base_commit"] + ":" + name],
                        check=True,
                        capture_output=True,
                    ).stdout
                    path = destination / "licenses" / row["instance_id"] / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(content)
                row["base_license_files"] = {
                    name: file_sha(destination / "licenses" / row["instance_id"] / name)
                    for name in licenses
                }
                outcome = {"instance_id": row["instance_id"], "prepared": True}
            except (ValueError, subprocess.CalledProcessError) as error:
                row["preparation_error"] = str(error)
                outcome = {
                    "instance_id": row["instance_id"],
                    "prepared": False,
                    "reason": str(error),
                }
        if outcome["prepared"]:
            files = {row["snapshot_file"]: row["snapshot_sha256"]}
            files.update(
                {
                    "licenses/" + row["instance_id"] + "/" + name: value
                    for name, value in row["base_license_files"].items()
                }
            )
            save_json(
                receipt,
                {"source_sha256": original_sha, "row": row, "outcome": outcome, "files": files},
            )
        return outcome

    workers = source["snapshot_workers"]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for offset in range(0, len(all_tasks), workers):
            batch = all_tasks[offset : offset + workers]
            preparation.extend(result for result in executor.map(prepare_row, batch) if result)
            completed = min(offset + workers, len(all_tasks))
            if completed % 10 == 0 or completed == len(all_tasks):
                print(
                    json.dumps(
                        {
                            "stage": "snapshots",
                            "completed": completed,
                            "prepared": sum(row["prepared"] for row in preparation),
                            "total": len(all_tasks),
                        }
                    ),
                    flush=True,
                )
    save_json(destination / "ancestry.json", ancestry)
    save_json(destination / "preparation.json", preparation)
    for name, items in (("tasks.jsonl", rows), ("public_tasks.jsonl", public)):
        (destination / name).write_text("".join(json.dumps(row) + "\n" for row in items))
    save_json(
        destination / "input_manifest.json",
        {
            "dataset": source["dataset"],
            "revision": source["revision"],
            "dataset_license": "CC-BY-4.0",
            "attribution": "SWE-rebench V2, Nebius, https://huggingface.co/datasets/nebius/SWE-rebench-V2",
            "files": {
                str(path.relative_to(destination)): file_sha(path)
                for path in sorted(destination.rglob("*"))
                if path.is_file() and path.name != "input_manifest.json"
            },
            "parquet_files": source_files,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()
    prepare(yaml.safe_load(Path(arguments.config).read_text()), arguments.output)
