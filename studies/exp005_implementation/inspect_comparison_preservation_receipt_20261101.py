"""Compare saved result digests without fetching large output files."""

import json

import run_comparison_20261031 as run
from prepare_comparison_preservation_20261101 import DIRECTORY


def main():
    original = run.load(run.ART / "comparison_v1_evidence_20261101/evidence_sha256.json")
    original = {k: v for k, v in original.items() if k.endswith("/result.json")}
    receipt = run.load(DIRECTORY / "verification.json")
    preserved = receipt["result_sha256"]
    report = dict(
        original_count=len(original),
        preserved_count=len(preserved),
        missing=sorted(set(original) - set(preserved)),
        additional=sorted(set(preserved) - set(original)),
        changed=[k for k in original.keys() & preserved.keys() if original[k] != preserved[k]],
        record_counts={k: len(v) for k, v in receipt["records"].items()},
    )
    print(json.dumps(report, ensure_ascii=False))
    run.execution.save(DIRECTORY / "result_hash_comparison.json", report)


if __name__ == "__main__":
    main()
