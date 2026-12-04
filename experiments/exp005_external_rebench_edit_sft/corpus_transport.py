"""Kaggle-side retrieval of version-pinned output files, without account credentials."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from urllib.parse import urlsplit

import requests
from data_pipeline import digest, file_sha, safe_path


def read_corpus_catalog(input_root, transport):
    """Read one SHA-pinned catalog from a read-only Kaggle Dataset input."""
    root = Path(input_root).resolve()
    name = transport["catalog_filename"]
    if Path(name).name != name:
        raise ValueError("corpus_catalog_invalid_filename")
    matches = list(root.rglob(name))
    if len(matches) != 1 or not matches[0].resolve().is_relative_to(root):
        raise ValueError("corpus_catalog_input_ambiguous_or_missing")
    source = matches[0]
    if source.stat().st_size > 8_000_000 or file_sha(source) != transport["catalog_sha256"]:
        raise ValueError("corpus_catalog_sha_or_size_mismatch")
    compression = transport.get("catalog_compression", "gzip")
    if compression not in {"gzip", "none"}:
        raise ValueError("corpus_catalog_invalid_compression")
    opener = gzip.open if compression == "gzip" else open
    with opener(source, "rb") as stream:
        content = stream.read(32_000_001)
    if len(content) > 32_000_000:
        raise ValueError("corpus_catalog_expanded_size_limit")
    return json.loads(content)


def download_corpus_source(catalog, output, plan, session=None):
    """Download only sealed tasks; suppress URLs in all errors and progress logs."""
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("corpus_download_destination_not_empty")
    if (
        catalog["kernel"] != plan["source_kernel"]
        or catalog["version"] != plan["source_version"]
        or catalog["plan_sha256"] != digest(plan)
    ):
        raise ValueError("corpus_download_version_mismatch")
    session = requests.Session() if session is None else session
    received = 0
    files = catalog["files"]

    def fetch(name, limit, expected=None):
        nonlocal received
        url = files.get("artifacts/corpus/" + name)
        if not url:
            raise ValueError("corpus_download_required_file_missing")
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "www.kaggleusercontent.com"
            or parsed.username
        ):
            raise ValueError("corpus_download_unexpected_host")
        target = safe_path(output, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".partial")
        count = 0
        try:
            with session.get(url, stream=True, timeout=(30, 120)) as response:
                if response.status_code != 200:
                    raise ValueError("corpus_download_http_status_" + str(response.status_code))
                with temporary.open("wb") as stream:
                    for block in response.iter_content(1024 * 1024):
                        count += len(block)
                        received += len(block)
                        if count > limit or received > plan["maximum_bytes"]:
                            raise ValueError("corpus_download_size_limit")
                        stream.write(block)
            if expected and file_sha(temporary) != expected:
                raise ValueError("corpus_download_sha_mismatch")
            temporary.replace(target)
        except requests.RequestException:
            temporary.unlink(missing_ok=True)
            raise RuntimeError("corpus_download_request_failed") from None
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return target

    split = json.loads(fetch("split_manifest.json", plan["maximum_bytes"]).read_text())
    tasks = split["tasks"]
    rows = plan["observed_results"]
    if (
        len(tasks) != plan["expected_issues"]
        or len({t["instance_id"] for t in tasks}) != len(tasks)
        or [t["instance_id"] for t in tasks[: len(rows)]] != [r["instance_id"] for r in rows]
    ):
        raise ValueError("corpus_download_task_order_mismatch")
    for index, task in enumerate(tasks[: len(rows)], 1):
        prefix = "task_audits/" + task["instance_id"] + "/"
        checkpoint = json.loads(fetch(prefix + "issue_checkpoint.json", 2_000_000).read_text())
        if checkpoint["contract"] != {"task": digest(task), **plan["contract"]}:
            raise ValueError("corpus_download_checkpoint_contract_mismatch")
        if not {"audit.json", "examples.json"} <= checkpoint["files"].keys():
            raise ValueError("corpus_download_required_files_missing")
        for name, expected in checkpoint["files"].items():
            # Validate within the task root, before joining to its prefix.
            safe_path(output / "task_audits" / task["instance_id"], name)
            fetch(prefix + name, plan["maximum_bytes"], expected)
        if index % 25 == 0:
            print(
                json.dumps(
                    {"stage": "corpus_download_progress", "issues": index, "bytes": received}
                ),
                flush=True,
            )
    print(
        json.dumps({"stage": "corpus_download_complete", "issues": len(rows), "bytes": received}),
        flush=True,
    )
    return output
