"""Summarize public repair examples for retrieval design without exporting code."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path


def hunk_lines(patch: str) -> Iterator[str]:
    """Use hunk counts so plain unified diffs do not leak file headers into code."""
    old_remaining = new_remaining = 0
    for line in patch.splitlines():
        match = re.match(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", line)
        if match:
            assert old_remaining == new_remaining == 0, "Incomplete preceding hunk"
            old_remaining = int(match.group(1) or "1")
            new_remaining = int(match.group(2) or "1")
        elif old_remaining or new_remaining:
            if line.startswith("\\"):
                continue
            assert line.startswith((" ", "-", "+")), "Invalid hunk line"
            old_remaining -= int(line.startswith((" ", "-")))
            new_remaining -= int(line.startswith((" ", "+")))
            assert min(old_remaining, new_remaining) >= 0, "Invalid hunk counts"
            yield line
    assert old_remaining == new_remaining == 0, "Incomplete final hunk"


def old_code(patch: str) -> str:
    """Keep only old-side/context lines of unified diff hunks."""
    return "\n".join(line[1:] for line in hunk_lines(patch) if line.startswith((" ", "-")))


def normalized_words(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold()))


def edit_lines(patch: str) -> str:
    return "\n".join(line[1:] for line in hunk_lines(patch) if line.startswith(("+", "-")))


def shingles(value: str) -> set[tuple[str, ...]]:
    words = normalized_words(value).split()
    if len(words) < 20:
        return set()
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def describe(values: list[int]) -> dict[str, int]:
    ordered = sorted(values)
    return {
        "min": ordered[0],
        "median": ordered[len(ordered) // 2],
        "p90": ordered[(len(ordered) - 1) * 90 // 100],
        "max": ordered[-1],
        "total": sum(values),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show-examples", action="store_true")
    args = parser.parse_args()
    source = Path("data/raw/tasks.jsonl")
    raw = source.read_bytes()
    tasks = [json.loads(line) for line in raw.splitlines() if line.strip()]
    repos = Counter(task["repo"] for task in tasks)
    fields = ("problem_statement", "hints_text", "patch", "test_patch")
    sizes = {field: [len(task[field] or "") for task in tasks] for field in fields}
    sizes["old_code_hunks"] = [len(old_code(task["patch"])) for task in tasks]
    duplicates = {}
    for field in ("problem_statement", "patch", "test_patch"):
        groups: dict[str, list[dict]] = {}
        for task in tasks:
            normalized = normalized_words(task[field] or "")
            if normalized:
                groups.setdefault(normalized, []).append(task)
        duplicates[field] = [
            [task["instance_id"] for task in group]
            for group in groups.values()
            if len({task["repo"] for task in group}) > 1
        ]
    near_duplicates = []
    representations = {
        "problem_statement": [task["problem_statement"] for task in tasks],
        "old_code_hunks": [old_code(task["patch"]) for task in tasks],
        "patch_edits": [edit_lines(task["patch"]) for task in tasks],
    }
    for field, values in representations.items():
        sets = [shingles(value) for value in values]
        for i, left in enumerate(tasks):
            for j in range(i + 1, len(tasks)):
                right = tasks[j]
                if left["repo"] == right["repo"] or not sets[i] or not sets[j]:
                    continue
                score = len(sets[i] & sets[j]) / len(sets[i] | sets[j])
                if score >= 0.8:
                    near_duplicates.append(
                        {
                            "field": field,
                            "left": left["instance_id"],
                            "right": right["instance_id"],
                            "jaccard": score,
                        }
                    )
    output = {
        "source": str(source),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "task_count": len(tasks),
        "fields": sorted(tasks[0]),
        "repo_counts": dict(sorted(repos.items())),
        "reference_counts_before_duplicate_filter": {
            repo: len(tasks) - count for repo, count in sorted(repos.items())
        },
        "character_counts": {field: describe(values) for field, values in sizes.items()},
        "empty_counts": {
            field: sum(value == 0 for value in values) for field, values in sizes.items()
        },
        "cross_repo_normalized_duplicates": duplicates,
        "cross_repo_near_duplicates": near_duplicates,
        "near_duplicate_rule": "5-word shingles, >=20 words, Jaccard >=0.8",
        "case_text_chars_excluding_hints_and_headers": describe(
            [
                len(task["problem_statement"])
                + len(old_code(task["patch"]))
                + len(task["patch"])
                + len(task["test_patch"])
                for task in tasks
            ]
        ),
        "scope": "Input lengths and text duplicate checks; no retrieval or agent evaluation.",
    }
    destination = Path(__file__).with_name("input_summary.json")
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if args.show_examples:
        for repo in sorted(repos):
            task = next(task for task in tasks if task["repo"] == repo)
            print(
                json.dumps(
                    {
                        "instance_id": task["instance_id"],
                        "problem_statement": task["problem_statement"][:1200],
                        "old_code_hunks": old_code(task["patch"])[:800],
                        "patch": task["patch"][:1400],
                        "test_patch": task["test_patch"][:800],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        print(
            "Empty old-code cases:",
            [task["instance_id"] for task in tasks if not old_code(task["patch"])],
        )


if __name__ == "__main__":
    main()
