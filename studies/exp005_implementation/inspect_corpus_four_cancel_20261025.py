"""Inspect the cancelled version's output metadata without downloading artifacts."""

# ruff: noqa: I001
import json

import run_corpus_four_20261025 as run
from api_deadline import read_with_deadline
from inspect_output_inventory import inspect


def main():
    destination = run.ART / "corpus_four_cancel_inventory_20261025.json"
    assert not destination.exists()
    state = json.loads(run.STATE.read_text())
    source = state["jobs"]["data_worker_005"]
    job = {"kind": "data_worker_005", "kernel": source["kernel"], "version": source["version"]}
    assert job["version"] == 8
    report = {
        "at_jst": run.old.chain.now(),
        "observation": read_with_deadline(lambda: inspect(job), 90),
        "remote_mutations": False,
    }
    run.setup.assert_worker001_unchanged()
    run.old.chain.repair.execution.save(destination, report)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
