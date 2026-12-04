"""Reuse fixed baseline result bytes and partition only new adapter evaluations."""

import copy
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath


def comparison_partitions(public_ids, confirm_ids, count):
    if not isinstance(count, int) or count < 1 or count > min(len(public_ids), len(confirm_ids)):
        raise ValueError("invalid_comparison_partition_count")
    if len(set(public_ids + confirm_ids)) != len(public_ids + confirm_ids):
        raise ValueError("duplicate_comparison_task")
    result = [dict(index=i, public_ids=[], confirm_ids=[]) for i in range(count)]
    for key, ids in (("public_ids", public_ids), ("confirm_ids", confirm_ids)):
        start = 0
        for i, row in enumerate(result):
            size = len(ids) // count + (i < len(ids) % count)
            row[key] = ids[start : start + size]
            start += size
    return result


def baseline_comparison_contract(contract):
    """Remove only declared training/adapter changes and operational input bindings."""
    cfg = copy.deepcopy(contract["config"])
    cfg.pop("training", None)
    cfg["experiment"].pop("notebooks", None)
    runtime = cfg["runtime"]
    for key in ("kaggle", "gpu_session_limit_seconds", "training_resume_input"):
        runtime.pop(key, None)
    runtime["resume_dir"] = None
    if runtime.get("official_wheel_preservation", {}).get("manifest_sha256"):
        runtime["official_override_wheels"] = {}
    for key in ("adapter_input", "corpus_input", "corpus_dir", "resume_input", "saved_base"):
        cfg["comparison"].pop(key, None)
    return dict(
        config=cfg,
        public_ids=contract["public_ids"],
        confirm_ids=contract["confirm_ids"],
        model_files=contract["model_files"],
        parent_source=contract["parent_source"],
        external_inputs=contract["external_inputs"],
        corpus_membership={
            key: contract["corpus"]["files"][key]
            for key in ("eligible_tasks.json", "split_manifest.json")
        },
    )


def load_saved_baseline(package, contract, verification):
    policy = contract["config"]["comparison"]["saved_base"]
    path = Path(package) / policy["bundle_path"]
    verification.check(path, policy["bundle_sha256"])
    with gzip.open(path, "rb") as stream:
        raw = stream.read(policy["maximum_uncompressed_bytes"] + 1)
    if len(raw) > policy["maximum_uncompressed_bytes"]:
        raise ValueError("baseline_bundle_too_large")
    bundle = json.loads(raw)
    for key in ("manifest", "checksums"):
        if hashlib.sha256(bundle[key].encode()).hexdigest() != policy[key + "_sha256"]:
            raise ValueError("baseline_manifest_mismatch")
    previous = json.loads(bundle["manifest"])
    checksums = json.loads(bundle["checksums"])
    if previous["source_sha256"] != policy["previous_source_sha256"]:
        raise ValueError("baseline_source_mismatch")
    if baseline_comparison_contract(previous) != baseline_comparison_contract(contract):
        raise ValueError("baseline_scientific_contract_changed")
    records = {"public": {}, "external": {}}
    for name, text in bundle["results"].items():
        parts = PurePosixPath(name).parts
        if (
            len(parts) != 7
            or parts[:3] != ("repeat_01", "base", "tasks")
            or parts[4] not in {"agent", "external"}
            or parts[5:] != ("attempt_001", "result.json")
            or ".." in parts
        ):
            raise ValueError("invalid_baseline_result_path")
        if hashlib.sha256(text.encode()).hexdigest() != checksums.get(name):
            raise ValueError("baseline_result_hash_mismatch")
        row = json.loads(text)
        group = "public" if parts[4] == "agent" else "external"
        expected = contract["public_ids" if group == "public" else "confirm_ids"]
        issue = row["instance_id"]
        expected_directory = hashlib.sha256(issue.encode()).hexdigest()[:24]
        if issue in records[group] or issue not in expected or parts[3] != expected_directory:
            raise ValueError("baseline_result_identity_mismatch")
        if row["state"] not in {"finished", "completed"} or type(row["resolved"]) is not bool:
            raise ValueError("unfinished_baseline_result")
        records[group][issue] = row
    if set(records["public"]) != set(contract["public_ids"]) or set(records["external"]) != set(
        contract["confirm_ids"]
    ):
        raise ValueError("baseline_task_coverage_mismatch")
    verification.note(
        "saved_baseline_verified",
        force=True,
        public=len(records["public"]),
        external=len(records["external"]),
        source_version=policy["source_version"],
        manifest_sha256=policy["manifest_sha256"],
    )
    return records, bundle


def select_adapter_partition(package, contract):
    policy = contract["config"]["comparison"]["saved_base"]
    selected = json.loads((Path(package) / policy["partition_file"]).read_text())
    partitions = comparison_partitions(
        contract["public_ids"], contract["confirm_ids"], policy["partition_count"]
    )
    index = selected.get("index")
    if type(index) is not int or index < 0 or index >= len(partitions):
        raise ValueError("invalid_comparison_partition_index")
    if selected != partitions[index]:
        raise ValueError("comparison_partition_membership_mismatch")
    return selected


def save_baseline_partition(output, selected, bundle, policy):
    output = Path(output)
    inherited = {}
    for name, text in bundle["results"].items():
        parts = PurePosixPath(name).parts
        ids = selected["public_ids" if parts[4] == "agent" else "confirm_ids"]
        if json.loads(text)["instance_id"] not in ids:
            continue
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text)
        inherited[name] = hashlib.sha256(destination.read_bytes()).hexdigest()
    proof = dict(
        source_kernel=policy["source_kernel"],
        source_version=policy["source_version"],
        manifest_sha256=policy["manifest_sha256"],
        checksums_sha256=policy["checksums_sha256"],
        inherited_result_sha256=inherited,
        partition=selected,
        verification_scope="All 167 baseline result JSONs; large traces remain in source output",
    )
    (output / "baseline_reuse.json").write_text(json.dumps(proof, sort_keys=True))
    return proof


def comparison_task_progress(variant, group, task, index, total, record=None, directory=None):
    event = dict(
        stage="comparison_task_finished" if record is not None else "comparison_task_started",
        variant=variant,
        group=group,
        instance_id=task.instance_id,
        index=index,
        total=total,
    )
    if record is not None:
        event.update(state=record["state"], resolved=record.get("resolved", False))
        if directory is not None and (Path(directory) / "result.json").is_file():
            event["result_sha256"] = hashlib.sha256(
                (Path(directory) / "result.json").read_bytes()
            ).hexdigest()
    print(json.dumps(event), flush=True)
