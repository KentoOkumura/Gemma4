"""Join identical first-attempt IDs and retain paired outcomes and timings."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from audit import verified_control, write_json
from training_examples import sha

ROOT = Path(__file__).resolve().parent


def paired(expected, baseline, observed):
    if (
        len(set(expected)) != len(expected)
        or set(expected) != set(observed)
        or not set(expected) <= set(baseline)
        or not expected
    ):
        raise ValueError("paired readout needs a complete identical nonempty cohort")
    rows = []
    summary = Counter()
    by_repo = defaultdict(Counter)
    for issue in expected:
        v9 = observed[issue]
        control = baseline[issue]
        if (
            v9["instance_id"] != issue
            or v9["repo"] != control["repo"]
            or v9["state"] != "completed"
            or type(v9["resolved"]) is not bool
        ):
            raise ValueError(f"invalid V9 result: {issue}")
        left, right = control["resolved"], v9["resolved"]
        bucket = {
            (True, True): "both_resolved",
            (True, False): "control_only",
            (False, True): "v9_only",
            (False, False): "both_failed",
        }[left, right]
        summary[bucket] += 1
        by_repo[control["repo"]][bucket] += 1
        rows.append(
            dict(
                instance_id=issue,
                repo=control["repo"],
                control_resolved=left,
                v9_resolved=right,
                outcome=bucket,
                control_error=control["error"],
                v9_error=v9["error"],
                control_empty_patch=control["empty_patch"],
                v9_empty_patch=v9["empty_patch"],
                control_generation_seconds=None,
                v9_generation_seconds=v9["generation_seconds"],
                control_patch_sha256=control["patch_sha256"],
                v9_patch_sha256=v9["patch_sha256"],
            )
        )

    def aggregate(counts):
        keys = ["both_resolved", "v9_only", "control_only", "both_failed"]
        n = sum(counts.values())
        left = counts["control_only"] + counts["both_resolved"]
        right = counts["v9_only"] + counts["both_resolved"]
        return dict(
            denominator=n,
            control_resolved=left,
            v9_resolved=right,
            control_rate=left / n,
            v9_rate=right / n,
            net_gain=right - left,
            **{k: counts[k] for k in keys},
        )

    return rows, {
        "overall": aggregate(summary),
        "by_repository": {k: aggregate(v) for k, v in sorted(by_repo.items())},
        "auxiliary": {
            f"{name}_{stat}": sum(
                bool(r[f"{name}_empty_patch"])
                if stat == "empty_patches"
                else "timeout" in str(r[f"{name}_error"]).lower()
                for r in rows
            )
            for name in ("control", "v9")
            for stat in ("empty_patches", "timeouts")
        },
        "v9_generation_seconds": sum(r["v9_generation_seconds"] for r in rows),
        "control_generation_seconds": None,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("outputs", nargs="+", type=Path)
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "config.yaml").read_text())
    parent = ROOT.parent / config["lineage"]["parent"]
    _, baseline = verified_control(parent, config)
    bundle = json.loads(gzip.decompress((parent / config["control"]["package"]).read_bytes()))
    checksums = json.loads(bundle["checksums"])
    for relative, raw in bundle["results"].items():
        if "/external/" in relative:
            rec = baseline[json.loads(raw)["instance_id"]]
            rec["patch_sha256"] = checksums[relative.replace("result.json", "agent.patch")]
            rec["empty_patch"] = rec["patch_sha256"] == hashlib.sha256(b"").hexdigest()
    expected = json.loads((ROOT / "assets/eligible_ids.json").read_text())
    binding = {
        key: config["comparison"][key]
        for key in ["eligible_ids_sha256", "evaluation_sha256", "harness_sha256"]
    }
    binding["archive_sha256"] = config["reference"]["archive_sha256"]
    observed = {}
    for output in args.outputs:
        env = json.loads((output / "environment.json").read_text())
        if any(env[k] != v for k, v in binding.items()):
            raise ValueError("environment binding mismatch")
        for path in output.glob("*/result.json"):
            r = json.loads(path.read_text())
            if (
                any(r[k] != v for k, v in binding.items())
                or sha(path.parent / "agent.patch") != r["patch_sha256"]
                or path.parent.name != r["instance_id"]
                or r["instance_id"] in observed
            ):
                raise ValueError(f"duplicate or mismatched result: {path}")
            observed[r["instance_id"]] = r
    rows, summary = paired(expected, baseline, observed)
    path = ROOT / "artifacts/paired_results.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    write_json(ROOT / "artifacts/paired_summary.json", summary)
    print(json.dumps(summary["overall"]))


if __name__ == "__main__":
    main()
