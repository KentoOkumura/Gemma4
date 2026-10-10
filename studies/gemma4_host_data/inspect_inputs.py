"""Inspect public tasks and host file inventory without running supplied code."""

from __future__ import annotations

import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ARCHIVE = ROOT / "docs/official/archive/host-data-20261010"


def main() -> None:
    source = ROOT / "data/raw/tasks.jsonl"
    tasks = [json.loads(line) for line in source.read_text().splitlines() if line.strip()]
    inventory = json.loads((ARCHIVE / "files.json").read_text())
    groups: dict[str, list] = {}
    for file in inventory["files"]:
        groups.setdefault(file["name"].split("/")[0], []).append(file)
    lengths = {}
    for field in ("problem_statement", "hints_text", "patch", "test_patch"):
        values = [len(t[field]) for t in tasks]
        lengths[field] = {
            "min": min(values),
            "median": float(np.median(values)),
            "p90": float(np.percentile(values, 90)),
            "max": max(values),
            "empty": values.count(0),
        }
    summary = {
        "tasks_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "task_count": len(tasks),
        "fields": sorted({k for t in tasks for k in t}),
        "duplicate_instance_ids": len(tasks) - len({t["instance_id"] for t in tasks}),
        "unique_repo_base_commits": len({(t["repo"], t["base_commit"]) for t in tasks}),
        "repo_counts": dict(Counter(t["repo"] for t in tasks).most_common()),
        "character_counts": lengths,
        "created_at_min": min(t["created_at"] for t in tasks),
        "created_at_max": max(t["created_at"] for t in tasks),
        "missing_fields": {k: sum(k not in t for t in tasks) for k in tasks[0]},
        "file_groups": {
            k: {"count": len(v), "size_bytes": sum(f["size_bytes"] for f in v)}
            for k, v in sorted(groups.items())
        },
        "total_files": len(inventory["files"]),
        "total_bytes": sum(f["size_bytes"] for f in inventory["files"]),
        "retrieved_at": inventory["retrieved_at"],
    }
    (HERE / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    sources = [
        source,
        ROOT / "data/raw/HARNESS_README.md",
        ROOT / "data/external/wheelhouse/swegemma-0.2.10-py3-none-any.whl",
        ARCHIVE / "pages.json",
        ARCHIVE / "files.json",
    ]
    evidence = {
        "files": [
            {
                "path": str(path.relative_to(ROOT)),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "size_bytes": path.stat().st_size,
            }
            for path in sources
        ],
        "inspected_wheel_sources": [
            "swegemma/graph/embedding_utils.py",
            "swegemma/tools/graph.py",
        ],
        "length_measure": "Python len(str); Unicode character count, not tokenizer tokens",
        "percentile_method": "numpy.percentile default linear interpolation",
    }
    with zipfile.ZipFile(sources[2]) as archive:
        evidence["wheel_source_sha256"] = {
            name: hashlib.sha256(archive.read(name)).hexdigest()
            for name in evidence["inspected_wheel_sources"]
        }
    (HERE / "source_evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for group in ("graphs", "embeddings", "docker", "sandbox", "sample_submission"):
        print(group, json.dumps(groups.get(group, [])[:15], ensure_ascii=False))
    for t in tasks:
        if t["instance_id"] in {"requests_7205", "httpx_3672"}:
            print(json.dumps(t, ensure_ascii=False, indent=2)[:11000])


if __name__ == "__main__":
    main()
