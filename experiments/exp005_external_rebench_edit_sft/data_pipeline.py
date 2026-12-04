"""SWE-rebench split and replay contracts; heavy libraries are loaded at use time."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def resume_issue(directory, contract, inherited_contract=None):
    directory = Path(directory)
    receipt = directory / "issue_checkpoint.json"
    if not receipt.exists():
        return None
    checkpoint = json.loads(receipt.read_text())
    expected = contract
    if inherited_contract is not None:
        if any(contract[key] != inherited_contract[key] for key in ("task", "input")):
            raise ValueError("issue_resume_inherited_identity_mismatch")
        expected = inherited_contract
    if checkpoint["contract"] != expected:
        raise ValueError("issue_resume_contract_mismatch")
    for name, expected in checkpoint["files"].items():
        if file_sha(safe_path(directory, name)) != expected:
            raise ValueError("issue_resume_content_mismatch")
    audit = json.loads((directory / "audit.json").read_text())
    examples = json.loads((directory / "examples.json").read_text())
    if examples and not audit.get("environment_verified"):
        raise ValueError("failed_issue_has_teacher_examples")
    return audit, examples


def seal_issue(directory, contract, audit, examples):
    directory = Path(directory)
    save_json(directory / "audit.json", audit)
    save_json(directory / "examples.json", examples)
    files = {
        str(path.relative_to(directory)): file_sha(path)
        for path in directory.rglob("*")
        if path.is_file()
        and path.name != "issue_checkpoint.json"
        and "workspace" not in path.relative_to(directory).parts
    }
    save_json(directory / "issue_checkpoint.json", {"contract": contract, "files": files})


def safe_path(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or ".git" in relative.parts:
        raise ValueError(f"Unsafe source path: {name}")
    result = (Path(root) / name).resolve()
    if not result.is_relative_to(Path(root).resolve()):
        raise ValueError(f"Source path escapes workspace: {name}")
    return result


def is_test(name):
    path = PurePosixPath(name)
    return any(part in {"test", "tests", "__tests__"} for part in path.parts) or (
        path.name.startswith("test_") or path.name.endswith("_test.py")
    )


def patch_sections(patch):
    """Reject unsupported operations before parsing unified hunks."""
    if not patch.strip():
        raise ValueError("empty_patch")
    sections = []
    for block in re.split(r"(?=^diff --git )", patch, flags=re.MULTILINE):
        if not block.strip():
            continue
        if any(
            flag in block
            for flag in (
                "GIT binary patch",
                "Binary files ",
                "rename from ",
                "deleted file mode",
                "old mode ",
                "new mode ",
                "new file mode 120000",
                "new file mode 160000",
            )
        ):
            raise ValueError("unsupported_patch_operation")
        match = re.search(r"^\+\+\+ b/(.+)$", block, re.MULTILINE)
        if not match:
            raise ValueError("unsupported_patch_path")
        name = match.group(1)
        safe_path(Path.cwd(), name)
        if is_test(name):
            raise ValueError("source_patch_changes_tests")
        hunks = []
        for part in re.split(r"(?=^@@ )", block, flags=re.MULTILINE)[1:]:
            lines = part.splitlines(keepends=True)
            header = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", lines[0])
            if not header:
                raise ValueError("invalid_hunk")
            old, new = [], []
            for position, line in enumerate(lines[1:], 1):
                if line.startswith("\\ No newline"):
                    if old and lines[position - 1].startswith(("-", " ")):
                        old[-1] = old[-1].removesuffix("\n")
                    if new and lines[position - 1].startswith(("+", " ")):
                        new[-1] = new[-1].removesuffix("\n")
                elif line.startswith(" "):
                    old.append(line[1:])
                    new.append(line[1:])
                elif line.startswith("-"):
                    old.append(line[1:])
                elif line.startswith("+"):
                    new.append(line[1:])
                elif line.strip():
                    raise ValueError("invalid_hunk_line")
            old_count = int(header.group(2) or 1)
            new_count = int(header.group(4) or 1)
            if len(old) != old_count or len(new) != new_count:
                raise ValueError("hunk_line_count_mismatch")
            start = int(header.group(1)) - (1 if old_count else 0)
            hunks.append({"start": start, "old": "".join(old), "new": "".join(new)})
        if not hunks:
            raise ValueError("missing_hunks")
        sections.append({"path": name, "new_file": "--- /dev/null" in block, "hunks": hunks})
    if not sections or len({item["path"] for item in sections}) != len(sections):
        raise ValueError("invalid_patch_sections")
    return sorted(sections, key=lambda item: item["path"])


def changed_tokens(patch):
    lines = [
        line
        for line in patch.splitlines()
        if line[:1] in {"+", "-"} and not line.startswith(("+++", "---"))
    ]
    return re.findall(r"\w+|[^\w\s]", "\n".join(lines))


def shingles(tokens, size):
    return {tuple(tokens[i : i + size]) for i in range(len(tokens) - size + 1)}


def identity_keys(row, canonical_repo=None):
    keys = {
        (name, str(row[name]).strip().lower())
        for name in ("issue_url", "pr_url", "commit_url", "merge_commit_sha", "commit_sha")
        if row.get(name)
    }
    # Dataset instance IDs preserve the original PR number. Scope it to repo.
    keys.add(("instance", row["instance_id"].lower()))
    issue = re.search(r"[-_](\d+)$", row["instance_id"])
    if issue and canonical_repo:
        keys.add(("source_issue", canonical_repo.lower(), issue.group(1)))
    metadata = row.get("meta") or {}
    for name in ("issue_url", "pr_url", "commit_url", "merge_commit_sha", "commit_sha"):
        if metadata.get(name):
            keys.add((name, str(metadata[name]).strip().lower()))
    for url in re.findall(
        r"https://github.com/[^\s)<>]+/(?:issues|pull|commit)/[\w-]+", row.get("origin_urls", "")
    ):
        keys.add(("url", url.lower().rstrip("/")))
    return keys


def split_tasks(rows, public_rows, ancestry, policy):
    """Group BEFORE filtering or teacher expansion; retain exclusion evidence."""
    all_rows = [(False, row) for row in rows] + [(True, row) for row in public_rows]
    parent = {}

    def find(repo):
        parent.setdefault(repo, repo)
        if parent[repo] != repo:
            parent[repo] = find(parent[repo])
        return parent[repo]

    def union(a, b):
        left, right = sorted((find(a), find(b)))
        parent[right] = left

    unavailable_repos = set()
    for _, row in all_rows:
        repo = row["repo"].lower()
        if repo not in ancestry or (
            not ancestry[repo].get("verified") and not ancestry[repo].get("unavailable_reason")
        ):
            raise ValueError(f"Fork ancestry not verified: {repo}")
        if not ancestry[repo].get("verified"):
            unavailable_repos.add(repo)
        union(repo, ancestry[repo]["source"].lower())
    # Exact source identities join fork/repo groups even if the row is later ineligible.
    identity_owner, token_sets, base_sets = {}, [], []
    duplicate_of = {}
    candidate_index = defaultdict(set)
    uncertain, long_rows = set(), set()
    for index, (_, row) in enumerate(all_rows):
        keys = identity_keys(row, ancestry[row["repo"].lower()]["source"])
        tokens = changed_tokens(row.get("patch", ""))
        paths = tuple(re.findall(r"^\+\+\+ (.+)$", row.get("patch", ""), re.MULTILINE))
        exact = (paths, tuple(tokens))
        if exact:
            scope = (
                ancestry[row["repo"].lower()]["source"].lower()
                if len(tokens) < policy["near_min_tokens"]
                else "all_repos"
            )
            if tokens:
                keys.add(("patch", scope, digest(exact)))
        for key in keys:
            if key in identity_owner:
                other = identity_owner[key]
                union(row["repo"].lower(), all_rows[other][1]["repo"].lower())
                duplicate_of.setdefault(index, other)
            else:
                identity_owner[key] = index
        is_long = len(tokens) >= policy["near_min_tokens"]
        token_set = shingles(tokens, policy["ngram_size"]) if is_long else set()
        base = set(row.get("base_code_fingerprints", []))
        unavailable = row["repo"].lower() in unavailable_repos
        if is_long:
            possible = set().union(*(candidate_index[value] for value in base))
            possible |= long_rows if unavailable else uncertain
            for other in sorted(possible):
                other_set = token_sets[other]
                score = len(token_set & other_set) / max(1, len(token_set | other_set))
                if score >= policy["near_jaccard"] and (
                    base & base_sets[other] or unavailable or other in uncertain
                ):
                    union(row["repo"].lower(), all_rows[other][1]["repo"].lower())
                    duplicate_of.setdefault(index, other)
            for value in base:
                candidate_index[value].add(index)
            long_rows.add(index)
            if unavailable:
                uncertain.add(index)
        token_sets.append(token_set)
        base_sets.append(base)
    public_groups = {find(row["repo"].lower()) for public, row in all_rows if public}
    unavailable_groups = {find(repo) for repo in unavailable_repos}
    members = defaultdict(set)
    for repo in parent:
        members[find(repo)].add(repo)
    groups = sorted(
        set(members) - public_groups - unavailable_groups,
        key=lambda group: hashlib.sha256(
            (policy["split_prefix"] + ":".join(sorted(members[group]))).encode()
        ).hexdigest(),
    )
    first, second = math.floor(len(groups) * 0.8), math.floor(len(groups) * 0.9)
    group_split = {
        group: "train" if i < first else "dev" if i < second else "confirm"
        for i, group in enumerate(groups)
    }
    accepted, rejected = [], []
    for index, row in enumerate(rows):
        group = find(row["repo"].lower())
        reason = None
        if group in public_groups:
            reason = "public_repository_or_connected_duplicate"
        elif group in unavailable_groups:
            reason = "unverified_repository_metadata_or_connected_duplicate"
        elif row.get("language") != "python":
            reason = "not_python"
        elif row.get("license") not in policy["licenses"]:
            reason = "unsupported_or_unknown_license"
        elif not all(
            row.get(key)
            for key in ("base_commit", "problem_statement", "patch", "test_patch", "install_config")
        ):
            reason = "missing_required_field"
        elif index in duplicate_of:
            reason = "duplicate_issue_or_patch"
        if reason:
            rejected.append(
                {
                    "instance_id": row["instance_id"],
                    "repo": row["repo"],
                    "reason": reason,
                    "duplicate_of": duplicate_of.get(index),
                }
            )
        else:
            accepted.append(
                {**row, "group_repos": sorted(members[group]), "split": group_split[group]}
            )
    return {
        "tasks": accepted,
        "excluded": rejected,
        "group_splits": [{"repos": sorted(members[g]), "split": group_split[g]} for g in groups],
        "counts": dict(Counter(row["split"] for row in accepted)),
    }


def plan_edits(root, patch):
    """Use reverse-order hunks and widen context until old_string is unique."""
    operations, expected = [], {}
    for section in patch_sections(patch):
        path = section["path"]
        file = safe_path(root, path)
        if section["new_file"]:
            if file.exists() or len(section["hunks"]) != 1:
                raise ValueError("invalid_new_file")
            text = section["hunks"][0]["new"]
            operations.append(
                {
                    "name": "write_file",
                    "arguments": {"filepath": path, "content": text},
                    "start": 0,
                    "end": 0,
                }
            )
            expected[path] = text
            continue
        text = file.read_bytes().decode("utf-8")
        for hunk in sorted(section["hunks"], key=lambda h: h["start"], reverse=True):
            lines = text.splitlines(keepends=True)
            start, old = hunk["start"], hunk["old"]
            length = len(old.splitlines(keepends=True))
            if "".join(lines[start : start + length]) != old:
                raise ValueError("base_hunk_mismatch")
            left, right = start, start + length
            while not old or text.count(old) != 1:
                if left == 0 and right == len(lines):
                    raise ValueError("nonunique_or_empty_edit")
                left, right = max(0, left - 1), min(len(lines), right + 1)
                old = "".join(lines[left:right])
            new = "".join(lines[left:start]) + hunk["new"] + "".join(lines[start + length : right])
            operations.append(
                {
                    "name": "edit_file",
                    "arguments": {
                        "filepath": path,
                        "old_string": old,
                        "new_string": new,
                        "allow_multiple": False,
                    },
                    "start": left,
                    "end": right,
                }
            )
            text = text.replace(old, new, 1)
        expected[path] = text
    return operations, expected


def call_message(name, arguments, index):
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": f"call_{index}",
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    }


def response_message(name, response, index):
    return {
        "role": "tool",
        "name": name,
        "tool_call_id": f"call_{index}",
        "content": json.dumps(response, ensure_ascii=False),
    }


def render_current_edit(tokenizer, messages, tools):
    """Locate a single final edit structurally, even within a continued model turn."""
    if not messages:
        raise ValueError("missing_current_edit_message")
    target = messages[-1]
    calls = target.get("tool_calls", [])
    if (
        target.get("role") != "assistant"
        or len(calls) != 1
        or any(
            target.get(k) for k in ("content", "reasoning", "reasoning_content", "tool_responses")
        )
    ):
        raise ValueError("expected_one_current_edit_without_text_or_reasoning")
    function = calls[0].get("function", {})
    if function.get("name") not in {"edit_file", "write_file"} or not isinstance(
        function.get("arguments"), dict
    ):
        raise ValueError("expected_current_edit_function")
    options = dict(tools=tools, tokenize=False, add_generation_prompt=False, enable_thinking=True)
    rendered = tokenizer.apply_chat_template(messages, **options)
    # An empty final assistant has the same context/header as the target, followed
    # by a turn terminator. Unlike rfind(model), this works for tool continuations.
    empty = tokenizer.apply_chat_template(
        [*messages[:-1], {"role": "assistant", "content": ""}], **options
    )
    terminator, suffix = "<turn|>\n", "<|tool_response>"
    if not empty.endswith(terminator) or not rendered.endswith(suffix):
        raise ValueError("unexpected_edit_template_suffix")
    prefix = empty[: -len(terminator)]
    if not rendered.startswith(prefix):
        raise ValueError("edit_template_context_mismatch")
    tool = rendered[len(prefix) : -len(suffix)]
    if not tool.startswith("<|tool_call>call:" + function["name"] + "{") or not tool.endswith(
        "}<tool_call|>"
    ):
        raise ValueError("unexpected_current_edit_rendering")
    # Only the current edit is conditioned on an empty thought. Never move this
    # marker to the first read call, or reuse a marker found in source-code text.
    prefix += "<|channel>thought\n<channel|>"
    return prefix + tool + suffix, len(prefix), len(prefix) + len(tool)


def tokenize_edit(tokenizer, messages, tools, max_length):
    """Render the official template; loss covers exactly the final edit call."""
    rendered, begin, end = render_current_edit(tokenizer, messages, tools)
    encoded = tokenizer(rendered, add_special_tokens=False, return_offsets_mapping=True)
    ids, offsets = encoded["input_ids"], encoded["offset_mapping"]
    if len(ids) > max_length:
        return None
    selected = [i for i, (a, b) in enumerate(offsets) if b > a and a >= begin and b <= end]
    if not selected or offsets[selected[0]][0] != begin or offsets[selected[-1]][1] != end:
        raise ValueError("tool_span_token_boundary_mismatch")
    labels = [-100] * len(ids)
    for i in selected:
        labels[i] = ids[i]
    return {
        "input_ids": ids,
        "attention_mask": [1] * len(ids),
        "labels": labels,
        "supervised_tokens": len(selected),
        "edit_supervision": {
            "version": 2,
            "token_span": [selected[0], selected[-1] + 1],
            "target": json.loads(json.dumps(messages[-1]["tool_calls"][0]["function"])),
            "template_sha256": hashlib.sha256(tokenizer.chat_template.encode()).hexdigest(),
        },
    }


def validate_edit_supervision(rows, tokenizer):
    """Fail closed on legacy labels; independently render each declared edit."""
    if not rows:
        raise ValueError("empty_edit_supervision_rows")
    template_sha = hashlib.sha256(tokenizer.chat_template.encode()).hexdigest()
    total = 0
    for row in rows:
        proof = row.get("edit_supervision", {})
        if proof.get("version") != 2 or proof.get("template_sha256") != template_sha:
            raise ValueError("missing_or_wrong_edit_supervision_contract")
        span = proof.get("token_span", [])
        ids, labels, attention = (row[k] for k in ("input_ids", "labels", "attention_mask"))
        if (
            len(span) != 2
            or any(type(i) is not int for i in span)
            or not (0 < span[0] < span[1] < len(ids))
            or not len(ids) == len(labels) == len(attention)
            or any(type(i) is not int or i < 0 for i in ids)
            or any(type(i) is not int for i in labels)
            or any(type(i) is not int or i != 1 for i in attention)
        ):
            raise ValueError("invalid_edit_supervision_span_or_columns")
        start, stop = span
        if labels != [-100] * start + ids[start:stop] + [-100] * (len(ids) - stop):
            raise ValueError("labels_outside_current_edit_or_incomplete")
        if row.get("supervised_tokens") != stop - start:
            raise ValueError("edit_supervision_count_mismatch")
        target = proof.get("target", {})
        rendered, begin, end = render_current_edit(
            tokenizer, [call_message(target.get("name"), target.get("arguments"), 0)], []
        )
        decode_options = dict(skip_special_tokens=False, clean_up_tokenization_spaces=False)
        if tokenizer.decode(ids[start:stop], **decode_options) != rendered[begin:end]:
            raise ValueError("current_edit_tokens_do_not_match_target")
        if tokenizer.decode(ids[stop:], **decode_options) != "<|tool_response>":
            raise ValueError("supervised_edit_is_not_final")
        if not tokenizer.decode(ids[:start], **decode_options).endswith(
            "<|channel>thought\n<channel|>"
        ):
            raise ValueError("missing_current_empty_thought")
        total += stop - start
    return {
        "version": 2,
        "rows": len(rows),
        "supervised_tokens": total,
        "template_sha256": template_sha,
        "only_current_edit_supervised": True,
    }


def replay_teacher(task, root, tools, schemas, tokenizer, config):
    """Actual official tools, atomic issue acceptance, no gold/test text in input."""
    operations, expected = plan_edits(root, task["patch"])
    examples, history = [], []
    for index, operation in enumerate(operations):
        name, arguments = operation["name"], operation["arguments"]
        base_messages = [
            {"role": "system", "content": config["agent"]["instruction"]},
            {"role": "user", "content": task["problem_statement"]},
        ]
        example, current_reads = None, []
        # Remove oldest completed turns first, THEN shrink current source context.
        attempts = [
            (count, config["teacher"]["context_lines"][0])
            for count in range(min(len(history), config["teacher"]["history"]), -1, -1)
        ]
        attempts += [(0, width) for width in config["teacher"]["context_lines"][1:]]
        for count, width in attempts:
            current_reads = []
            read_path = (
                arguments["filepath"]
                if name == "edit_file"
                else next((old["path"] for old in reversed(history) if old.get("path")), None)
            )
            if read_path:
                read_args = {"filepath": read_path}
                if name == "edit_file":
                    read_args.update(
                        start_line=max(1, operation["start"] + 1 - width),
                        end_line=max(1, operation["end"] + width),
                    )
                response = tools["read_file"](**read_args)
                if response.get("status") != "ok":
                    raise ValueError("teacher_read_failed")
                if (
                    name == "edit_file"
                    and arguments["old_string"].rstrip("\n") not in (response["content"])
                ):
                    if width == config["teacher"]["context_lines"][-1]:
                        raise ValueError("teacher_replacement_not_visible")
                    continue
                current_reads = [
                    call_message("read_file", read_args, f"r{index}"),
                    response_message("read_file", response, f"r{index}"),
                ]
            completed = [
                message
                for old in (history[-count:] if count else [])
                for message in old["messages"]
            ]
            target = call_message(name, arguments, f"e{index}")
            example = tokenize_edit(
                tokenizer,
                base_messages + completed + current_reads + [target],
                schemas,
                config["teacher"]["max_tokens"],
            )
            if example is not None:
                break
        if example is None:
            return [], {
                "reason": "issue_exceeds_token_window",
                "edits": len(operations),
                "files": len(expected),
            }
        response = tools[name](**arguments)
        if response.get("status") != "ok":
            raise ValueError("teacher_edit_failed")
        history.append(
            {
                "path": arguments["filepath"],
                "messages": current_reads + [target, response_message(name, response, f"e{index}")],
            }
        )
        if (
            sum(len(item["messages"]) // 2 for item in history)
            > config["agent"]["evaluation"]["max_tool_calls"]
        ):
            raise ValueError("teacher_tool_budget_exceeded")
        examples.append(
            {
                **example,
                "instance_id": task["instance_id"],
                "edit_index": index,
                "repo": task["repo"],
                "split": task["split"],
            }
        )
    for path, text in expected.items():
        if safe_path(root, path).read_bytes() != text.encode():
            raise ValueError("teacher_final_content_mismatch")
    actual = subprocess.run(
        ["git", "diff", "--no-ext-diff", "--binary", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    # Include new untracked files in git diff without altering their contents.
    new_files = [
        item["arguments"]["filepath"] for item in operations if item["name"] == "write_file"
    ]
    if new_files:
        subprocess.run(["git", "add", "--intent-to-add", "--", *new_files], cwd=root, check=True)
        actual = subprocess.run(
            ["git", "diff", "HEAD"], cwd=root, check=True, capture_output=True, text=True
        ).stdout
    identifiers = []
    for patch in (actual, task["patch"]):
        output = subprocess.run(
            ["git", "patch-id", "--stable"], input=patch, capture_output=True, text=True, check=True
        ).stdout.split()
        identifiers.append(output[0] if output else None)
    if identifiers[0] != identifiers[1] or not identifiers[0]:
        raise ValueError("teacher_patch_identity_mismatch")
    return examples, {
        "reason": None,
        "patch_sha256": digest(actual),
        "content_sha256": digest(expected),
        "edits": len(operations),
        "files": len(expected),
    }


def paired_readout(base, adapter, expected_ids):
    """A missing/error record stays in the denominator and blocks a success claim."""
    expected = set(expected_ids)
    if len(expected) != len(expected_ids):
        raise ValueError("duplicate_expected_id")
    for records in (base, adapter):
        if len({row["instance_id"] for row in records}) != len(records):
            raise ValueError("duplicate_result_id")
        if {row["instance_id"] for row in records} - expected:
            raise ValueError("unexpected_result_id")
    left, right = ({r["instance_id"]: r for r in records} for records in (base, adapter))
    changes, missing, errors = Counter(), [], []
    for task_id in expected_ids:
        if task_id not in left or task_id not in right:
            missing.append(task_id)
        a, b = left.get(task_id, {}), right.get(task_id, {})
        if any(row.get("state") in {"unattempted", "interrupted", "error"} for row in (a, b)):
            errors.append(task_id)
        changes[(bool(a.get("resolved")), bool(b.get("resolved")))] += 1
    return {
        "denominator": len(expected_ids),
        "base_resolved": sum(bool(row.get("resolved")) for row in base),
        "adapter_resolved": sum(bool(row.get("resolved")) for row in adapter),
        "improved": changes[False, True],
        "regressed": changes[True, False],
        "both_solved": changes[True, True],
        "both_failed": changes[False, False],
        "missing_ids": missing,
        "execution_error_ids": errors,
        "execution_complete": not missing and not errors,
    }
