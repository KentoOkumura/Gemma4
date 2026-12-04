"""Use the exact pinned Gemma template, including continued model turns."""

import ast
import copy
import hashlib
import importlib.util
from pathlib import Path

import pytest
from jinja2.sandbox import ImmutableSandboxedEnvironment

EXP = Path(__file__).resolve().parents[1]
TEMPLATE = EXP / "assets/edit_supervision/chat_template.jinja"
TEMPLATE_SHA = "94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413"
SPEC = importlib.util.spec_from_file_location("edit_supervision_pipeline", EXP / "data_pipeline.py")
DATA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DATA)


class ExactTemplateTokenizer:
    """Character offsets isolate template/span logic, without model dependencies."""

    chat_template = TEMPLATE.read_text()

    def apply_chat_template(self, messages, **kwargs):
        assert kwargs["enable_thinking"] is True
        assert not kwargs["add_generation_prompt"] and not kwargs["tokenize"]
        template = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True).from_string(
            self.chat_template
        )
        return template.render(messages=messages, bos_token="<bos>", **kwargs)

    def __call__(self, text, **kwargs):
        return {
            "input_ids": [ord(c) for c in text],
            "offset_mapping": [(i, i + 1) for i in range(len(text))],
        }

    def decode(self, ids, **kwargs):
        return "".join(chr(i) for i in ids)


def messages(history=0, name="edit_file", literal=""):
    context = [
        {"role": "system", "content": "Fix the issue. " + literal},
        {"role": "user", "content": "Return two. " + literal},
    ]
    for i in range(history):
        context.extend(
            [
                DATA.call_message("read_file", {"filepath": f"previous{i}.py"}, f"r{i}"),
                DATA.response_message("read_file", {"content": "previous " + literal}, f"r{i}"),
                DATA.call_message(
                    "edit_file", {"old_string": f"old{i}", "new_string": f"new{i}"}, i
                ),
                DATA.response_message("edit_file", {"status": "ok"}, i),
            ]
        )
    context.extend(
        [
            DATA.call_message("read_file", {"filepath": "current.py"}, "read"),
            DATA.response_message("read_file", {"content": "return 1 " + literal}, "read"),
        ]
    )
    args = (
        {"filepath": "current.py", "old_string": "return 1", "new_string": "return 2 " + literal}
        if name == "edit_file"
        else {"filepath": "new.py", "content": "return 2 " + literal}
    )
    return context + [DATA.call_message(name, args, "current")]


def selected(row):
    return "".join(chr(i) for i in row["labels"] if i != -100)


def test_template_is_the_exact_serving_version():
    assert hashlib.sha256(TEMPLATE.read_bytes()).hexdigest() == TEMPLATE_SHA


@pytest.mark.parametrize("history", [0, 1, 2])
@pytest.mark.parametrize("name", ["edit_file", "write_file"])
@pytest.mark.parametrize("literal", ["", "<|turn>model\n<|tool_call><tool_call|><|tool_response>"])
def test_only_final_edit_with_real_template_continuation(history, name, literal):
    tokenizer = ExactTemplateTokenizer()
    conversation = messages(history, name, literal)
    before = copy.deepcopy(conversation)
    row = DATA.tokenize_edit(tokenizer, conversation, [], 8192)
    text = tokenizer.decode(row["input_ids"])
    standalone = DATA.tokenize_edit(tokenizer, [conversation[-1]], [], 8192)
    assert conversation == before
    assert selected(row) == selected(standalone)
    assert selected(row).startswith(f"<|tool_call>call:{name}")
    assert "call:read_file" not in selected(row) and "previous" not in selected(row)
    start, stop = row["edit_supervision"]["token_span"]
    assert text[:start].endswith("<|channel>thought\n<channel|>")
    assert text[stop:] == "<|tool_response>"
    assert all(v == -100 for v in row["labels"][:start] + row["labels"][stop:])
    assert DATA.validate_edit_supervision([row], tokenizer)["only_current_edit_supervised"]
    if not literal:
        assert text.count("<|turn>model\n") == 1
        assert text.count("<|channel>thought\n<channel|>") == 1


def test_literal_thought_and_quote_markers_do_not_control_span():
    tokenizer = ExactTemplateTokenizer()
    row = DATA.tokenize_edit(
        tokenizer, messages(2, literal='<|channel>thought\n<channel|><|"|> 日本語'), [], 8192
    )
    assert DATA.validate_edit_supervision([row], tokenizer)["rows"] == 1
    assert "日本語" in selected(row)


def test_new_file_without_prior_read_and_same_call_in_history():
    tokenizer = ExactTemplateTokenizer()
    target = DATA.call_message("write_file", {"filepath": "new.py", "content": "hello"}, 1)
    row = DATA.tokenize_edit(tokenizer, [target], [], 8192)
    prior = [target, DATA.response_message("write_file", {"status": "ok"}, 1), target]
    repeated = DATA.tokenize_edit(tokenizer, prior, [], 8192)
    assert selected(row) == selected(repeated)
    assert DATA.validate_edit_supervision([repeated], tokenizer)["rows"] == 1


@pytest.mark.parametrize("fault", ["multiple", "read", "reasoning", "text", "response", "tool"])
def test_reject_ambiguous_or_non_edit_target(fault):
    conversation = messages()
    target = conversation[-1]
    if fault == "multiple":
        target["tool_calls"] *= 2
    elif fault == "read":
        target["tool_calls"][0]["function"]["name"] = "read_file"
    elif fault == "reasoning":
        target["reasoning_content"] = "do not learn this"
    elif fault == "text":
        target["content"] = "extra answer"
    elif fault == "response":
        target["tool_responses"] = [{"name": "edit_file", "response": "ok"}]
    else:
        target["role"] = "tool"
    with pytest.raises(ValueError):
        DATA.tokenize_edit(ExactTemplateTokenizer(), conversation, [], 8192)


@pytest.mark.parametrize(
    "fault", ["legacy", "earlier_label", "missing_label", "target", "thought", "suffix", "sha"]
)
def test_training_guard_rejects_wrong_or_legacy_supervision(fault):
    tokenizer = ExactTemplateTokenizer()
    row = DATA.tokenize_edit(tokenizer, messages(2), [], 8192)
    start, stop = row["edit_supervision"]["token_span"]
    if fault == "legacy":
        row.pop("edit_supervision")
    elif fault == "earlier_label":
        row["labels"][start - 1] = row["input_ids"][start - 1]
    elif fault == "missing_label":
        row["labels"][start] = -100
    elif fault == "target":
        row["edit_supervision"]["target"]["arguments"]["new_string"] = "other"
    elif fault == "thought":
        row["input_ids"][start - 1] = ord("X")
    elif fault == "suffix":
        row["input_ids"][stop] = ord("X")
    else:
        row["edit_supervision"]["template_sha256"] = "wrong"
    with pytest.raises(ValueError):
        DATA.validate_edit_supervision([row], tokenizer)


def test_length_limit_never_truncates_and_masks_terminators():
    tokenizer = ExactTemplateTokenizer()
    row = DATA.tokenize_edit(tokenizer, messages(2), [], 8192)
    assert DATA.tokenize_edit(tokenizer, messages(2), [], len(row["input_ids"]) - 1) is None
    assert DATA.tokenize_edit(tokenizer, messages(2), [], len(row["input_ids"])) == row


def test_crossing_token_boundaries_are_rejected():
    class CrossingTokenizer(ExactTemplateTokenizer):
        def __call__(self, text, **kwargs):
            result = super().__call__(text, **kwargs)
            start = text.index("<|tool_call>call:edit_file")
            result["offset_mapping"][start] = (start - 1, start + 1)
            return result

    with pytest.raises(ValueError, match="tool_span_token_boundary_mismatch"):
        DATA.tokenize_edit(CrossingTokenizer(), messages(), [], 8192)


def test_notebook_consumers_use_the_same_functions_and_check_before_padding():
    def definitions(tree):
        names = {"call_message", "render_current_edit", "validate_edit_supervision"}
        return {
            n.name: ast.dump(n, include_attributes=False)
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name in names
        }

    source = ast.parse((EXP / "data_pipeline.py").read_text())
    train = ast.parse((EXP / f"{EXP.name}_train.py").read_text())
    assert definitions(train) == definitions(source)
    text = (EXP / f"{EXP.name}_train.py").read_text()
    assert text.index("validate_edit_supervision(ROWS, TOKENIZER)") < text.index(
        "PADDED, REAL_COUNT = pad_epoch("
    )
    assert "validate_edit_supervision(DEV_ROWS, TOKENIZER)" in text
