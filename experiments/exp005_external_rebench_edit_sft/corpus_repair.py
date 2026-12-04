"""Rebuild saved token rows without rerunning tasks or changing accepted examples."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from corpus_training_input import validate_training_examples
from data_pipeline import (
    call_message,
    digest,
    file_sha,
    render_current_edit,
    save_json,
    validate_edit_supervision,
)
from training import verify_input_manifest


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
