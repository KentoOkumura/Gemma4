"""Prepare five adapter-only evaluations using authenticated saved baseline evidence."""
# ruff: noqa: E501 -- exact source replacements preserve the existing Notebook cells.

import ast
import copy
import gzip
import hashlib
import json

import jupytext
import run_comparison_v13_20261107 as run

ART = run.prior.ART / "adapter_partitions_20261107"


def main():
    assert not (ART / "prepared.json").exists(), "Already prepared; inspect existing plan"
    ART.mkdir(exist_ok=True)
    exp = run.EXP
    cfg = run.execution.config()
    evidence = run.prior.ART / "comparison_v2_evidence_20261102"
    hashes = run.load(evidence / "evidence_sha256.json")
    sealed = run.load(evidence / "comparison_sha256.json")
    bundle = {
        "manifest": (evidence / "comparison_manifest.json").read_text(),
        "checksums": (evidence / "comparison_sha256.json").read_text(),
        "results": {},
    }
    for name, digest in hashes.items():
        if name.startswith("repeat_01/base/") and name.endswith("/result.json"):
            assert run.sha(evidence / name) == digest == sealed[name]
            bundle["results"][name] = (evidence / name).read_text()
    assert len(bundle["results"]) == 167
    for key, name in (
        ("manifest", "comparison_manifest.json"),
        ("checksums", "comparison_sha256.json"),
    ):
        assert hashlib.sha256(bundle[key].encode()).hexdigest() == hashes[name]
    source = run.prior.SOURCE
    original = source.read_text()
    (ART / "before_inference.py").write_text(original)
    (ART / "before_config.yaml").write_bytes((exp / "config.yaml").read_bytes())
    previous = json.loads(bundle["manifest"])
    assert run.sha(source) == previous["source_sha256"]
    asset = exp / "assets/comparison_base_v2.json.gz"
    payload = json.dumps(bundle, sort_keys=True).encode()
    asset.write_bytes(gzip.compress(payload, mtime=0))
    cfg["comparison"]["saved_base"] = dict(
        source_kernel=run.KERNEL,
        source_version=2,
        manifest_sha256=hashes["comparison_manifest.json"],
        checksums_sha256=hashes["comparison_sha256.json"],
        previous_source_sha256=previous["source_sha256"],
        bundle_path=str(asset.relative_to(exp)),
        bundle_sha256=run.sha(asset),
        maximum_uncompressed_bytes=16 * 1024**2,
        partition_count=5,
        partition_file="comparison_partition.json",
        maximum_parallel_notebooks=1,
        poll_seconds=120,
    )
    assert len(payload) < cfg["comparison"]["saved_base"]["maximum_uncompressed_bytes"]
    helper = (exp / "comparison_partitions.py").read_text()
    helper = helper[helper.index("def comparison_partitions(") :]
    marker = "# %% [markdown]\n# ## 5. Setup and contract checks"
    assert original.count(marker) == 1
    changed = original.replace(marker, "# %%\n" + helper + "\n\n" + marker)
    setup = """    BASELINE = None
    PARTITION = None
    if CONFIG["comparison"].get("saved_base"):
        BASELINE, BASELINE_BUNDLE = load_saved_baseline(PACKAGE_DIR, CONTRACT, INPUT_VERIFICATION)
        PARTITION = select_adapter_partition(PACKAGE_DIR, CONTRACT)
        CONTRACT["full_public_ids"] = CONTRACT["public_ids"]
        CONTRACT["full_confirm_ids"] = CONTRACT["confirm_ids"]
        CONTRACT["public_ids"] = PARTITION["public_ids"]
        CONTRACT["confirm_ids"] = PARTITION["confirm_ids"]
        CONTRACT["partition"] = PARTITION
        TASKS = [task for task in TASKS if task.instance_id in PARTITION["public_ids"]]
        CONFIRM = [row for row in CONFIRM if row["instance_id"] in PARTITION["confirm_ids"]]
"""
    old = '    if CONFIG["comparison"].get("resume_input"):\n'
    assert changed.count(old) == 1
    changed = changed.replace(old, setup + old)
    old = "    prepare_test_environment(CONFIG, OUTPUT)\n"
    changed = changed.replace(
        old,
        """    if BASELINE is not None:
        save_baseline_partition(OUTPUT, PARTITION, BASELINE_BUNDLE, CONFIG["comparison"]["saved_base"])
        seal_comparison(OUTPUT)
        print(json.dumps({"stage": "adapter_partition_ready", **PARTITION}), flush=True)
"""
        + old,
    )
    changed = changed.replace(
        '        for REPEAT in range(1, CONFIG["comparison"]["maximum_repeats"] + 1):',
        '        for REPEAT in range(1, (1 if PARTITION else CONFIG["comparison"]["maximum_repeats"]) + 1):',
    )
    # Both result groups remain paired, but every base result must already exist.
    old = '                    if SAVED["state"] == "unattempted":\n'
    assert changed.count(old) == 2
    changed = changed.replace(
        old,
        old
        + """                        if BASELINE is not None and VARIANT == "base":
                            raise ValueError("verified_baseline_result_missing")
""",
    )
    changed = changed.replace(
        "                        DIRECTORY = begin_attempt(RUN, TASK, session=SESSION)",
        """                        comparison_task_progress(VARIANT, "public", TASK, INDEX, len(TASKS))
                        DIRECTORY = begin_attempt(RUN, TASK, session=SESSION)""",
    )
    changed = changed.replace(
        '                        DIRECTORY = begin_attempt(RUN, TASK, mode="external", session=SESSION)',
        """                        comparison_task_progress(VARIANT, "external", TASK, INDEX, len(CONFIRM))
                        DIRECTORY = begin_attempt(RUN, TASK, mode="external", session=SESSION)""",
    )
    changed = changed.replace(
        '                    RECORDS[VARIANT]["public"].append(',
        """                    if VARIANT == "adapter":
                        comparison_task_progress(VARIANT, "public", TASK, INDEX, len(TASKS), RECORD)
                    RECORDS[VARIANT]["public"].append(""",
    )
    changed = changed.replace(
        '                    RECORDS[VARIANT]["confirm"].append(',
        """                    if VARIANT == "adapter":
                        comparison_task_progress(VARIANT, "external", TASK, INDEX, len(CONFIRM), RECORD)
                    RECORDS[VARIANT]["confirm"].append(""",
    )
    changed = changed.replace(
        "            DECISION = comparison_decision(PUBLIC_RESULT, EXTERNAL_RESULT, REPEAT, CONFIG)",
        """            DECISION = (
                {"action": "await_all_partitions", "partition": PARTITION["index"]}
                if PARTITION else comparison_decision(PUBLIC_RESULT, EXTERNAL_RESULT, REPEAT, CONFIG)
            )""",
    )
    changed = changed.replace(
        "# Parent generation and repaired grading, fresh predictions in both conditions.",
        "# Parent generation and repaired grading; verified saved base and partitioned adapter evaluation.",
    )
    before_funcs = {
        n.name: ast.dump(n) for n in ast.parse(original).body if isinstance(n, ast.FunctionDef)
    }
    after_funcs = {
        n.name: ast.dump(n) for n in ast.parse(changed).body if isinstance(n, ast.FunctionDef)
    }
    assert all(after_funcs[name] == value for name, value in before_funcs.items())
    source.write_text(changed)
    import comparison_partitions as helper_module

    parts = helper_module.comparison_partitions(previous["public_ids"], previous["confirm_ids"], 5)
    policy = copy.deepcopy(cfg["runtime"]["kaggle"]["inference"])
    for row in parts:
        kind = f"comparison_{row['index'] + 1:03d}"
        cfg["experiment"]["notebooks"].append(kind)
        partition_file = exp / f"assets/comparison_partition_{row['index'] + 1:03d}.json"
        run.execution.save(partition_file, row)
        settings = copy.deepcopy(policy)
        settings.update(
            kernel_slug=f"exp005-v13-adapter-{row['index'] + 1:03d}",
            title=f"exp005 v13 adapter {row['index'] + 1:03d}",
            include_experiment_sources=False,
            bootstrap_files=["config.yaml", source.name, str(asset.relative_to(exp))],
            bootstrap_dependency_files=[
                dict(
                    source=str(partition_file.relative_to(run.prior.ROOT)),
                    destination="comparison_partition.json",
                )
            ],
        )
        cfg["runtime"]["kaggle"][kind] = settings
        target = exp / f"{exp.name}_{kind}.py"
        target.write_text(changed)
        row["kind"] = kind
        row["kernel"] = "kentookumura/" + settings["kernel_slug"]
    run.execution.write_config(cfg)
    for path in [source, *(exp / f"{exp.name}_{row['kind']}.py" for row in parts)]:
        jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    proof = dict(
        at_jst=run.now(),
        authorization="2026-11-07 user: この構成にしてください。現在のジョブは停止します。",
        partitions=parts,
        base_results=167,
        adapter_generations=167,
        baseline_bundle_bytes=asset.stat().st_size,
        baseline_uncompressed_bytes=len(payload),
        baseline_bundle_sha256=run.sha(asset),
        previous_source_sha256=previous["source_sha256"],
        existing_functions_unchanged=True,
        maximum_parallel_notebooks=1,
        original_v3_cancel_by_agent=False,
        additional_retry_authorized=False,
    )
    run.execution.save(ART / "prepared.json", proof)
    print(json.dumps(proof, ensure_ascii=False))


if __name__ == "__main__":
    main()
