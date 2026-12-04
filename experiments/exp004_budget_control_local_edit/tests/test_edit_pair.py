"""Exercise observed calls and preserve the existing editor's rejection rules."""

import re
import sys

import pytest
import test_control as support
from test_call_interface import official_argument_parser
from test_control import CONFIG, CONTROL, EXP, git, invoke

repo = support.repo


def pair(root, monkeypatch, search, replacement, path="pkg/code.py", extra=()):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "control.py",
            "--op",
            "edit",
            "--path",
            path,
            "--search",
            search,
            "--replace",
            replacement,
            *extra,
        ],
    )
    return CONTROL.execute(root, CONFIG["control"], CONTROL.parse_cli, root.parent / "state")


def test_observed_version6_search_replace_call_executes(repo, monkeypatch):
    old = '            elif isinstance(fp, _SupportsRead) or hasattr(fp, "read"):'
    new = "            elif isinstance(fp, _SupportsRead):"
    code = (
        "def f(fp):\n    if True:\n        if True:\n            if False:\n                pass\n"
        + old
        + "\n                return fp\n"
    )
    target = repo / "src/requests/models.py"
    target.parent.mkdir(parents=True)
    target.write_text(code)
    git(repo, "add", "src")
    git(
        repo,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "commit",
        "-qm",
        "requests fixture",
    )
    # Same flags and payload as version 6's rejected CLI call, in a tiny repository.
    result = pair(repo, monkeypatch, old, new, "src/requests/models.py")
    assert result["status"] == "ok" and result["operation"] == 1
    assert target.read_text() == code.replace(old, new)
    assert result["state"]["body_changed"]
    assert invoke(repo, {"op": "status"})["operation"] == 2


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_pair_preserves_blank_lines_quotes_unicode_and_final_newline(repo, monkeypatch, newline):
    before = '\nvalue = {"漢字": "old"}\n\nnext_value = 3\n'
    (repo / "docs_src/example.py").write_text(before)
    after = '\nvalue = {"漢字": "quoted \\"value\\""}\n\nnext_value = 3\n'
    result = pair(
        repo,
        monkeypatch,
        before.replace("\n", newline),
        after.replace("\n", newline),
        "docs_src/example.py",
    )
    assert result["status"] == "ok"
    assert (repo / "docs_src/example.py").read_text() == after


def test_pair_empty_search_creates_and_empty_replace_deletes(repo, monkeypatch):
    result = pair(repo, monkeypatch, "", "value = 42\n", "pkg/new.py")
    assert result["status"] == "ok"
    assert (repo / "pkg/new.py").read_text() == "value = 42\n"
    result = pair(repo, monkeypatch, "value = 42\n", "", "pkg/new.py")
    assert result["status"] == "ok" and result["operation"] == 2
    assert (repo / "pkg/new.py").read_text() == ""


@pytest.mark.parametrize("case", ["ambiguous", "syntax", "protected", "delimiter", "mixed"])
def test_pair_rejections_leave_files_unchanged_and_consume_one_operation(repo, monkeypatch, case):
    path, old, new, extra = "pkg/code.py", "return 1", "return 2", ()
    if case == "ambiguous":
        (repo / path).write_text("x = 1\nx = 1\n")
        old, new = "x = 1", "x = 2"
    elif case == "syntax":
        new = "return ("
    elif case == "protected":
        path = "tests/test_code.py"
    elif case == "delimiter":
        new = "return 2\n=======\nother = 1"
    elif case == "mixed":
        extra = ("--blocks", "<<<<<<< SEARCH\nreturn 1\n=======\nreturn 3\n>>>>>>> REPLACE")
    before = {p: p.read_bytes() for p in repo.rglob("*.py")}
    result = pair(repo, monkeypatch, old, new, path, extra)
    assert result["status"] == "rejected" and result["operation"] == 1
    assert all(p.read_bytes() == value for p, value in before.items())
    assert invoke(repo, {"op": "status"})["operation"] == 2


@pytest.mark.parametrize(
    "args",
    [
        ["--op", "edit", "--path", "pkg/code.py", "--search", "return 1"],
        ["--op", "edit", "--path", "pkg/code.py", "--replace", "return 2"],
        ["--op", "status", "--search", "", "--replace", ""],
        ["--op", "edit", "--search", "x", "--replace", "y", "--replace", "z"],
    ],
)
def test_pair_malformed_flags_are_rejected_and_counted(repo, monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["control.py", *args])
    result = CONTROL.execute(repo, CONFIG["control"], CONTROL.parse_cli, repo.parent / "state")
    assert result["status"] == "rejected" and result["operation"] == 1
    assert git(repo, "status", "--porcelain").stdout == b""


def test_every_native_example_has_complete_outer_strings_and_valid_cli(monkeypatch):
    parser = official_argument_parser()

    def unexpected_array(*args, **kwargs):
        raise AssertionError("Text requests must not invoke array parsing")

    monkeypatch.setitem(parser.__globals__, "_parse_gemma4_array", unexpected_array)
    examples = []
    for content in (CONFIG["candidate"]["instruction"], (EXP / "skill/SKILL.md").read_text()):
        examples.extend(
            re.findall(r"```text\ncall:run_skill_script\{(.*?)\}\n```", content, re.DOTALL)
        )
    assert len(examples) >= 8
    operations = set()
    for raw in examples:
        parsed = parser(raw)
        assert set(parsed) == {"skill_name", "file_path", "args"}
        assert parsed["skill_name"] == "budget-control" and parsed["file_path"] == "control.py"
        assert set(parsed["args"]) == {"request"}
        assert isinstance(parsed["args"]["request"], str)
        monkeypatch.setattr(sys, "argv", ["control.py", "--request", parsed["args"]["request"]])
        request = CONTROL.parse_cli()
        operations.add(CONTROL.validate_request(request))
    assert operations == {"find_files", "search", "read", "edit", "syntax", "test", "status"}
