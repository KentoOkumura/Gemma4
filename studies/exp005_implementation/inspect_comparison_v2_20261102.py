"""Inspect the exact inference v2 and retrieve bounded, small result evidence."""
# ruff: noqa: I001 -- run_comparison sets the experiment import path first.

import json
import hashlib
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath

import run_comparison_20261031 as run
import inspect_failed_comparison_20261101 as previous
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

from prepare_comparison_v2_20261101 import V2
from retry_teacher_worker003_v4_20261023 import read_process

OUTPUT = run.ART / "comparison_v2_evidence_20261102"
CORE = previous.CORE | {"resume_lineage.json"}


def cached_fetch(item):
    name, _ = item
    relative = name.removeprefix(previous.PREFIX)
    assert name.startswith(previous.PREFIX)
    assert not PurePosixPath(relative).is_absolute() and ".." not in PurePosixPath(relative).parts
    path = OUTPUT / relative
    if path.is_file():
        raw = path.read_bytes()
        assert len(raw) <= 2 * 1024**2
        return relative, json.loads(raw), hashlib.sha256(raw).hexdigest(), len(raw)
    return previous.fetch(item)


def main():
    OUTPUT.mkdir(exist_ok=True)
    job = run.load(V2 / "run.json")
    assert job["version"] == 2
    before = run.read_with_deadline(lambda: run.inspect(job), 90)
    assert before["matches_latest_version"]
    run.execution.save(OUTPUT / "remote_before.json", before)
    print(json.dumps(dict(at_jst=run.now(), remote=before)), flush=True)
    _, stdout, stderr, expired = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
    )
    (OUTPUT / "v2.log").write_text(stdout)
    (OUTPUT / "v2.stderr").write_text(stderr)
    assert before["version_status"]["status"] in {"COMPLETE", "ERROR"}
    previous.OUTPUT, previous.CORE = OUTPUT, CORE
    api = KaggleApi()
    api.authenticate()
    rows, inventory, token = [], {}, None
    with api.build_kaggle_client() as client:
        for page in range(100):
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = job["kernel"].split("/")
            request.version_label, request.page_size = "v2", 200
            if token:
                request.page_token = token
            result = run.read_with_deadline(
                lambda request=request: (
                    client.kernels.kernels_api_client.list_kernel_session_output(request)
                ),
                90,
            )
            selected = {}
            for item in result.files or []:
                name = item.file_name
                inventory[name] = True
                relative = name.removeprefix(previous.PREFIX)
                if name.startswith(previous.PREFIX) and (
                    relative in CORE
                    or (
                        relative.startswith("repeat_")
                        and PurePosixPath(relative).name in {"result.json", "started.json"}
                    )
                ):
                    selected[name] = item.url
            with ThreadPoolExecutor(max_workers=4) as pool:
                rows.extend(pool.map(cached_fetch, selected.items()))
            assert sum(row[3] for row in rows) <= 24 * 1024**2
            print(
                json.dumps(dict(page=page + 1, listed=len(inventory), small_files=len(rows))),
                flush=True,
            )
            token = result.next_page_token
            known = {name: value for name, value, _, _ in rows}
            if "comparison_sha256.json" in known and CORE <= known.keys():
                required = {previous.PREFIX + name for name in known["comparison_sha256.json"]}
                if required <= inventory.keys():
                    break
            if not token:
                break
            time.sleep(2)
        else:
            raise ValueError("Output exceeds listing bound")
    values = {name: value for name, value, _, _ in rows}
    hashes = {name: digest for name, _, digest, _ in rows}
    assert CORE <= values.keys()
    manifest, sealed = values["comparison_manifest.json"], values["comparison_sha256.json"]
    assert manifest["source_sha256"] == job["package"]["source_sha256"]
    assert (
        manifest["adapter_manifest"]["files"]
        == run.load(run.ART / "training_v11_completion_evidence_20261030/adapter_manifest.json")[
            "files"
        ]
    )
    for name, digest in hashes.items():
        if name != "comparison_sha256.json":
            assert sealed[name] == digest, f"Published small evidence changed: {name}"
    missing = [name for name in sealed if previous.PREFIX + name not in inventory]
    assert not missing, "Sealed files absent from published output"
    old_hashes = run.load(run.ART / "comparison_v1_evidence_20261101/evidence_sha256.json")
    inherited = {k: v for k, v in old_hashes.items() if k.endswith("/result.json")}
    assert len(inherited) == 147 and all(hashes.get(k) == v for k, v in inherited.items())
    assert values["resume_lineage.json"]["inherited_result_sha256"] == inherited
    summaries, identities, unfinished = {}, set(), []
    for name, value in values.items():
        if not name.startswith("repeat_") or not name.endswith("/result.json"):
            continue
        parts = PurePosixPath(name).parts
        assert len(parts) == 7 and parts[1] in {"base", "adapter"}
        group = parts[0] + "/" + parts[1] + "/" + ("public" if parts[4] == "agent" else "external")
        expected = manifest["public_ids" if parts[4] == "agent" else "confirm_ids"]
        identity = (group, value["instance_id"])
        assert identity not in identities and value["instance_id"] in expected
        identities.add(identity)
        row = summaries.setdefault(group, dict(records=0, resolved=0, states=Counter(), errors=[]))
        row["records"] += 1
        row["resolved"] += bool(value.get("resolved"))
        row["states"][value["state"]] += 1
        if value.get("error") or value.get("error_message"):
            row["errors"].append(
                dict(
                    instance_id=value["instance_id"],
                    error=value.get("error") or value.get("error_message"),
                )
            )
    for name in values:
        if name.startswith("repeat_") and name.endswith("/started.json"):
            if name.removesuffix("started.json") + "result.json" not in values:
                unfinished.append(name)
    after = run.read_with_deadline(lambda: run.inspect(job), 90)
    assert after["matches_latest_version"]
    total = sum(row["records"] for row in summaries.values())
    public = {"base": {}, "adapter": {}}
    for name, value in values.items():
        parts = PurePosixPath(name).parts
        if (
            name.startswith("repeat_01/")
            and name.endswith("/result.json")
            and len(parts) == 7
            and parts[4] == "agent"
        ):
            public[parts[1]][value["instance_id"]] = value
    common = sorted(public["base"].keys() & public["adapter"].keys())
    paired_subset = dict(
        tasks=len(common),
        ids=common,
        base_resolved=sum(bool(public["base"][k].get("resolved")) for k in common),
        adapter_resolved=sum(bool(public["adapter"][k].get("resolved")) for k in common),
        improved=sum(
            not public["base"][k].get("resolved") and bool(public["adapter"][k].get("resolved"))
            for k in common
        ),
        regressed=sum(
            bool(public["base"][k].get("resolved")) and not public["adapter"][k].get("resolved")
            for k in common
        ),
        scope=(
            "Only completed common tasks in the interrupted first comparison; not the full result"
        ),
    )
    for row in summaries.values():
        row["error_counts"] = Counter(str(item["error"]) for item in row["errors"])
        row["timeout_count"] = sum(
            "timed out" in str(item["error"]).lower() or "timeout" in str(item["error"]).lower()
            for item in row["errors"]
        )
    report = dict(
        observed_at_jst=run.now(),
        kernel=job["kernel"],
        version=2,
        kaggle_status=after["version_status"]["status"],
        inherited_results=147,
        inherited_result_hashes_unchanged=True,
        total_results=total,
        new_results=total - 147,
        first_comparison_target=334,
        remaining_first_comparison=334
        - sum(v["records"] for k, v in summaries.items() if k.startswith("repeat_01/")),
        results=summaries,
        completed_common_public=paired_subset,
        readouts=values["paired_results.json"],
        unfinished_attempts=unfinished,
        adapter_probability_check=values["adapter_probability_check.json"],
        manifest_sha256=hashes["comparison_manifest.json"],
        checksum_manifest_sha256=hashes["comparison_sha256.json"],
        lineage_sha256=hashes["resume_lineage.json"],
        listed_files=len(inventory),
        inventory_scope="All sealed comparison files; unsealed runtime contents need not be listed",
        sealed_files=len(sealed),
        all_sealed_files_published=True,
        downloaded_small_files=len(rows),
        downloaded_bytes=sum(row[3] for row in rows),
        verified_small_files=len(hashes) - 1,
        all_large_files_verified=False,
        large_output_bodies_downloaded=False,
        log_sha256=run.sha(OUTPUT / "v2.log"),
        log_stream_timed_out=expired,
        experiment_judgment="pending",
    )
    run.execution.save(OUTPUT / "remote_after.json", after)
    run.execution.save(OUTPUT / "evidence_sha256.json", hashes)
    run.execution.save(OUTPUT / "published_inventory.json", sorted(inventory))
    run.execution.save(OUTPUT / "assessment.json", report)
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
