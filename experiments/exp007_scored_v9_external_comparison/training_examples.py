"""Reconstruct the fixed lora-step-2 V2 split and retain the source of each edit."""

from __future__ import annotations

import csv
import hashlib
import itertools
import json
import random
import re
from collections import Counter
from pathlib import Path

FILES = ["lora_native_resolved.jsonl", "lora_external_A.jsonl"] + [
    f"lora_external_B.part{i:03d}.jsonl" for i in range(4)
]
EDIT_CALL = re.compile(r"<\|tool_call>call:edit_file\{")
PATH = re.compile(r'filepath:<\|"\|>(.*?)<\|"\|>')
NOT_SOURCE = re.compile(
    r"(^|/)(tests?|testing)/|(^|/)test_[^/]*$|_test\.py$|^/?tmp/|conftest\.py$|"
    r"(^|/)(repro|reproduce|verify|debug|check|scratch|demo)[^/]*$"
)
NEW_STRING = re.compile(r'new_string:<\|"\|>(.*?)<\|"\|>', re.S)


def sha(path):
    with Path(path).open("rb") as reader:
        return hashlib.file_digest(reader, "sha256").hexdigest()


def checked(directory, name, expected):
    path = directory / name
    if not path.is_file():
        path = directory / (name + ".download")
    if sha(path) != expected:
        raise ValueError(f"source digest mismatch: {name}")
    return path


def statement(prefix):
    turns = re.findall(r"<\|turn>user\n(.*?)(?:<turn\|>|$)", prefix, re.S)
    for turn in turns:
        if "Problem Statement:" in turn:
            return re.split(
                r"\n(?:## Task Budget|## Workspace Layout|Work strictly under)",
                turn.split("Problem Statement:", 1)[1],
                maxsplit=1,
            )[0].strip()
    # Preserve the original user message for review when a trajectory uses
    # another prompt format. The audit must be able to trace the actual issue.
    return turns[0].strip() if turns else ""


def reconstruct(config, directory, tokenizer_path):
    from tokenizers import Tokenizer

    policy = config["selection"]
    manifest = json.loads(
        checked(
            directory, "lora_manifest.json", config["reference"]["training_manifest_sha256"]
        ).read_text()
    )["files"]
    files = {
        name: checked(directory, name, manifest[name]["sha256"])
        for name in [*FILES, "lora_index.csv", "lora_sources_native.json"]
    }
    if sha(tokenizer_path) != policy["tokenizer_sha256"]:
        raise ValueError("training tokenizer mismatch")
    tok = Tokenizer.from_file(str(tokenizer_path))
    tool_id = tok.token_to_id("<|tool_call>")
    native_tasks = {
        r["task_id"]: r for r in json.loads(files["lora_sources_native.json"].read_text())["tasks"]
    }
    with files["lora_index.csv"].open(newline="") as f:
        index = {(r["file"], int(r["line"])): r for r in csv.DictReader(f)}
    examples = []
    skipped = Counter()
    for name in FILES:
        with files[name].open() as f:
            for lineno, line in enumerate(f, 1):
                record = json.loads(line)
                entry = index[name, lineno]
                repo = record.get("repository") or record.get("repo") or ""
                native = name == FILES[0]
                issue = record["task_id"] if native else record["instance"]
                if (record["id"], issue, repo.casefold()) != (
                    entry["id"],
                    entry["issue"],
                    entry["repository"].casefold(),
                ):
                    raise ValueError(f"provenance index mismatch: {name}:{lineno}")
                source = native_tasks[issue] if native else record
                if native and source["source_row_sha256"] != record["source_row_sha256"]:
                    raise ValueError(f"native source row mismatch: {issue}")
                for step, ex in enumerate(record["sft_examples"], 1):
                    text = ex["completion"]
                    path = PATH.search(text)
                    if (
                        text.count("<|tool_call>") != 1
                        or not EDIT_CALL.search(text)
                        or not path
                        or NOT_SOURCE.search(path[1])
                    ):
                        skipped["not an edit of a source file"] += 1
                        continue
                    target = ex.get("completion_token_ids")
                    if (
                        not target
                        or tool_id not in target
                        or ex.get("context_tokens", 0) > policy["max_context"]
                        or len(target) > policy["max_target"]
                    ):
                        skipped["too long"] += 1
                        continue
                    prompt_len = len(
                        ex.get("prompt_token_ids")
                        or tok.encode(ex["prefix"], add_special_tokens=False).ids
                    )
                    added = NEW_STRING.search(text)
                    examples.append(
                        dict(
                            file=name,
                            line=lineno,
                            step=step,
                            trajectory_id=record["id"],
                            issue=issue,
                            repo=repo,
                            native=native,
                            source_repo=source.get("source_repository", repo),
                            base_commit=source["base_commit"],
                            source=source.get("source_dataset") or source.get("source"),
                            revision=source["source_revision"],
                            source_row_sha256=record["source_row_sha256"],
                            problem=statement(ex["prefix"]),
                            edit_path=path[1],
                            new_string=added[1] if added else "",
                            tokens=prompt_len + len(target),
                            supervised_tokens=len(target) - target.index(tool_id),
                        )
                    )
    rng = random.Random(policy["seed"])
    rng.shuffle(examples)
    repos = sorted({e["repo"] for e in examples})
    rng.shuffle(repos)
    held, held_repos = [], set()
    for repo in repos:
        if len(held) >= policy["held_out"]:
            break
        held_repos.add(repo)
        held.extend(e for e in examples if e["repo"] == repo)
    held = held[: policy["held_out"]]
    pool = [e for e in examples if e["repo"] not in held_repos]
    train = [
        e
        for pair in itertools.zip_longest(
            [e for e in pool if e["native"]], [e for e in pool if not e["native"]]
        )
        for e in pair
        if e is not None
    ]
    counts = dict(
        train_examples=len(train),
        train_native=sum(e["native"] for e in train),
        train_external=sum(not e["native"] for e in train),
        held_out=len(held),
        train_tokens=sum(e["tokens"] for e in train),
        supervised_tokens=sum(e["supervised_tokens"] for e in train),
    )
    if any(counts[k] != policy[k] for k in counts) or dict(skipped) != policy["skipped"]:
        raise ValueError(f"split does not reproduce the V2 output: {counts} {skipped}")
    return {
        "counts": counts,
        "skipped": dict(skipped),
        "file_sha256": {k: manifest[k]["sha256"] for k in files},
        "examples": [
            dict(e, split=split, position=i)
            for split, rows in (("train", train), ("held_out", held))
            for i, e in enumerate(rows, 1)
        ],
    }
