"""Saved-row repair must be an exact inverse of the legacy renderer."""

import ast
import copy
import importlib
import json
from pathlib import Path

import pytest
from test_edit_supervision import DATA, ExactTemplateTokenizer, messages


def test_notebook_uses_the_existing_verified_flat_tokenizer_transport():
    exp = Path(__file__).resolve().parents[1]
    source = (exp / f"{exp.name}_corpus_repair.py").read_text()
    helper = (exp / "tokenizer_input.py").read_text()
    names = {"tokenizer_file_sha", "verified_teacher_tokenizer_input"}
    trees = [ast.parse(text) for text in (source, helper)]
    definitions = [
        {
            node.name: ast.dump(node, include_attributes=False)
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in names
        }
        for tree in trees
    ]
    assert definitions[0] == definitions[1] and set(definitions[0]) == names
    assert "TOKENIZER = RepairTokenizer(SERVING)" in source
    assert "_, SERVING, TOKENIZER_PROOF = verified_teacher_tokenizer_input(" in source


@pytest.fixture
def repair(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("corpus_repair")


def legacy(tokenizer, conversation):
    text = tokenizer.apply_chat_template(
        conversation, tools=[], tokenize=False, add_generation_prompt=False, enable_thinking=True
    )
    boundary = text.rfind("<|turn>model\n")
    start = text.find("<|tool_call>", boundary)
    text = text[:start] + "<|channel>thought\n<channel|>" + text[start:]
    start = text.find("<|tool_call>", boundary)
    stop = text.rfind("<tool_call|>") + len("<tool_call|>")
    encoded = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
    ids = encoded["input_ids"]
    selected = [
        i
        for i, (a, b) in enumerate(encoded["offset_mapping"])
        if b > a and a >= start and b <= stop
    ]
    labels = [-100] * len(ids)
    for i in selected:
        labels[i] = ids[i]
    return {
        "input_ids": ids,
        "labels": labels,
        "attention_mask": [1] * len(ids),
        "supervised_tokens": len(selected),
        "instance_id": "example",
        "edit_index": 2,
        "repo": "owner/repo",
        "split": "train",
    }


@pytest.mark.parametrize("history", [0, 1, 2])
@pytest.mark.parametrize("name", ["edit_file", "write_file"])
@pytest.mark.parametrize(
    "literal", ["", "日本語 👩‍💻 <|tool_call>call:edit_file{fake} <tool_call|>"]
)
def test_repair_matches_fresh_corrected_render(repair, history, name, literal):
    tokenizer = ExactTemplateTokenizer()
    conversation = messages(history, name, literal)
    old = legacy(tokenizer, conversation)
    before = copy.deepcopy(old)
    row, proof = repair.rebuild_saved_row(old, tokenizer, 8192)
    expected = DATA.tokenize_edit(tokenizer, conversation, [], 8192)
    assert all(row[k] == v for k, v in expected.items())
    assert old == before
    assert proof["only_thought_position_and_labels_changed"]
    assert row["instance_id"] == old["instance_id"]


@pytest.mark.parametrize("fault", ["label", "gap", "thought", "suffix", "count", "length", "quote"])
def test_repair_rejects_corruption_and_never_drops(repair, fault):
    tokenizer = ExactTemplateTokenizer()
    row = legacy(tokenizer, messages(2, literal='<|"|>bad' if fault == "quote" else ""))
    active = [i for i, v in enumerate(row["labels"]) if v != -100]
    if fault == "label":
        row["labels"][active[0]] = 99
    elif fault == "gap":
        row["labels"][active[0] + 1] = -100
    elif fault == "thought":
        row["input_ids"][active[0] - 1] = 99
    elif fault == "suffix":
        row["input_ids"][-1] = 99
    elif fault == "count":
        row["supervised_tokens"] += 1
    with pytest.raises(ValueError):
        repair.rebuild_saved_row(row, tokenizer, 2 if fault == "length" else 8192)


def test_repair_new_file_with_no_read(repair):
    tokenizer = ExactTemplateTokenizer()
    call = DATA.call_message("write_file", {"filepath": "new.py", "content": "x=1\n"}, 0)
    original = legacy(tokenizer, [call])
    repaired, _ = repair.rebuild_saved_row(original, tokenizer, 8192)
    assert repaired["input_ids"] == original["input_ids"]
    assert repaired["labels"] == original["labels"]


def test_full_corpus_counts_identity_provenance_and_reload(repair, tmp_path):
    tokenizer = ExactTemplateTokenizer()
    source, out = tmp_path / "source", tmp_path / "output"
    source.mkdir()
    tasks, examples = [], []
    for index, split in enumerate(("train", "dev")):
        row = legacy(tokenizer, messages(index))
        row.update(instance_id=f"task{index}", repo=f"owner/repo{index}", split=split)
        tasks.append({k: row[k] for k in ("instance_id", "repo", "split")})
        examples.append(row)
        (source / f"{split}.jsonl").write_text(json.dumps(row) + "\n")
    DATA.save_json(source / "split_manifest.json", {"tasks": tasks})
    DATA.save_json(source / "diagnostics.json", {"example_counts": {"train": 1, "dev": 1}})
    validation = repair.validate_training_examples(
        examples, {t["instance_id"]: t for t in tasks}, 8192
    )
    DATA.save_json(source / "training_input_validation.json", validation)
    DATA.save_json(
        source / "input_manifest.json",
        {
            "revision": "r1",
            "execution_finished": True,
            "processed_issues": 2,
            "files": {p.name: DATA.file_sha(p) for p in source.iterdir()},
        },
    )
    plan = {
        "source": {"manifest_sha256": DATA.file_sha(source / "input_manifest.json")},
        "revision": "r1",
        "issues": 2,
        "example_counts": {"train": 1, "dev": 1},
        "max_tokens": 8192,
        "progress_every": 1,
    }
    proof = repair.rebuild_saved_corpus(source, out, tokenizer, plan)
    assert proof["all_files_verified"] and proof["all_examples_verified"]
    assert proof["teacher_examples"] == 2 and proof["excluded_examples"] == 0
    assert proof["membership_order_split_context_and_edits_preserved"]
    assert DATA.file_sha(out / "split_manifest.json") == DATA.file_sha(
        source / "split_manifest.json"
    )
    assert proof["new_supervised_tokens"] < proof["old_supervised_tokens"]
    with pytest.raises(ValueError, match="repair_destination_not_empty"):
        repair.rebuild_saved_corpus(source, out, tokenizer, plan)
    bad = tmp_path / "bad"
    (source / "train.jsonl").write_text("changed")
    with pytest.raises(ValueError, match="input_content_mismatch"):
        repair.rebuild_saved_corpus(source, bad, tokenizer, plan)
