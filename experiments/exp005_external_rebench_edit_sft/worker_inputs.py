"""Select verified incremental checkpoints for one unchanged task partition."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path


def checkpoint_kernel(root):
    prefix, suffix = "/kaggle/input/notebooks/", "/artifacts/checkpoint"
    if not root.startswith(prefix) or not root.endswith(suffix):
        raise ValueError("Unrecognized dependency checkpoint path: " + root)
    return root[len(prefix) : -len(suffix)]


def build_worker_input_plan(value, kind, worker, metadata_dir):
    """Require every saved receipt, its sealed manifest, and contiguous counters."""
    external = value["external_data"]
    specification = external["dependency_partitions"][kind]
    if worker["partition"] != specification:
        raise ValueError("Worker partition changed before packaging")
    saved = {}
    for path in Path(metadata_dir).glob("*-preserved.json"):
        receipt = json.loads(path.read_text())
        manifest_path = path.with_name(path.name.replace("-preserved.json", "-manifest.json"))
        if receipt["kernel"] in saved:
            raise ValueError("Duplicate checkpoint preservation receipt")
        saved[receipt["kernel"]] = (receipt, manifest_path)
    selected, all_kernels = [], set()
    for root in external["dependency_dirs"]:
        kernel = checkpoint_kernel(root)
        all_kernels.add(kernel)
        receipt, path = saved[kernel]
        content = path.read_bytes()
        expected = external["dependency_part_manifests"][root]
        if (
            expected != receipt["manifest_sha256"]
            or hashlib.sha256(content).hexdigest() != expected
        ):
            raise ValueError("Checkpoint manifest SHA mismatch: " + kernel)
        manifest = json.loads(content)
        proof = manifest.get("task_partition") or {}
        if not all(proof.get(key) == expected for key, expected in specification.items()):
            continue
        if (
            manifest["revision"] != external["revision"]
            or manifest["preparation_source_sha256"]
            != external["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Checkpoint preparation contract changed")
        selected.append((root, manifest))
    selected.sort(key=lambda row: row[1]["processed_issues"])
    receipts, processed, source_shas = set(), 0, set()
    for _root, manifest in selected:
        new_receipts = {
            name for name in manifest["files"] if name.startswith("dependency_receipts/")
        }
        if receipts & new_receipts:
            raise ValueError("Duplicate task receipts in worker checkpoints")
        receipts.update(new_receipts)
        if len(receipts) != manifest["processed_issues"]:
            raise ValueError("Missing task receipts in worker checkpoints")
        processed = manifest["processed_issues"]
        source_shas.add(manifest["source_manifest_sha256"])
    if processed != worker["processed_issues"] or len(source_shas) > 1:
        raise ValueError("Worker saved progress or source identity does not match checkpoints")
    roots = [root for root, _ in selected]
    settings = value["runtime"]["kaggle"][kind]
    sources = [source for source in settings["kernel_sources"] if source not in all_kernels]
    sources.extend(checkpoint_kernel(root) for root in roots)
    return {
        "partition": copy.deepcopy(specification),
        "dependency_dirs": roots,
        "dependency_part_manifests": {
            root: external["dependency_part_manifests"][root] for root in roots
        },
        "kernel_sources": list(dict.fromkeys(sources)),
        "processed_issues": processed,
        "verified_receipt_count": len(receipts),
    }


def apply_worker_input_plan(value, kind):
    """Narrow only the in-memory worker config; retain the global archive catalog."""
    external = value["external_data"]
    plan = external.get("dependency_worker_input_plans", {}).get(kind)
    if plan is None:
        return
    if plan["partition"] != external["dependency_partitions"][kind]:
        raise ValueError("Packaged worker input partition changed")
    roots = plan["dependency_dirs"]
    expected = plan["dependency_part_manifests"]
    if len(set(roots)) != len(roots) or set(roots) != set(expected):
        raise ValueError("Invalid worker checkpoint selection")
    for root in roots:
        if (
            root not in external["dependency_dirs"]
            or external["dependency_part_manifests"].get(root) != expected[root]
        ):
            raise ValueError("Packaged worker checkpoint SHA changed")
    if value["runtime"]["kaggle"][kind]["kernel_sources"] != plan["kernel_sources"]:
        raise ValueError("Worker config and attached checkpoints disagree")
    external["dependency_dirs"] = list(roots)
    external["dependency_part_manifests"] = dict(expected)


def check_input_limit(metadata, limit):
    count = sum(
        len(metadata.get(name) or [])
        for name in ("kernel_sources", "dataset_sources", "competition_sources", "model_sources")
    )
    if count > limit:
        raise ValueError(
            f"Kaggle input limit exceeded: {count} > {limit}; consolidate inputs first"
        )
    return count
