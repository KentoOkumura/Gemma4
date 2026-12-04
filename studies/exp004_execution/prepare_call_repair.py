"""Configure the authorized repair of the two observed interface failures."""

import zipfile
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
assert config["comparison"]["revision"] == "v5"
with zipfile.ZipFile(EXP / "assets/execution_array_call_diagnostic_v1_source.zip") as archive:
    assert yaml.safe_load(archive.read("config.yaml")) == config
    for name in ("skill/SKILL.md", "skill/assets/editor.py", "raw_call_capture.py"):
        assert archive.read(name) == (EXP / name).read_bytes()


def call(values):
    quote = '<|"|>'
    args = ",".join(quote + value + quote for value in values)
    return (
        f"call:run_skill_script{{skill_name:{quote}budget-control{quote},"
        f"file_path:{quote}control.py{quote},args:[{args}]}}"
    )


read_example = call(["--op", "read", "--path", "package/file.py", "--start", "1", "--end", "100"])
interface = '''Use run_skill_script for every repository operation.
Emit the two fixed outer fields skill_name and file_path first, then the args list.
The complete fixed strings are budget-control and control.py.
Every string begins and ends with the same Gemma string delimiter <|"|>.
Close the file_path string before the comma introducing args. Keep Markdown punctuation outside tool calls.
args is a list of strings: alternate an option with its value, including line numbers as strings.
Here is a complete call in Gemma tool-call syntax:

''' + read_example + '''

Use the complete operation examples in the skill. Edit one file with --op edit, --path, --search and --replace.
If a call fails argument validation, rebuild all three outer fields and close each string, list and object.
'''
workflow = config["candidate"]["instruction"].split("Locate the relevant files,", 1)[1]
config["candidate"]["instruction"] = '''You are an expert autonomous software engineer. Fix the reported issue with a minimal precise source change.

Start by calling load_skill with {"skill_name":"budget-control"}.
''' + interface + "\nLocate the relevant files," + workflow
config["comparison"]["revision"] = "v6"
config["runtime"]["raw_call_diagnostic"].update(
    id="requests_7505_call_repair_v1",
    output_dir="artifacts/diagnostics/requests_7505_call_repair_v1",
    parent_generation_revision="v5", generation_revision="v6",
    purpose="verify_closed_fixed_strings_and_edit_option_pair",
)
config["candidate"]["call_interface"].update(
    revision="array_operation_args_v2", file_path="control.py",
    examples="gemma_native_complete_call", edit_form="search_replace_pair",
    legacy_blocks_accepted=True,
)
skill_path = EXP / "skill/SKILL.md"
previous = skill_path.read_text()
tail = previous[previous.index("Use only repository-relative paths."):]
tail = tail.replace("command options,\noperation arrays,", "extra shell options,\nbatches of operations,")
examples = [
    ("Find at most 40 repository paths.", ["--op", "find_files", "--pattern", "**/*name*.py"]),
    ("Search for at most 20 literal matches.", ["--op", "search", "--pattern", "**/*.py", "--text", "identifier"]),
    ("Read one exact file, at most 200 lines and 12000 characters. Both endpoints count towards the line limit.", ["--op", "read", "--path", "package/file.py", "--start", "1", "--end", "100"]),
    ("Edit one file. Copy exact current lines into --search and replacement lines into --replace. Preserve indentation and actual newlines; omit displayed line numbers. Empty search creates a file; empty replacement deletes matched lines. The existing editor checks the match and Python syntax before saving. Rejected edits leave the file unchanged.", ["--op", "edit", "--path", "package/file.py", "--search", "    return old_value", "--replace", "    return new_value"]),
    ("Compile one changed Python file without importing it.", ["--op", "syntax", "--path", "package/file.py"]),
    ("Run one unchanged existing pytest file or node with fixed arguments.", ["--op", "test", "--runner", "pytest", "--target", "tests/test_file.py::test_method"]),
    ("Run one existing unittest module, class, or method.", ["--op", "test", "--runner", "unittest", "--target", "tests.test_file.TestClass.test_method"]),
    ("Inspect counters, source changes, changed files and the read-only diff.", ["--op", "status"]),
]
skill_path.write_text(
    "---\nname: budget-control\ndescription: Search, read, locally edit, compile, and run one existing targeted test within the task budget.\n---\n\n"
    + interface
    + "\nEvery invocation reaching the script consumes one operation, including rejected requests.\n\n"
    + "\n\n".join(description + "\n\n" + call(values) for description, values in examples)
    + "\n\nThe --search/--replace pair is converted to one checked SEARCH/REPLACE block. A terminal newline ends the final line; other blank lines are preserved. For multiple blocks, the existing --blocks option remains available; use it alone, without --search or --replace.\n\n"
    + tail
)
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))

for name in ("test_call_interface.py", "test_raw_call_capture.py"):
    path = EXP / "tests" / name
    source = path.read_text().replace('"revision"] == "v5"', '"revision"] == "v6"')
    source = source.replace('== "requests_7505_array_args_v1"', '== "requests_7505_call_repair_v1"')
    if name == "test_raw_call_capture.py":
        source = source.replace(
            "# This revision changes only model instructions; execution logic stays byte-identical.",
            "# Only prompts and CLI normalization change; the editor and capture stay frozen.",
        ).replace("execution_flat_call_diagnostic_v1_source.zip", "execution_array_call_diagnostic_v1_source.zip")
        source = source.replace(
            'for name in ("skill/scripts/control.py", "skill/assets/editor.py", "raw_call_capture.py"):',
            'for name in ("skill/assets/editor.py", "raw_call_capture.py"):',
        )
    path.write_text(source)
print("Configured v6: fixed outer strings first, short script path, edit option pair.")
