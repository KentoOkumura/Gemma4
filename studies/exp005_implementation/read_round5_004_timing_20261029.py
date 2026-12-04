"""Bounded read of backend cancellation evidence; no remote mutation."""

# ruff: noqa: I001
import json

from kaggle.api.kaggle_api_extended import KaggleApi
import run_remaining_20261026 as run
from api_deadline import read_with_deadline
from inspect_output_inventory import inspect


def main():
    target = {"kind": "data_round5_004", "kernel": "kentookumura/exp005-teacher-round5-004", "version": 1}
    before = read_with_deadline(lambda: inspect(target), 90)
    assert before["matches_latest_version"]
    assert before["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
    api = KaggleApi()
    api.authenticate()

    def collect():
        rows, size = [], 0
        for event in api.kernels_logs_stream(target["kernel"]):
            size += len(json.dumps(event))
            if size > 8000000 or len(rows) >= 20000:
                raise ValueError("Log limit exceeded")
            rows.append(event)
        return rows

    rows = read_with_deadline(collect, 60)
    after = read_with_deadline(lambda: inspect(target), 90)
    assert after["matches_latest_version"]
    path = run.ART / "round5_004_cancellation_timing_20261029.json"
    run.execution.save(path, {"at_jst": run.chain.now(), "target": target,
                              "before": before, "after": after, "events": rows})
    print(json.dumps({"events": len(rows), "first": rows[:1], "last": rows[-4:]}))


if __name__ == "__main__":
    main()
