"""Read bounded raw log events for the already cancelled version, without mutation."""

# ruff: noqa: I001
import json

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_four_20261025 as run
from api_deadline import read_with_deadline
from inspect_output_inventory import inspect


def collect():
    api = KaggleApi()
    api.authenticate()
    rows, size = [], 0
    for event in api.kernels_logs_stream("kentookumura/exp005-teacher-worker-005"):
        size += len(json.dumps(event))
        if size > 8_000_000 or len(rows) >= 20000:
            raise ValueError("Bounded log collection limit exceeded")
        rows.append(event)
    return rows


def main():
    target = {
        "kind": "data_worker_005",
        "kernel": "kentookumura/exp005-teacher-worker-005",
        "version": 9,
    }
    before = read_with_deadline(lambda: inspect(target), 90)
    assert before["matches_latest_version"]
    assert before["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
    rows = read_with_deadline(collect, 60)
    after = read_with_deadline(lambda: inspect(target), 90)
    assert after["matches_latest_version"]
    destination = run.ART / "worker005_v9_raw_log_events_20261026.json"
    run.old.chain.repair.execution.save(
        destination, {"target": target, "before": before, "after": after, "events": rows}
    )
    print(
        json.dumps(
            {
                "events": len(rows),
                "keys": sorted({key for row in rows for key in row}),
                "first": rows[:1],
                "last": rows[-3:],
            }
        )
    )


if __name__ == "__main__":
    main()
