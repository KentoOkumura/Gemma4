"""Audit the V2 training selection against the original exp005 confirmation set."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import yaml
from training_examples import sha

ROOT = Path(__file__).resolve().parent


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def verified_control(parent, config):
    package = parent / config["control"]["package"]
    if sha(package) != config["control"]["package_sha256"]:
        raise ValueError("saved baseline bundle mismatch")
    bundle = json.loads(gzip.decompress(package.read_bytes()))
    manifest = json.loads(bundle["manifest"])
    hashes = json.loads(bundle["checksums"])
    if digest(bundle["manifest"]) != hashes["comparison_manifest.json"]:
        raise ValueError("unverified baseline manifest")
    if (parent / config["control"]["manifest"]).is_file():
        if sha(parent / config["control"]["manifest"]) != digest(bundle["manifest"]):
            raise ValueError("remote baseline contract mismatch")
    ids = manifest["confirm_ids"]
    external = {}
    public = set()
    for filename, raw in bundle["results"].items():
        if digest(raw) != hashes[filename]:
            raise ValueError(f"baseline result changed: {filename}")
        row = json.loads(raw)
        parts = Path(filename).parts
        if (
            len(parts) != 7
            or parts[:3] != ("repeat_01", "base", "tasks")
            or parts[-2:] != ("attempt_001", "result.json")
        ):
            raise ValueError("unexpected control result path")
        if parts[4] == "external":
            issue = row["instance_id"]
            if (
                row["state"] != "completed"
                or issue in external
                or type(row["resolved"]) is not bool
            ):
                raise ValueError(f"invalid external result: {issue}")
            external[issue] = row
        elif parts[4] == "agent" and row["task_id"] not in public:
            public.add(row["task_id"])
        else:
            raise ValueError("unexpected or duplicate control")
    if (
        set(public) != set(manifest["public_ids"])
        or set(ids) != external.keys()
        or len(ids) != config["comparison"]["population"]
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("control coverage mismatch")
    return manifest, external


def words(text):
    return re.findall(r"\w+", text.casefold())


def shingles(text):
    tokens = words(text)
    return set(zip(tokens, tokens[1:], tokens[2:], strict=False))


def comparison_features(task, example, ancestry, prs):
    def canonical(repo):
        info = ancestry.get(repo.casefold(), {})
        return (info.get("source") or repo).casefold()

    def issue_number(issue):
        return re.fullmatch(r".+-(\d+)", issue)[1]

    t_repo = canonical(task["repo"])
    e_repo = canonical(example["source_repo"])
    title = task["problem_statement"].splitlines()[0]
    training_title = next(iter(example["problem"].splitlines()), "")
    a, b = shingles(task["problem_statement"]), shingles(example["problem"])
    path = example["edit_path"].removeprefix("/workspace/").removeprefix("./")
    patch_files = re.findall(r"^\+\+\+ b/(.+)$", task["patch"], re.M)
    additions = {
        line[1:].strip()
        for line in task["patch"].splitlines()
        if line.startswith("+") and not line.startswith("+++")
    }
    shared_lines = sorted(
        {line.strip() for line in example["new_string"].splitlines() if len(line.strip()) >= 20}
        & additions
    )

    def lookup(repo, issue):
        record = prs.get(f"{repo.casefold()}#{issue_number(issue)}") or {}
        return record, record.get("pullRequest") or {}

    t_info, t_pr = lookup(task["repo"], task["instance_id"])
    e_info, e_pr = lookup(example["source_repo"], example["issue"])
    repo_equal = t_repo == e_repo or bool(t_info.get("id") and t_info["id"] == e_info.get("id"))
    merge = (t_pr.get("mergeCommit") or {}).get("oid")
    e_merge = (e_pr.get("mergeCommit") or {}).get("oid")
    return dict(
        training_id=example["issue"],
        split=example["split"],
        source_repo=e_repo,
        same_repository=repo_equal,
        same_pr=bool(t_pr.get("id") and t_pr["id"] == e_pr.get("id"))
        or (repo_equal and issue_number(task["instance_id"]) == issue_number(example["issue"])),
        same_merge=bool(merge and merge == e_merge),
        merge_sha=merge,
        training_merge_sha=e_merge,
        same_base=task["base_commit"] == example["base_commit"],
        same_problem=words(task["problem_statement"]) == words(example["problem"]),
        same_title=words(title) == words(training_title),
        same_file=path in patch_files,
        statement_jaccard=round(len(a & b) / max(1, len(a | b)), 4),
        shared_added_lines=shared_lines,
        training_title=training_title,
    )


def audit(selection, config):
    parent = ROOT.parent / config["lineage"]["parent"]
    contract, control = verified_control(parent, config)
    source = parent / "artifacts/external_inputs"
    for name in ("tasks.jsonl", "ancestry.json"):
        if sha(source / name) != contract["external_inputs"]["files"][name]:
            raise ValueError(f"confirmation source changed: {name}")
    ancestry = json.loads((source / "ancestry.json").read_text())
    ids = contract["confirm_ids"]
    prs = json.loads((ROOT / "artifacts/pr_sources.json").read_text())
    tasks = {}
    for line in (source / "tasks.jsonl").open():
        row = json.loads(line)
        if row["instance_id"] in ids:
            if row["instance_id"] in tasks:
                raise ValueError("duplicate confirmation task")
            tasks[row["instance_id"]] = row
    if set(tasks) != set(ids):
        raise ValueError("missing confirmation task")
    examples = selection["examples"]
    positions = {(ex["split"], ex["position"]) for ex in examples}
    policy = config["selection"]
    expected = {
        (name, i)
        for name, count in (("train", policy["train_examples"]), ("held_out", policy["held_out"]))
        for i in range(1, count + 1)
    }
    if (
        positions != expected
        or len(examples) != len(positions)
        or any(selection["counts"][k] != policy[k] for k in selection["counts"])
    ):
        raise ValueError("incomplete V2 exposure provenance")
    details, comparison = [], []
    for issue in ids:
        row = tasks[issue]
        features = [comparison_features(row, ex, ancestry, prs) for ex in examples]
        shared = [f for f in features if f["same_repository"]]
        direct = [f for f in features if f["same_pr"] or f["same_merge"] or f["same_problem"]]
        candidates = [
            f
            for f in features
            if f["same_repository"]
            or f["same_base"]
            or f["same_title"]
            or f["shared_added_lines"]
            or f["statement_jaccard"] >= 0.12
        ]
        notes = sorted({(f["training_id"], f["split"]) for f in direct})
        details.append(
            dict(
                instance_id=issue,
                title=row["problem_statement"].splitlines()[0],
                repo=row["repo"],
                base_commit=row["base_commit"],
                snapshot_sha256=row["snapshot_sha256"],
                patch_sha256=digest(row["patch"]),
                problem_sha256=digest(row["problem_statement"]),
                pr=f"https://github.com/{row['repo']}/pull/{issue.rsplit('-', 1)[1]}",
                candidate_pairs=candidates,
                closest=max(features, key=lambda f: f["statement_jaccard"]),
                same_repository_tasks=sorted({f["training_id"] for f in shared}),
                exact_matches=notes,
            )
        )
        comparison.append(
            {
                "instance_id": issue,
                "repo": row["repo"],
                "known_provenance": all(
                    ex["source_repo"] and ex["base_commit"] and ex["problem"].strip()
                    for ex in examples
                ),
                "matched": notes,
                "review_ids": sorted({f["training_id"] for f in candidates}),
            }
        )
    return details, comparison, control


def finalize(rows, reviews):
    result = []
    for r in rows:
        issue = r["instance_id"]
        if r["matched"]:
            status = "重複あり"
            reason = "元PRまたは問題文が一致 " + ", ".join(f"{i} ({s})" for i, s in r["matched"])
        elif not r["known_provenance"]:
            status, reason = "判定不能", "元課題の出典が欠けている"
        elif issue in reviews:
            review = reviews[issue]
            if (
                review["reviewed_ids"] != r["review_ids"]
                or review["status"] not in {"重複あり", "重複なし", "判定不能"}
                or not review["reason"]
            ):
                raise ValueError(f"review mismatch: {issue}")
            status, reason = review["status"], review["reason"]
        elif r["review_ids"]:
            raise ValueError(f"unreviewed possible matches: {issue}")
        else:
            status, reason = (
                "重複なし",
                "出典とリポジトリの別名を照合。共通PR、同一問題文、修正内容が近い候補なし",
            )
        result.append(dict(instance_id=issue, repo=r["repo"], classification=status, reason=reason))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("selection", type=Path)
    parser.add_argument("--finalize", action="store_true")
    args = parser.parse_args()
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    selection = json.loads(args.selection.read_text())
    details, rows, control = audit(selection, cfg)
    out = ROOT / "artifacts"
    write_json(out / "overlap_candidates.json", details)
    if not args.finalize:
        return
    review = ROOT / "assets/overlap_review.json"
    decisions = finalize(rows, json.loads(review.read_text()) if review.exists() else {})
    prs = json.loads((out / "pr_sources.json").read_text())
    provenance = []
    for ex in selection["examples"]:
        ref = prs[f"{ex['source_repo'].casefold()}#{ex['issue'].rsplit('-', 1)[1]}"]
        pr = ref["pullRequest"]
        provenance.append(
            {
                **{
                    k: ex[k]
                    for k in (
                        "split",
                        "position",
                        "trajectory_id",
                        "file",
                        "line",
                        "step",
                        "issue",
                        "source_repo",
                        "base_commit",
                        "source",
                        "revision",
                        "source_row_sha256",
                        "edit_path",
                    )
                },
                "pr": pr["url"],
                "merge_commit": pr["mergeCommit"]["oid"],
                "pr_title": pr["title"],
                "statement_sha256": digest(ex["problem"]),
                "new_string_sha256": digest(ex["new_string"]),
            }
        )
    with (out / "training_provenance.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=provenance[0])
        writer.writeheader()
        writer.writerows(provenance)
    for row, detail in zip(decisions, details, strict=True):
        issue = row["instance_id"]
        assert issue == detail["instance_id"]
        ref = prs[f"{row['repo'].casefold()}#{issue.rsplit('-', 1)[1]}"]
        row.update(
            pr=ref["pullRequest"]["url"],
            merge_commit=ref["pullRequest"]["mergeCommit"]["oid"],
            base_commit=detail["base_commit"],
            snapshot_sha256=detail["snapshot_sha256"],
            title=detail["title"],
            patch_sha256=detail["patch_sha256"],
            statement_sha256=detail["problem_sha256"],
            same_repo_count=len(detail["same_repository_tasks"]),
            same_pr_or_fix_count=len(detail["exact_matches"]),
            closest_training_id=detail["closest"]["training_id"],
            closest_statement_jaccard=detail["closest"]["statement_jaccard"],
        )
    with (out / "overlap_audit.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(decisions[0]))
        writer.writeheader()
        writer.writerows(decisions)
    ids = [r["instance_id"] for r in decisions if r["classification"] == "重複なし"]
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    write_json(assets / "eligible_ids.json", ids)
    print(
        Counter(r["classification"] for r in decisions),
        len(ids),
        sum(control[i]["resolved"] for i in ids),
    )


if __name__ == "__main__":
    main()
