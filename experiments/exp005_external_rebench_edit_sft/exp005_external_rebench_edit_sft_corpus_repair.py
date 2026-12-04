# %% [markdown]
# # exp005: rebuild and verify all saved teacher labels
# CPU only. Preserve accepted examples, their order, repository splits and edit text.
# No task execution, model loading, training, comparison or submission.
#
# ## 1. Imports and fixed runtime dependencies

# %%
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import yaml

if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("The complete corpus rebuild must run on Kaggle")
    ENTRY = yaml.safe_load(Path("config.yaml").read_text())["corpus_repair"]
    PLAN = ENTRY["plan"]
    print(json.dumps({"stage": "repair_start", "resource": "CPU", "training": False}), flush=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            *[f"{name}=={version}" for name, version in PLAN["dependencies"].items()],
        ],
        check=True,
    )
    assert all(importlib.metadata.version(n) == v for n, v in PLAN["dependencies"].items())

# %% [markdown]
# ## 2. Hash validation and exact current-edit supervision

# %%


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


def validate_rows(rows, max_tokens):
    if not rows:
        raise ValueError("empty_training_split")
    for row in rows:
        ids, labels, mask = (row[key] for key in ("input_ids", "labels", "attention_mask"))
        if not (len(ids) == len(labels) == len(mask) <= max_tokens):
            raise ValueError("invalid_token_columns")
        if not any(label != -100 for label in labels[1:]):
            raise ValueError("no_supervised_tokens")
        if any(label not in (-100, token) for label, token in zip(labels, ids, strict=True)):
            raise ValueError("labels_do_not_match_tokens")


def verify_input_manifest(root, expected_revision=None, verification=None):
    root = Path(root)
    manifest = json.loads((root / "input_manifest.json").read_text())
    if expected_revision and manifest["revision"] != expected_revision:
        raise ValueError("input_revision_mismatch")
    for name, expected in manifest["files"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("manifest_path_traversal")
        if verification is not None:
            actual = verification.sha(path)
        else:
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"input_content_mismatch: {name}")
    return manifest


def validate_training_examples(examples, tasks, max_tokens):
    """Preserve rows; reject duplicates, split leakage and invalid token columns."""
    identities, token_rows = set(), set()
    for row in examples:
        task = tasks.get(row["instance_id"])
        if task is None or row["split"] != task["split"] or row["repo"] != task["repo"]:
            raise ValueError("training_example_task_mismatch")
        if row["split"] not in {"train", "dev"}:
            raise ValueError("training_confirmation_leak")
        identity = (row["instance_id"], row["edit_index"])
        if identity in identities:
            raise ValueError("training_duplicate_edit")
        identities.add(identity)
        token_hash = digest({k: row[k] for k in ("input_ids", "labels", "attention_mask")})
        if token_hash in token_rows:
            raise ValueError("training_duplicate_token_row")
        token_rows.add(token_hash)
        if type(row["edit_index"]) is not int or row["edit_index"] < 0:
            raise ValueError("training_invalid_edit_index")
        if any(type(t) is not int or t < 0 for t in row["input_ids"]):
            raise ValueError("training_invalid_token_id")
        if any(type(t) is not int for t in row["labels"]):
            raise ValueError("training_invalid_label_type")
        if any(type(m) is not int or m != 1 for m in row["attention_mask"]):
            raise ValueError("training_invalid_unpadded_mask")
        if row["supervised_tokens"] != sum(label != -100 for label in row["labels"]):
            raise ValueError("training_supervised_count_mismatch")
        validate_rows([row], max_tokens)
    train = [r for r in examples if r["split"] == "train"]
    validate_rows(train, max_tokens)
    dev = [r for r in examples if r["split"] == "dev"]
    if dev:
        validate_rows(dev, max_tokens)
    groups = {}
    for task in tasks.values():
        for repo in task.get("group_repos", [task["repo"]]):
            previous = groups.setdefault(repo.lower(), task["split"])
            if previous != task["split"]:
                raise ValueError("training_repository_split_overlap")
    return {
        "example_counts": dict(Counter(r["split"] for r in examples)),
        "example_task_counts": dict(Counter(tasks[i]["split"] for i in {x[0] for x in identities})),
        "maximum_tokens": max(len(r["input_ids"]) for r in examples),
        "supervised_tokens": sum(r["supervised_tokens"] for r in examples),
        "duplicate_edits": 0,
        "duplicate_token_rows": 0,
        "confirmation_examples": 0,
        "repository_split_overlap": False,
    }


def tokenizer_file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def verified_teacher_tokenizer_input(config, kind, destination):
    """Resolve transport paths without changing the scientific config or tokenizer bytes."""
    policy = config["runtime"]["kaggle"][kind]["tokenizer_input"]
    expected_models = {
        "training": config["training"]["kaggle_model"],
        "serving": policy["serving_model"],
    }
    serving_path = "/kaggle/input/models/" + expected_models["serving"].lower()
    if config["runtime"]["model_dir"].lower() != serving_path:
        raise ValueError("tokenizer_input_serving_model_mismatch")
    candidates = [Path(value) / "tokenizer_manifest.json" for value in policy["input_dirs"]]
    manifests = {path.resolve() for path in candidates if path.is_file()}
    if len(manifests) != 1:
        raise ValueError("tokenizer_input_missing_or_ambiguous")
    manifest_path = manifests.pop()
    if tokenizer_file_sha(manifest_path) != policy["manifest_sha256"]:
        raise ValueError("tokenizer_input_manifest_sha_mismatch")
    manifest = json.loads(manifest_path.read_text())
    if manifest["schema_version"] != 1 or manifest["models"] != expected_models:
        raise ValueError("tokenizer_input_model_version_mismatch")
    names = {"config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja"}
    expected = {f"{role}/{name}" for role in expected_models for name in names}
    if set(manifest["files"]) != expected:
        raise ValueError("tokenizer_input_file_set_mismatch")
    root = manifest_path.parent
    verified = {}
    # Check every source before creating tokenizer directories or invoking Transformers.
    for relative, entry in manifest["files"].items():
        source = root / relative.replace("/", "__")
        if source.is_symlink() or not source.is_file() or source.resolve().parent != root:
            raise ValueError("tokenizer_input_unsafe_or_missing_file")
        if source.stat().st_size != entry["bytes"] or tokenizer_file_sha(source) != entry["sha256"]:
            raise ValueError("tokenizer_input_file_mismatch:" + relative)
        verified[relative] = source
    destination = Path(destination)
    for relative, source in verified.items():
        target = destination / relative
        if target.is_symlink() or any(p.is_symlink() for p in target.parents):
            raise ValueError("tokenizer_input_unsafe_destination")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if (
                not target.is_file()
                or tokenizer_file_sha(target) != manifest["files"][relative]["sha256"]
            ):
                raise ValueError("tokenizer_input_destination_conflict")
        else:
            shutil.copyfile(source, target)
        if tokenizer_file_sha(target) != manifest["files"][relative]["sha256"]:
            raise ValueError("tokenizer_input_copy_mismatch")
    proof = {
        "stage": "teacher_tokenizer_input_verified",
        "models": expected_models,
        "manifest_sha256": policy["manifest_sha256"],
        "files": manifest["files"],
        "verified_file_count": len(verified),
        "model_weights_loaded": False,
    }
    print(json.dumps({key: value for key, value in proof.items() if key != "files"}), flush=True)
    return destination / "training", destination / "serving", proof


# %% [markdown]
# ## 3. Recover saved calls and verify rebuilt outputs

# %%


class RepairTokenizer:
    """Pinned tokenizers backend and the exact serving Jinja template, no model."""

    def __init__(self, directory):
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        from tokenizers import Tokenizer

        directory = Path(directory)
        self.chat_template = (directory / "chat_template.jinja").read_text()
        self.template = ImmutableSandboxedEnvironment(
            trim_blocks=True, lstrip_blocks=True
        ).from_string(self.chat_template)
        self.backend = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.backend.no_padding()
        self.backend.no_truncation()

    def apply_chat_template(self, messages, **kwargs):
        if kwargs.get("tokenize") or kwargs.get("add_generation_prompt"):
            raise ValueError("unsupported_repair_template_options")
        return self.template.render(messages=messages, bos_token="<bos>", **kwargs)

    def __call__(self, text, **kwargs):
        encoded = self.backend.encode(text, add_special_tokens=False)
        return {"input_ids": encoded.ids, "offset_mapping": encoded.offsets}

    def decode(self, ids, **kwargs):
        return self.backend.decode(ids, skip_special_tokens=False)


def parse_saved_mapping(text, position):
    """Parse only the scalar argument maps emitted by the fixed teacher builder.

    String delimiters are not escaped by Gemma. Unsupported or ambiguous text
    fails closed; no row is dropped and no marker search can select code text.
    """
    if text[position : position + 1] != "{":
        raise ValueError("saved_mapping_open")
    position += 1
    result = {}
    while True:
        key = re.match(r"([a-z_]+):", text[position:])
        if key is None or key[1] in result:
            raise ValueError("saved_mapping_key")
        position += key.end()
        if text.startswith('<|"|>', position):
            position += 5
            stop = text.find('<|"|>', position)
            if stop < 0:
                raise ValueError("saved_string_unclosed")
            value, position = text[position:stop], stop + 5
        else:
            scalar = re.match(r"(?:true|false|-?[0-9]+)(?=[,}])", text[position:])
            if scalar is None:
                raise ValueError("unsupported_saved_scalar")
            value = json.loads(scalar[0])
            position += scalar.end()
        result[key[1]] = value
        delimiter = text[position : position + 1]
        position += 1
        if delimiter == "}":
            return result, position
        if delimiter != ",":
            raise ValueError("ambiguous_saved_string_or_mapping")


def recover_saved_chain(text):
    """Recover every call/response in order, not just a matching final marker."""
    messages, position = [], 0
    while position < len(text):
        head = re.match(r"<\|tool_call>call:(read_file|edit_file|write_file)", text[position:])
        if head is None:
            raise ValueError("saved_tool_chain_call")
        name = head[1]
        arguments, position = parse_saved_mapping(text, position + head.end())
        if not text.startswith("<tool_call|><|tool_response>", position):
            raise ValueError("saved_tool_chain_suffix")
        position += len("<tool_call|><|tool_response>")
        index = len(messages)
        messages.append(call_message(name, arguments, index))
        if position == len(text):
            if name not in {"edit_file", "write_file"}:
                raise ValueError("saved_final_call_not_edit")
            return messages
        response_head = "response:" + name
        if not text.startswith(response_head, position):
            raise ValueError("saved_tool_response_name")
        response, position = parse_saved_mapping(text, position + len(response_head))
        if set(response) != {"value"} or not isinstance(response["value"], str):
            raise ValueError("saved_tool_response_value")
        if not text.startswith("<tool_response|>", position):
            raise ValueError("saved_tool_response_suffix")
        position += len("<tool_response|>")
        messages.append(
            {
                "role": "tool",
                "name": name,
                "tool_call_id": f"call_{index}",
                "content": response["value"],
            }
        )
    raise ValueError("missing_saved_final_edit")


def rebuild_saved_row(row, tokenizer, max_tokens):
    """Verify the legacy encoding, move only its empty thought, and remask."""
    thought = "<|channel>thought\n<channel|>"
    ids, labels = row["input_ids"], row["labels"]
    if row.get("edit_supervision") or len(ids) != len(labels):
        raise ValueError("expected_legacy_row")
    selected = [i for i, value in enumerate(labels) if value != -100]
    if not selected or selected != list(range(selected[0], selected[-1] + 1)):
        raise ValueError("legacy_labels_not_contiguous")
    if any(labels[i] != ids[i] for i in selected):
        raise ValueError("legacy_labels_not_tokens")
    if row["supervised_tokens"] != len(selected) or row["attention_mask"] != [1] * len(ids):
        raise ValueError("legacy_columns_mismatch")
    text = tokenizer.decode(ids)
    encoded = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
    if encoded["input_ids"] != ids:
        raise ValueError("legacy_token_roundtrip_mismatch")
    begin = encoded["offset_mapping"][selected[0]][0]
    end = encoded["offset_mapping"][selected[-1]][1]
    if not text[:begin].endswith(thought) or text[end:] != "<|tool_response>":
        raise ValueError("legacy_thought_or_final_suffix_mismatch")
    clean_begin = begin - len(thought)
    prefix, chain = text[:clean_begin], text[begin:]
    clean = prefix + chain
    # Reproduce the old algorithm exactly to establish an inverse, rather than
    # assuming any empty-thought marker found inside arbitrary source is ours.
    boundary = clean.rfind("<|turn>model\n")
    old_begin = clean.find("<|tool_call>", boundary)
    if boundary < 0 or old_begin != clean_begin:
        raise ValueError("legacy_boundary_not_reproducible")
    if "<|channel>thought" in clean[boundary + len("<|turn>model\n") : old_begin]:
        raise ValueError("legacy_thought_not_inserted")
    if text.rfind("<tool_call|>") + len("<tool_call|>") != end:
        raise ValueError("legacy_end_not_reproducible")
    expected_selected = [
        i for i, (a, b) in enumerate(encoded["offset_mapping"]) if b > a and a >= begin and b <= end
    ]
    if expected_selected != selected:
        raise ValueError("legacy_offsets_mismatch")
    messages = recover_saved_chain(chain)
    options = dict(tools=[], tokenize=False, add_generation_prompt=False, enable_thinking=True)
    empty = tokenizer.apply_chat_template([{"role": "assistant", "content": ""}], **options)
    if not empty.endswith("<turn|>\n"):
        raise ValueError("saved_empty_template_suffix")
    header = empty[: -len("<turn|>\n")]
    if tokenizer.apply_chat_template(messages, **options) != header + chain:
        raise ValueError("saved_chain_template_roundtrip_mismatch")
    repaired_chain, start, stop = render_current_edit(tokenizer, messages, [])
    if not repaired_chain.startswith(header):
        raise ValueError("saved_chain_header_mismatch")
    target_text = repaired_chain[start:stop]
    repaired_text = prefix + repaired_chain[len(header) :]
    start, stop = start - len(header) + len(prefix), stop - len(header) + len(prefix)
    if repaired_text[: start - len(thought)] + repaired_text[start:] != clean:
        raise ValueError("saved_context_or_target_changed")
    tokens = tokenizer(repaired_text, add_special_tokens=False, return_offsets_mapping=True)
    new_ids, offsets = tokens["input_ids"], tokens["offset_mapping"]
    if len(new_ids) > max_tokens:
        raise ValueError("repaired_row_over_window_no_dropping")
    active = [i for i, (a, b) in enumerate(offsets) if b > a and a >= start and b <= stop]
    if not active or offsets[active[0]][0] != start or offsets[active[-1]][1] != stop:
        raise ValueError("repaired_token_boundary_mismatch")
    new_labels = [-100] * len(new_ids)
    for i in active:
        new_labels[i] = new_ids[i]
    rebuilt = {
        **row,
        "input_ids": new_ids,
        "labels": new_labels,
        "attention_mask": [1] * len(new_ids),
        "supervised_tokens": len(active),
        "edit_supervision": {
            "version": 2,
            "token_span": [active[0], active[-1] + 1],
            "target": messages[-1]["tool_calls"][0]["function"],
            "template_sha256": hashlib.sha256(tokenizer.chat_template.encode()).hexdigest(),
        },
    }
    validate_edit_supervision([rebuilt], tokenizer)
    return rebuilt, {
        "instance_id": row["instance_id"],
        "edit_index": row["edit_index"],
        "split": row["split"],
        "old_row_sha256": digest(row),
        "new_row_sha256": digest(rebuilt),
        "context_and_target_sha256": hashlib.sha256(clean.encode()).hexdigest(),
        "target_text_sha256": hashlib.sha256(target_text.encode()).hexdigest(),
        "old_supervised_tokens": len(selected),
        "new_supervised_tokens": len(active),
        "old_tokens": len(ids),
        "new_tokens": len(new_ids),
        "only_thought_position_and_labels_changed": True,
    }


def rebuild_saved_corpus(source, output, tokenizer, plan):
    source, output = Path(source), Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("repair_destination_not_empty")
    if file_sha(source / "input_manifest.json") != plan["source"]["manifest_sha256"]:
        raise ValueError("repair_source_manifest_mismatch")
    manifest = verify_input_manifest(source, plan["revision"])
    if not manifest["execution_finished"] or manifest["processed_issues"] != plan["issues"]:
        raise ValueError("repair_source_incomplete")
    print(
        json.dumps({"stage": "all_source_files_verified", "files": len(manifest["files"])}),
        flush=True,
    )
    tasks = json.loads((source / "split_manifest.json").read_text())["tasks"]
    tasks = {t["instance_id"]: t for t in tasks}
    before, after, receipts = [], [], []
    for split in ("train", "dev"):
        rows = [json.loads(line) for line in (source / f"{split}.jsonl").read_text().splitlines()]
        if len(rows) != plan["example_counts"][split] or any(r["split"] != split for r in rows):
            raise ValueError("repair_source_example_count_or_split")
        before.extend(rows)
        for row in rows:
            try:
                rebuilt, receipt = rebuild_saved_row(row, tokenizer, plan["max_tokens"])
            except ValueError as error:
                raise ValueError(
                    f"repair_failed:{row['instance_id']}:edit{row['edit_index']}:{error}"
                ) from error
            after.append(rebuilt)
            receipts.append(receipt)
            if len(after) % plan["progress_every"] == 0:
                print(json.dumps({"stage": "teacher_rebuilt", "examples": len(after)}), flush=True)
    old_validation = validate_training_examples(before, tasks, plan["max_tokens"])
    validation = validate_training_examples(after, tasks, plan["max_tokens"])
    if old_validation != json.loads((source / "training_input_validation.json").read_text()):
        raise ValueError("repair_old_validation_mismatch")
    for key in (
        "example_counts",
        "example_task_counts",
        "duplicate_edits",
        "duplicate_token_rows",
        "confirmation_examples",
        "repository_split_overlap",
    ):
        if old_validation[key] != validation[key]:
            raise ValueError("repair_membership_or_split_changed:" + key)
    variable = {"input_ids", "labels", "attention_mask", "supervised_tokens", "edit_supervision"}
    if [{k: v for k, v in r.items() if k not in variable} for r in before] != [
        {k: v for k, v in r.items() if k not in variable} for r in after
    ]:
        raise ValueError("repair_row_metadata_changed")
    output.mkdir(parents=True, exist_ok=True)
    changed = {"train.jsonl", "dev.jsonl", "training_input_validation.json", "diagnostics.json"}
    unchanged = {}
    for name, sha in manifest["files"].items():
        if name not in changed:
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, target)
            if file_sha(target) != sha:
                raise ValueError("repair_provenance_copy_mismatch")
            unchanged[name] = sha
    shutil.copyfile(source / "input_manifest.json", output / "original_input_manifest.json")
    save_json(output / "repair_plan.json", plan)
    save_json(output / "row_verification.json", receipts)
    save_json(output / "training_input_validation.json", validation)
    diagnostics = json.loads((source / "diagnostics.json").read_text())
    diagnostics.update(example_counts=validation["example_counts"], edit_supervision_version=2)
    save_json(output / "diagnostics.json", diagnostics)
    proofs = {}
    for split in ("train", "dev"):
        rows = [r for r in after if r["split"] == split]
        path = output / f"{split}.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        readback = [json.loads(line) for line in path.read_text().splitlines()]
        if readback != rows:
            raise ValueError("repaired_output_row_mismatch")
        proofs[split] = validate_edit_supervision(readback, tokenizer)
    files = {str(p.relative_to(output)): file_sha(p) for p in output.rglob("*") if p.is_file()}
    save_json(
        output / "input_manifest.json",
        {
            **manifest,
            "files": files,
            "config_sha256": digest(plan),
            "repair_plan_sha256": digest(plan),
            "edit_supervision_version": 2,
            "original_manifest_sha256": plan["source"]["manifest_sha256"],
        },
    )
    verify_input_manifest(output, plan["revision"])
    # Detect any accidental mutation of the attached source as well.
    verify_input_manifest(source, plan["revision"])
    return {
        "all_files_verified": True,
        "all_examples_verified": True,
        "source_files_verified": len(manifest["files"]),
        "output_files_verified": len(files),
        "teacher_examples": len(after),
        "example_counts": validation["example_counts"],
        "example_task_counts": validation["example_task_counts"],
        "supervision": proofs,
        "unchanged_files": unchanged,
        "row_verification_sha256": files["row_verification.json"],
        "plan_sha256": digest(plan),
        "manifest_sha256": file_sha(output / "input_manifest.json"),
        "original_manifest_sha256": plan["source"]["manifest_sha256"],
        "old_supervised_tokens": old_validation["supervised_tokens"],
        "new_supervised_tokens": validation["supervised_tokens"],
        "maximum_tokens": validation["maximum_tokens"],
        "excluded_examples": 0,
        "membership_order_split_context_and_edits_preserved": True,
        "source_outputs_kept_intact": True,
        "training_started": False,
    }


# %% [markdown]
# ## 4. Locate the pinned corpus and verify all tokenizer files

# %%
if __name__ == "__main__":
    assert digest(PLAN) == ENTRY["plan_sha256"]
    matches = {
        Path(p).resolve()
        for p in PLAN["source"]["input_dirs"]
        if (Path(p) / "input_manifest.json").is_file()
        and file_sha(Path(p) / "input_manifest.json") == PLAN["source"]["manifest_sha256"]
    }
    if len(matches) != 1:
        raise ValueError("Pinned source corpus missing or ambiguous")
    SOURCE = matches.pop()
    matches = {
        Path(p).resolve()
        for p in PLAN["tokenizer"]["input_dirs"]
        if (Path(p) / "tokenizer_manifest.json").is_file()
        and file_sha(Path(p) / "tokenizer_manifest.json") == PLAN["tokenizer"]["manifest_sha256"]
    }
    if len(matches) != 1:
        raise ValueError("Pinned tokenizer input missing or ambiguous")
    TOKENIZER_ROOT = matches.pop()
    TOKENIZER_MANIFEST = json.loads((TOKENIZER_ROOT / "tokenizer_manifest.json").read_text())
    TOKENIZER_CONFIG = {
        "training": {"kaggle_model": PLAN["training_model"]},
        "runtime": {
            "model_dir": "/kaggle/input/models/" + PLAN["tokenizer"]["serving_model"].lower(),
            "kaggle": {"corpus_repair": {"tokenizer_input": PLAN["tokenizer"]}},
        },
    }
    _, SERVING, TOKENIZER_PROOF = verified_teacher_tokenizer_input(
        TOKENIZER_CONFIG, "corpus_repair", Path("/tmp/exp005-corpus-repair-tokenizers")
    )
    TOKENIZER = RepairTokenizer(SERVING)
    print(
        json.dumps(
            {
                "stage": "tokenizer_verified",
                "files": len(TOKENIZER_MANIFEST["files"]),
                "available_disk_bytes": shutil.disk_usage("/kaggle/working").free,
            }
        ),
        flush=True,
    )

# %% [markdown]
# ## 5. Rebuild all train/dev examples and read them back for independent verification

# %%
if __name__ == "__main__":
    PROOF = rebuild_saved_corpus(SOURCE, PLAN["output_path"], TOKENIZER, PLAN)
    PROOF["tokenizer_manifest_sha256"] = file_sha(TOKENIZER_ROOT / "tokenizer_manifest.json")
    PROOF["tokenizer_files_verified"] = len(TOKENIZER_MANIFEST["files"])
    PROOF["dependency_versions"] = PLAN["dependencies"]
    save_json(Path("artifacts/corpus_repair_verification.json"), PROOF)

# %% [markdown]
# ## 6. Saved receipt; model training has not started

# %%
if __name__ == "__main__":
    print(json.dumps({"stage": "corpus_repair_verified", **PROOF}), flush=True)
