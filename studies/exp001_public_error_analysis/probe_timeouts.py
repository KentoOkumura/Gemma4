"""Bounded CPU probes of exact saved functions, not a full harness rerun."""

import hashlib
import json
import re
import sys
import textwrap
from collections import namedtuple
from collections.abc import Iterable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

HERE = Path(__file__).resolve().parent
cases = {c["instance_id"]: c for c in json.loads((HERE / "cases.json").read_text())}


def source_lines(case, filepath, max_call):
    lines = {}
    for call in case["calls"]:
        observation = call["observation"]
        if call["ordinal"] > max_call:
            continue
        if (
            call["name"] == "read_file"
            and isinstance(observation, dict)
            and observation.get("filepath") == filepath
        ):
            content = observation["content"]
            # The saved read_file tool encodes newlines in its content field.
            if "\n" not in content:
                content = content.replace("\\n", "\n")
            for n, line in enumerate(content.splitlines(), observation["start_line"]):
                lines[n] = line
    return lines


def old_hunk_lines(patch):
    lines, number = {}, None
    for line in patch.splitlines():
        if line.startswith("@@"):
            number = int(re.match(r"@@ -(\d+)", line)[1])
        elif number is not None and line.startswith((" ", "-")) and not line.startswith("---"):
            lines[number] = line[1:]
            number += 1
    return lines


def bounded_call(function, *args):
    events = 0

    def guard(frame, event, arg):
        nonlocal events
        if frame.f_code.co_filename == "<saved_task_function>" and event == "line":
            events += 1
            if events > 2000:
                raise RuntimeError("bounded_probe_limit")
        return guard

    sys.settrace(guard)
    try:
        value = function(*args)
        return {"returned": True, "value_type": type(value).__name__, "source_line_events": events}
    except RuntimeError as exc:
        if str(exc) != "bounded_probe_limit":
            raise
        return {"returned": False, "stopped_by_guard": True, "source_line_events": events}
    finally:
        sys.settrace(None)


case = cases["rich_3772"]
lines = source_lines(case, "rich/traceback.py", 11)
extract = textwrap.dedent("\n".join(lines[n] for n in range(410, 587)))
assert "if cause:" in extract
assert "@@ -135,25 +135,28" in case["agent_patch"]  # install only; extract is untouched.


def stack(**kwargs):
    return SimpleNamespace(**kwargs, frames=[], exceptions=[])


namespace = {
    "Type": type,
    "Optional": Optional,
    "List": list,
    "Tuple": tuple,
    "Iterable": Iterable,
    "Any": Any,
    "TracebackType": Any,
    "LOCALS_MAX_LENGTH": 10,
    "LOCALS_MAX_STRING": 80,
    "Trace": SimpleNamespace,
    "Stack": stack,
    "sys": sys,
    "walk_tb": lambda tb: iter(()),
}
exec(compile(extract, "<saved_task_function>", "exec"), namespace)
old_extract = namespace["extract"]
fixed_extract_source = extract.replace(
    "if cause:", "if cause is not None and cause is not exc_value:"
)
exec(compile(fixed_extract_source, "<saved_task_function>", "exec"), namespace)
fixed_extract = namespace["extract"]
exc = RuntimeError("Hello")
exc.__cause__ = exc
traceback_results = {
    "source": (
        "saved read_file calls; exact Traceback.extract, no frame traversal for this minimal input"
    ),
    "source_sha256": hashlib.sha256(extract.encode()).hexdigest(),
    "agent_self_cause": bounded_call(old_extract, None, type(exc), exc, None),
    "self_cause_with_reference_guard": bounded_call(fixed_extract, None, type(exc), exc, None),
    "ordinary_exception_control": bounded_call(
        old_extract, None, RuntimeError, RuntimeError("control"), None
    ),
}

case = cases["rich_3480"]
lines = source_lines(case, "rich/text.py", 5)
lines.update(old_hunk_lines(case["gold_patch"]))
append_text = textwrap.dedent("\n".join(lines[n] for n in range(1006, 1027)))
assert "for start, end, style in text._spans" in append_text
assert "append_text" not in case["agent_patch"]
span = namedtuple("Span", "start end style")
namespace = {"Span": span, "Text": object}
exec(compile(append_text, "<saved_task_function>", "exec"), namespace)
old_append = namespace["append_text"]
exec(
    compile(
        append_text.replace("in text._spans", "in text._spans.copy()"),
        "<saved_task_function>",
        "exec",
    ),
    namespace,
)
fixed_append = namespace["append_text"]


class TextState:
    def __init__(self):
        self._length = 3
        self._text = ["two"]
        self._spans = []
        self.style = "blue"

    def __len__(self):
        return self._length

    @property
    def plain(self):
        return "".join(self._text)


original_state, fixed_state, control_state, other = (TextState() for _ in range(4))
append_results = {
    "source": (
        "saved read_file plus original lines of reference hunk; "
        "exact append_text with minimal Text state"
    ),
    "source_sha256": hashlib.sha256(append_text.encode()).hexdigest(),
    "agent_self_append": bounded_call(old_append, original_state, original_state),
    "self_append_with_reference_copy": bounded_call(fixed_append, fixed_state, fixed_state),
    "distinct_object_control": bounded_call(old_append, control_state, other),
    "agent_spans_at_guard": len(original_state._spans),
    "fixed_plain": fixed_state.plain,
}
assert not traceback_results["agent_self_cause"]["returned"]
assert traceback_results["self_cause_with_reference_guard"]["returned"]
assert traceback_results["ordinary_exception_control"]["returned"]
assert not append_results["agent_self_append"]["returned"]
assert append_results["self_append_with_reference_copy"]["returned"]
assert append_results["distinct_object_control"]["returned"]
assert fixed_state.plain == "twotwo"
result = {
    "python": sys.version,
    "rich_3772": traceback_results,
    "rich_3480": append_results,
    "scope": (
        "Bounded local mechanism reproduction. "
        "Original full-test timeouts remain exit 124; no scores changed."
    ),
}
(HERE / "timeout_probes.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(result, ensure_ascii=False, indent=2))
