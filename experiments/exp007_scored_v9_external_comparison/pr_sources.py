"""Read canonical PR identities and merge commits for the overlap audit."""

import argparse
import json
import re
import subprocess
from pathlib import Path

import yaml
from audit import verified_control

ROOT = Path(__file__).resolve().parent


def fetch(rows):
    parts = []
    for i, (repo, number) in enumerate(rows):
        owner, name = repo.split("/")
        parts.append(
            f"r{i}:repository(owner:{json.dumps(owner)},name:{json.dumps(name)})"
            + "{id nameWithOwner parent{id nameWithOwner} "
            + f"pullRequest(number:{int(number)})"
            + "{id number title url merged mergeCommit{oid} headRefOid}}"
        )
    query = "query {" + " ".join(parts) + "}"
    result = subprocess.run(
        ["gh", "api", "graphql", "-f", "query=" + query], capture_output=True, text=True, timeout=90
    )
    try:
        data = json.loads(result.stdout)["data"]
    except (KeyError, ValueError):
        raise RuntimeError(
            f"GitHub PR metadata unavailable (gh exit {result.returncode})"
        ) from None
    return {f"{repo.casefold()}#{number}": data[f"r{i}"] for i, (repo, number) in enumerate(rows)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--selection", type=Path)
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "config.yaml").read_text())
    _, ctrl = verified_control(ROOT.parent / config["lineage"]["parent"], config)
    issues = {(row["repo"], key) for key, row in ctrl.items()}
    if args.selection:
        issues.update(
            (ex["source_repo"], ex["issue"])
            for ex in json.loads(args.selection.read_text())["examples"]
        )
    pairs = sorted(
        {(repo.casefold(), int(re.fullmatch(r".+-(\d+)", issue)[1])) for repo, issue in issues}
    )
    out = ROOT / "artifacts/pr_sources.json"
    saved = json.loads(out.read_text()) if out.exists() else {}
    pending = [pair for pair in pairs if not saved.get(f"{pair[0]}#{pair[1]}")]
    for i in range(0, len(pending), 18):
        saved.update(fetch(pending[i : i + 18]))
        out.write_text(json.dumps(saved, indent=2) + "\n")
    print(
        "PR references",
        len(pairs),
        "available",
        sum(bool(row and row["pullRequest"]) for row in saved.values()),
    )


if __name__ == "__main__":
    main()
