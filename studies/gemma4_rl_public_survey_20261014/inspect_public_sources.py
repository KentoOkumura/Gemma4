"""Read-only Kaggle research; never execute downloaded notebook cells."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from archive_kaggle_discussions import discussion_api, fetch_topic, list_topics

PATTERN = re.compile(r"reinforcement|\bGRPO\b|\bPPO\b|\bRL\b|reward|policy.gradient", re.I)


def source_text(value):
    return "".join(value) if isinstance(value, list) else str(value or "")


def collect_topics():
    rows = [r for r in list_topics("gemma-4-developer-agent", "recent", 20)
            if str(r.get("id", "")).isdigit()]
    (HERE / "topic_listing.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    cache = Path("/tmp/gemma4-rl-topic-json-20261014")
    cache.mkdir(exist_ok=True)
    api = discussion_api()
    records, errors = [], []
    for index, row in enumerate(rows, 1):
        topic_id = int(row["id"])
        path = cache / f"{topic_id}.json"
        try:
            if path.exists():
                snapshot = json.loads(path.read_text())
            else:
                time.sleep(2)
                snapshot = fetch_topic(topic_id, api=api)
                path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2))
            raw = json.dumps(snapshot, ensure_ascii=False)
            matches = []
            for match in PATTERN.finditer(raw):
                matches.append(html.unescape(re.sub(r"<[^>]*>", "", raw[max(0, match.start()-180):match.end()+400])))
            if matches:
                records.append({"id": topic_id, "title": row["title"], "matches": matches})
        except Exception as exc:
            errors.append({"id": topic_id, "error": str(exc)})
            if "429" in str(exc):
                errors.extend({"id": int(r["id"]), "error": "Not attempted after rate limit"}
                              for r in rows[index:])
                break
        if index % 20 == 0:
            print(f"topics_read={index}/{len(rows)} keyword_hits={len(records)}", flush=True)
    result = {"retrieved_at": datetime.now(UTC).isoformat(), "topics_listed": len(rows),
              "topics_read": len(rows)-len(errors), "errors": errors, "matches": records}
    (HERE / "discussion_search.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k not in ("matches", "errors")}, ensure_ascii=False))
    print(f"errors_or_unattempted={len(errors)}")
    print(json.dumps([{k: r[k] for k in ("id", "title")} for r in records], ensure_ascii=False, indent=2))


def search_notebooks():
    results = {}
    for term in ["reinforcement", "GRPO", "PPO", "RL", "reward", "SFT", "LoRA", "training"]:
        proc = subprocess.run([sys.executable, "-m", "kaggle", "kernels", "list", "--competition",
                               "gemma-4-developer-agent", "--search", term, "--page-size", "100", "-v"],
                              capture_output=True, text=True, check=True)
        results[term] = [r for r in csv.DictReader(proc.stdout.splitlines()) if "/" in r.get("ref", "")]
        print(term, [r["ref"] for r in results[term]], flush=True)
    (HERE / "notebook_search.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))


def inspect_notebooks(paths):
    for folder in paths:
        for path in sorted(Path(folder).rglob("*.ipynb")):
            nb = json.loads(path.read_text())
            print(f"\nFILE {path}\nCELLS {len(nb.get('cells', []))}")
            for index, cell in enumerate(nb.get("cells", [])):
                lines = source_text(cell.get("source")).splitlines()
                hits = {i for i, line in enumerate(lines) if PATTERN.search(line)}
                shown = set()
                for hit in sorted(hits):
                    print(f"CELL {index} {cell['cell_type']} execution_count={cell.get('execution_count')} LINE {hit+1}")
                    for line_no in range(max(0, hit-2), min(len(lines), hit+4)):
                        if line_no not in shown:
                            print(f"  {line_no+1}: {lines[line_no][:1000]}")
                            shown.add(line_no)


def pull_notebooks():
    searches = json.loads((HERE / "notebook_search.json").read_text())
    refs = {r["ref"] for term in ["reinforcement", "GRPO", "PPO", "RL", "reward"] for r in searches[term]}
    records = []
    base = ROOT / "docs/notebooks/gemma-4-developer-agent"
    errors = []
    ordered = sorted(refs, key=lambda r: (r != "salvapiol/gemmaforge-agent", r))
    for ref in ordered:
        target = base / ref.replace("/", "__")
        if not (target / "kernel-metadata.json").exists():
            time.sleep(3)
            proc = subprocess.run([sys.executable, "-m", "kaggle", "kernels", "pull", ref,
                                   "-p", str(target), "-m"], capture_output=True, text=True)
            if proc.returncode:
                errors.append({"ref": ref, "error": proc.stderr + proc.stdout})
                print(f"failed: {ref}", flush=True)
                if "429" in proc.stderr + proc.stdout:
                    break
                continue
        metadata = json.loads((target / "kernel-metadata.json").read_text())
        path = target / metadata["code_file"]
        record = {"ref": ref, "url": f"https://www.kaggle.com/code/{ref}",
                  "inspected_at": datetime.now(UTC).isoformat(), "path": str(path.relative_to(ROOT)),
                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        records.append(record)
        print(ref, record["sha256"], flush=True)
    (HERE / "notebook_manifest.json").write_text(json.dumps(records, ensure_ascii=False, indent=2))
    (HERE / "notebook_pull_errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2))


def inventory():
    records = []
    searches = json.loads((HERE / "notebook_search.json").read_text())
    refs = {r["ref"] for term in ["reinforcement", "GRPO", "PPO", "RL", "reward"] for r in searches[term]}
    refs.update(["keykavus/gemma-4-31b-qat-lora-sft-trainer",
                 "denpugovkin/can-gemma-4-fix-an-unseen-repo-31b-qlora-study"])
    for ref in sorted(refs):
        folder = ROOT / "docs/notebooks/gemma-4-developer-agent" / ref.replace("/", "__")
        if not (folder / "kernel-metadata.json").exists():
            continue
        metadata = json.loads((folder / "kernel-metadata.json").read_text())
        path = folder / metadata["code_file"]
        nb = json.loads(path.read_text())
        records.append({"ref": ref, "url": f"https://www.kaggle.com/code/{ref}",
                        "path": str(path.relative_to(ROOT)), "cells": len(nb["cells"]),
                        "code_cells": sum(c["cell_type"] == "code" for c in nb["cells"]),
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    listings = []
    for path in sorted(HERE.glob("gemma4-rl-notebooks-20261014-page*.csv")):
        listings.extend(r for r in csv.DictReader(path.read_text().splitlines()) if "/" in r.get("ref", ""))
    searches = json.loads((HERE / "notebook_search.json").read_text())
    candidates = sorted({r["ref"] for term in ["reinforcement", "GRPO", "PPO", "RL", "reward"] for r in searches[term]})
    result = {"recorded_at": datetime.now(UTC).isoformat(),
              "listed_notebook_refs": len({r['ref'] for r in listings}),
              "rl_keyword_candidates": candidates, "inspected_notebooks": records,
              "limitations": ["Kaggle API returned HTTP 429 during topic collection and notebook pulls.",
                              "The listing and search results are not a complete source-code review.",
                              "The two SFT sources were previously downloaded on 2026-10-14; this survey reread those copies.",
                              "No notebook code was executed and no new RL training run was verified."]}
    (HERE / "coverage.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["topics", "search", "inspect", "pull", "inventory"])
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--pattern")
    args = parser.parse_args()
    if args.pattern:
        PATTERN = re.compile(args.pattern, re.I)
    if args.mode == "topics":
        collect_topics()
    elif args.mode == "search":
        search_notebooks()
    elif args.mode == "pull":
        pull_notebooks()
    elif args.mode == "inventory":
        inventory()
    else:
        inspect_notebooks(args.paths)
