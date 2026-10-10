"""Inspect the real graph/embedding pair used in the host-data guide."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
STEM = "requests_1b40fdd004bfc8ba5301bcf8a6908264e9b6b877"
QUERY = "requests.utils.get_netrc_auth"


def main() -> None:
    graph = json.loads((ROOT / f"data/raw/graphs/{STEM}.json").read_text())
    with np.load(ROOT / f"data/raw/embeddings/{STEM}.npz", allow_pickle=False) as z:
        vectors = {k: z[k] for k in z.files}
    nodes = {n["id"]: n for n in graph["nodes"]}
    edges = graph["edges"]
    adjacent = [e for e in edges if QUERY in (e["source"], e["target"])]
    selected_ids = {QUERY} | {e["source"] for e in adjacent} | {e["target"] for e in adjacent}
    induced_edges = [
        e for e in edges if e["source"] in selected_ids and e["target"] in selected_ids
    ]
    vector = vectors[QUERY]
    ranked = []
    for name, v in vectors.items():
        denom = float(np.linalg.norm(vector) * np.linalg.norm(v))
        if name != QUERY and denom > 0:
            ranked.append({"node": name, "cosine_similarity": float(vector @ v / denom)})
    ranked.sort(key=lambda x: (-x["cosine_similarity"], x["node"]))
    summary = {
        "stem": STEM,
        "task": "requests_7205",
        "query": QUERY,
        "directed": graph["directed"],
        "multigraph": graph["multigraph"],
        "node_count": len(nodes),
        "edge_count": len(edges),
        "edge_types": dict(Counter(e["type"] for e in edges)),
        "embedding_count": len(vectors),
        "embedding_shapes": dict(Counter(str(v.shape) for v in vectors.values())),
        "embedding_dtypes": dict(Counter(str(v.dtype) for v in vectors.values())),
        "nodes_without_embeddings": len(nodes.keys() - vectors.keys()),
        "embeddings_without_nodes": len(vectors.keys() - nodes.keys()),
        "nonfinite_vectors": sum(not np.isfinite(v).all() for v in vectors.values()),
        "zero_norm_vectors": sum(float(np.linalg.norm(v)) == 0 for v in vectors.values()),
        "adjacent_edges": adjacent,
        "induced_edges": induced_edges,
        "nearest_8": ranked[:8],
        "query_text": nodes[QUERY]["text"],
    }
    (HERE / "graph_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    inventory = json.loads(
        (ROOT / "docs/official/archive/host-data-20261010/files.json").read_text()
    )
    filenames = {f["name"] for f in inventory["files"]}
    tasks = [json.loads(line) for line in (ROOT / "data/raw/tasks.jsonl").read_text().splitlines()]
    for t in tasks:
        stem = f"{t['repo'].split('/')[-1]}_{t['base_commit']}"
        assert f"snapshots/{t['instance_id']}.tgz" in filenames
        assert f"graphs/{stem}.json" in filenames
        assert f"embeddings/{stem}.npz" in filenames
    print("All 129 tasks resolve to snapshot + commit-named graph + embedding inventory entries.")


if __name__ == "__main__":
    main()
