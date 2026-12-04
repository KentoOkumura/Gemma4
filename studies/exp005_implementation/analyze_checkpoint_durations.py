"""Compare copy Notebook wall times from recorded starts and output confirmations."""

import argparse
import json
import statistics
from datetime import datetime
from pathlib import Path


def timestamp(value):
    return datetime.fromisoformat(value)


def describe(rows):
    values = sorted(row["elapsed_minutes"] for row in rows)
    if not values:
        return {"count": 0}
    index = (len(values) - 1) * 0.9
    lower = int(index)
    upper = min(lower + 1, len(values) - 1)
    return {
        "count": len(values),
        "minimum_minutes": values[0],
        "median_minutes": statistics.median(values),
        "p90_minutes": values[lower] + (values[upper] - values[lower]) * (index - lower),
        "maximum_minutes": values[-1],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--observation", type=Path, required=True)
    args = parser.parse_args()
    experiment = (
        Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
    )
    artifacts = experiment / "artifacts"
    observation = json.loads(args.observation.read_text())
    metrics = json.loads((experiment / "metrics.json").read_text())
    preserved = {
        json.loads(path.read_text())["kernel"]
        for path in (artifacts / "kaggle_metadata").glob("*-preserved.json")
    }
    starts, finishes = {}, {}
    for line in (artifacts / "execution_events.jsonl").read_text().splitlines():
        event = json.loads(line)
        if not event.get("kind", "").startswith("deps_saved_"):
            continue
        key = (event["kind"], event["version"])
        if event["stage"] == "notebook_started":
            starts.setdefault(key, event)
        elif event["stage"] == "notebook_output_downloaded":
            finishes.setdefault(key, event)
    complete = []
    for key, finish in finishes.items():
        start = starts.get(key)
        job = metrics["evidence"]["execution"]["jobs"].get(key[0], {}).get(str(key[1]), {})
        if not start or finish["kernel"] not in preserved or job.get("outcome") != "complete":
            continue
        elapsed = (timestamp(finish["at"]) - timestamp(start["at"])).total_seconds() / 60
        if elapsed < 0:
            raise ValueError("Output confirmation predates the start")
        complete.append(
            {
                "kind": key[0],
                "version": key[1],
                "kernel": finish["kernel"],
                "started_at_utc": start["at"],
                "output_confirmed_at_utc": finish["at"],
                "elapsed_minutes": elapsed,
            }
        )
    complete.sort(key=lambda row: row["output_confirmed_at_utc"])
    current = []
    for job in observation["jobs"]:
        if not job["kind"].startswith("deps_saved_"):
            continue
        start = starts.get((job["kind"], job["version"]))
        current.append(
            {
                **job,
                "started_at_utc": start["at"] if start else None,
                "elapsed_minutes": (
                    (
                        timestamp(observation["checked_at_utc"]) - timestamp(start["at"])
                    ).total_seconds()
                    / 60
                    if start
                    else None
                ),
            }
        )
    report = {
        "checked_at_utc": observation["checked_at_utc"],
        "measurement": "Notebook start recorded to first output confirmation; includes queue, "
        "input attachment, copy/hash verification, Kaggle output publication and polling delay. "
        "Not a measurement of file copying alone.",
        "all_verified_copies": describe(complete),
        "recent_10_verified_copies": describe(complete[-10:]),
        "recent_10": complete[-10:],
        "longest_5": sorted(complete, key=lambda row: row["elapsed_minutes"], reverse=True)[:5],
        "current_copies": current,
    }
    (artifacts / "checkpoint_duration_analysis.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
