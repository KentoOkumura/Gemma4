"""Prepare the authorized string-array interface without changing execution logic."""

import json
import zipfile
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
path = EXP / "config.yaml"
config = yaml.safe_load(path.read_text())
assert config["comparison"]["revision"] == "v4"
with zipfile.ZipFile(EXP / "assets/execution_flat_call_diagnostic_v1_source.zip") as archive:
    assert yaml.safe_load(archive.read("config.yaml")) == config
    for name in ("skill/SKILL.md", "skill/scripts/control.py", "skill/assets/editor.py", "raw_call_capture.py"):
        assert archive.read(name) == (EXP / name).read_bytes(), name


def call(values):
    return json.dumps({"skill_name": "budget-control", "file_path": "scripts/control.py", "args": values}, ensure_ascii=False, separators=(",", ":"))


read_example = call(["--op", "read", "--path", "package/file.py", "--start", "1", "--end", "100"])
workflow = config["candidate"]["instruction"].split("Locate the relevant files,", 1)[1]
config["candidate"]["instruction"] = '''You are an expert autonomous software engineer. Fix the reported issue with a minimal precise source change.

Start by calling load_skill with {"skill_name":"budget-control"}.
Use run_skill_script for every repository operation. Its complete arguments have three top-level keys:
''' + read_example + '''

The skill_name value is exactly "budget-control". The file_path value is exactly "scripts/control.py".
args is a list of strings containing alternating option names and values. All values, including line numbers, are strings. Do not use an object inside args.
Keep the two fixed string values separate from args and from each other. Use ordinary string values with no decorative punctuation, and close every string, list and object.
Choose the needed operation from the complete examples in the skill instructions. If a call reports missing arguments or an unknown skill/script, rebuild the entire call using this complete structure and the exact fixed values.

Locate the relevant files,''' + workflow
config["comparison"]["revision"] = "v5"
config["runtime"]["raw_call_diagnostic"].update(
    id="requests_7505_array_args_v1",
    output_dir="artifacts/diagnostics/requests_7505_array_args_v1",
    parent_generation_revision="v4",
    generation_revision="v5",
    purpose="verify_array_operation_arguments_with_official_skill_toolset",
)
config["candidate"]["call_interface"].update(
    revision="array_operation_args_v1", args_type="array_of_strings",
)
skill_path = EXP / "skill/SKILL.md"
previous = skill_path.read_text()
tail = previous[previous.index("Use only repository-relative paths."):]
intro = '''---
name: budget-control
description: Search, read, locally edit, compile, and run one existing targeted test within the task budget.
---

Call run_skill_script with exactly three top-level keys: skill_name, file_path, args.
The complete string value of skill_name is "budget-control".
The complete string value of file_path is "scripts/control.py".
args is a list of strings: alternate each option name with its value.
Keep skill_name and file_path outside this list. Close each string, list and object.
Use ordinary string values with no decorative punctuation.
Use only the complete call forms below. Change operation values as needed;
keep the two fixed outer values unchanged. Do not put an object inside args.
For a missing argument or unknown skill/script error, rebuild the complete call
with the exact fixed outer strings and the intended argument list.
Do not use positional_args, short_options, or another skill/script.
Every invocation reaching the script consumes one operation, including rejected requests.

'''
examples = [
    ("Find at most 40 repository paths.", ["--op", "find_files", "--pattern", "**/*name*.py"]),
    ("Search for at most 20 literal matches.", ["--op", "search", "--pattern", "**/*.py", "--text", "identifier"]),
    ("Read one exact file, at most 200 lines and 12000 characters. Line numbers are strings in args.", ["--op", "read", "--path", "package/file.py", "--start", "1", "--end", "100"]),
    ("Edit one file using checked SEARCH/REPLACE blocks. Empty SEARCH creates a file. Preserve indentation; no line numbers. A rejected edit leaves the file unchanged.", ["--op", "edit", "--path", "package/file.py", "--blocks", "<<<<<<< SEARCH\nexact existing lines\n=======\nreplacement lines\n>>>>>>> REPLACE\n"]),
    ("Compile one changed Python file without importing it.", ["--op", "syntax", "--path", "package/file.py"]),
    ("Run one unchanged existing pytest file or node with fixed arguments.", ["--op", "test", "--runner", "pytest", "--target", "tests/test_file.py::test_method"]),
    ("Run one existing unittest module, class, or method.", ["--op", "test", "--runner", "unittest", "--target", "tests.test_file.TestClass.test_method"]),
    ("Inspect counters, source changes, changed files and the read-only diff.", ["--op", "status"]),
]
skill_path.write_text(intro + "\n".join(description + "\n\n```json\n" + call(values) + "\n```\n" for description, values in examples) + "\n" + tail)
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print("Configured array args v5; one requests_7505 attempt; execution logic unchanged.")
