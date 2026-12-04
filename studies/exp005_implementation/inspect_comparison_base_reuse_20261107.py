"""Compare saved baseline contracts without changing the running comparison."""

import json

import run_comparison_v13_20261107 as run


def differences(old, new, path=""):
    if isinstance(old, dict) and isinstance(new, dict):
        return [
            item
            for key in sorted(old.keys() | new.keys())
            for item in differences(old.get(key), new.get(key), f"{path}.{key}".strip("."))
        ]
    return [] if old == new else [path]


def main():
    directory = run.prior.ART / "comparison_v2_evidence_20261102"
    manifest = run.load(directory / "comparison_manifest.json")
    hashes = run.load(directory / "evidence_sha256.json")
    sealed = run.load(directory / "comparison_sha256.json")
    assert run.sha(directory / "comparison_manifest.json") == hashes["comparison_manifest.json"]
    records = []
    for name, digest in hashes.items():
        if name.startswith("repeat_01/base/") and name.endswith("/result.json"):
            assert run.sha(directory / name) == digest == sealed[name]
            records.append(run.load(directory / name))
    cfg = run.execution.config()
    old_cfg = manifest["config"]
    agent_equal = old_cfg["agent"] == cfg["agent"]
    wheel_policy_equal = all(
        old_cfg["runtime"][key] == cfg["runtime"][key]
        for key in ("official_wheels", "official_wheel_preservation", "evaluation_environment")
    )
    corpus = run.load(run.ART / "input_evidence/corpus_input/input_manifest.json")
    membership_equal = all(
        manifest["corpus"]["files"][name] == corpus["files"][name]
        for name in ("eligible_tasks.json", "split_manifest.json")
    )
    assert agent_equal and wheel_policy_equal and membership_equal
    report = {
        "at_jst": run.now(),
        "base_results_with_verified_local_sha256": len(records),
        "base_resolved": sum(bool(row.get("resolved")) for row in records),
        "public_tasks": len(manifest["public_ids"]),
        "external_tasks": len(manifest["confirm_ids"]),
        "source_identical": manifest["source_sha256"] == run.sha(run.prior.SOURCE),
        "agent_generation_and_grading_config_identical": agent_equal,
        "official_wheel_and_test_environment_policies_identical": wheel_policy_equal,
        "eligible_tasks_and_split_hashes_identical": membership_equal,
        "official_override_difference_explanation": (
            "prepare_official_wheel_input clears overrides after checking the same fixed manifest"
        ),
        "config_difference_paths": differences(manifest["config"], cfg),
        "base_results": {
            key: {k: v for k, v in value.items() if k in {"records", "resolved", "states"}}
            for key, value in run.load(directory / "assessment.json")["results"].items()
            if "/base/" in key
        },
        "evidence_directory": str(directory),
        "large_output_bodies_reverified": False,
        "job_changed": False,
    }
    run.execution.save(run.ART / "base_reuse_inspection.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
