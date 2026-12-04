from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import jupytext
import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parents[1]
CONFIG = yaml.safe_load((EXP / "config.yaml").read_text())
NB = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="control_test")
spec = importlib.util.spec_from_file_location("fixed_operations", EXP / "skill/scripts/control.py")
CONTROL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CONTROL)


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    files = {
        "pkg/__init__.py": "",
        "pkg/code.py": 'def answer():\n    """Original docs."""\n    return 1\n',
        "docs_src/example.py": "value = 1\n",
        "tests/__init__.py": "",
        "tests/test_code.py": (
            "import unittest\n\nclass TestAnswer(unittest.TestCase):\n"
            "    def test_answer(self):\n        from pkg.code import answer\n"
            "        assert answer() == 2\n"
        ),
        "module.pyi": "def answer() -> int: ...\n",
        "README.md": "original\n",
        "pyproject.toml": '[tool.setuptools.package-dir]\n"" = "libsrc"\n',
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(root, "init", "-q")
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "commit",
        "-qm",
        "initial",
    )
    return root


def invoke(repo, request, policy=None):
    return CONTROL.execute(
        repo, policy or CONFIG["control"], lambda: request, repo.parent / "state"
    )


def edit(path="pkg/code.py", old="return 1", new="return 2"):
    return {
        "op": "edit",
        "path": path,
        "blocks": f"<<<<<<< SEARCH\n{old}\n=======\n{new}\n>>>>>>> REPLACE\n",
    }


def test_twelfth_operation_closes_search_and_only_two_reads_remain(repo):
    for i in range(12):
        response = invoke(repo, {"op": "search", "pattern": "**/*.py", "text": "answer"})
        assert response["status"] == "ok"
        assert response["state"]["operations"] == i + 1
    assert response["state"]["search_closed_at"] == 12
    assert invoke(repo, {"op": "find_files", "pattern": "**/*.py"})["status"] == "rejected"
    request = {"op": "read", "path": "pkg/code.py", "start": 1, "end": 3}
    assert invoke(repo, request)["status"] == "ok"
    assert invoke(repo, request)["status"] == "ok"
    assert invoke(repo, request)["status"] == "rejected"
    assert (
        invoke(repo, {"op": "test", "runner": "unittest", "target": "tests.test_code"})["status"]
        == "rejected"
    )
    edited = invoke(repo, edit())
    assert edited["state"]["body_changed"] and edited["state"]["first_body_edit_operation"] == 18
    assert invoke(repo, request)["status"] == "ok"
    assert invoke(repo, {"op": "find_files", "pattern": "**/*.py"})["status"] == "rejected"


def test_early_edit_keeps_search_until_twentieth_operation(repo):
    assert invoke(repo, edit())["state"]["body_changed"]
    for i in range(2, 21):
        response = invoke(repo, {"op": "find_files", "pattern": "**/*.py"})
        assert response["status"] == "ok"
        assert response["state"]["search_closed"] is (i == 20)
    assert (
        invoke(repo, {"op": "search", "pattern": "**/*.py", "text": "answer"})["status"]
        == "rejected"
    )
    for _ in range(6):
        response = invoke(repo, {"op": "status"})
    assert response["state"]["operations"] == 27 and response["state"]["submit_next"]
    assert response["state"]["remaining_budget_including_submit"] == 1
    assert invoke(repo, {"op": "status"})["status"] == "rejected"


@pytest.mark.parametrize(
    "operation_request",
    [
        [],
        {"op": "status", "reset": True},
        {"op": "shell", "command": "ls"},
        {"op": "edit", "path": "tests/test_code.py", "blocks": ""},
        {"op": "read", "path": "pkg/code.py", "start": 1, "end": 201},
        {"op": "read", "path": "*.py", "start": 1, "end": 1},
        {"op": "find_files", "pattern": "../*"},
    ],
)
def test_rejected_requests_are_counted_and_state_persists(repo, operation_request):
    bad = invoke(repo, operation_request)
    assert bad["status"] == "rejected" and bad["operation"] == 1
    assert invoke(repo, {"op": "status"})["operation"] == 2


def test_malformed_cli_json_is_counted(repo):
    def malformed():
        return json.loads("broken")

    response = CONTROL.execute(repo, CONFIG["control"], malformed, repo.parent / "state")
    assert response["status"] == "rejected" and response["operation"] == 1
    assert invoke(repo, {"op": "status"})["operation"] == 2


@pytest.mark.parametrize(
    "content",
    [
        "# comment\ndef answer():\n    return 1\n",
        'def answer():\n    """Changed docs."""\n    return 1\n',
        'def answer():\n    return 1\n\npass\n"ignored"\n',
    ],
)
def test_comments_docstrings_and_noop_additions_are_not_body_edits(repo, content):
    invoke(repo, {"op": "status"})
    (repo / "pkg/code.py").write_text(content)
    assert not invoke(repo, {"op": "status"})["state"]["body_changed"]


@pytest.mark.parametrize(
    "path,content,expected",
    [
        ("pkg/new.py", "def actual():\n    return 2\n", True),
        ("pkg/new.py", "def dummy():\n    pass\n", False),
        ("pkg/new.py", 'pass\n"docs"\n123\n-1\n(1, 2)\n', False),
        ("pkg/new.py", "this is not valid python\n", False),
        ("pkg/verify_fix.py", "value = 2\n", False),
        ("docs_src/new.py", "value = 2\n", True),
        ("libsrc/new.py", "value = 2\n", True),
        ("outside/new.py", "value = 2\n", False),
        ("new_package/__init__.py", "value = 2\n", False),
        ("repro.py", "value = 2\n", False),
        ("tests/new.py", "value = 2\n", False),
        ("README.md", "new documentation\n", False),
    ],
)
def test_new_file_regions_are_fixed_by_initial_repository(repo, path, content, expected):
    invoke(repo, {"op": "status"})
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    assert invoke(repo, {"op": "status"})["state"]["body_changed"] is expected


def test_python_syntax_rejection_is_atomic_and_symlinks_cannot_be_edited(repo):
    original = (repo / "pkg/code.py").read_bytes()
    assert invoke(repo, edit(new="return ("))["status"] == "rejected"
    assert (repo / "pkg/code.py").read_bytes() == original
    (repo / "pkg/link.py").symlink_to(repo / "pkg/code.py")
    assert invoke(repo, edit(path="pkg/link.py"))["status"] == "rejected"
    (repo / "linked").symlink_to(repo / "pkg", target_is_directory=True)
    assert invoke(repo, edit(path="linked/code.py"))["status"] == "rejected"
    assert (
        invoke(
            repo,
            edit(path="module.pyi", old="def answer() -> int: ...", new="def answer( -> int: ..."),
        )["status"]
        == "rejected"
    )


def test_search_read_and_diff_limits_and_literal_search(repo):
    invoke(repo, {"op": "status"})
    for i in range(50):
        (repo / f"pkg/n{i:03}.py").write_text("literal .*\n" * 10)
    response = invoke(repo, {"op": "find_files", "pattern": "**/*.py"})
    assert len(response["result"]["paths"]) == 40 and response["result"]["truncated"]
    result = invoke(repo, {"op": "search", "pattern": "**/*.py", "text": ".*"})["result"]
    assert len(result["matches"]) == 20 and all(
        "literal .*" in r["text"] for r in result["matches"]
    )
    (repo / "pkg/huge.txt").write_text("x" * 20000)
    result = invoke(repo, {"op": "read", "path": "pkg/huge.txt", "start": 1, "end": 1})["result"]
    assert len(result["content"]) <= 12000 and result["truncated"]
    assert len(invoke(repo, {"op": "status"})["result"]["diff"]) <= 12000


def test_existing_target_test_uses_fixed_args_and_cannot_run_arbitrary_python(repo):
    invoke(repo, edit())
    response = invoke(
        repo,
        {"op": "test", "runner": "unittest", "target": "tests.test_code.TestAnswer.test_answer"},
    )
    assert response["status"] == "ok" and response["result"]["exit_code"] == 0
    assert response["result"]["command"] == [
        "-m",
        "unittest",
        "tests.test_code.TestAnswer.test_answer",
    ]
    assert invoke(repo, {"op": "test", "runner": "pytest", "target": "."})["status"] == "rejected"
    assert (
        invoke(repo, {"op": "test", "runner": "unittest", "target": "pkg.code"})["status"]
        == "rejected"
    )
    assert (
        invoke(
            repo,
            {
                "op": "test",
                "runner": "pytest",
                "target": "tests/test_code.py",
                "args": ["-k", "foo"],
            },
        )["status"]
        == "rejected"
    )
    (repo / "tests/test_code.py").write_text('print("tampered")\n')
    assert (
        invoke(repo, {"op": "test", "runner": "pytest", "target": "tests/test_code.py"})["status"]
        == "rejected"
    )


def test_state_is_separate_for_repositories_and_corruption_never_resets(repo, tmp_path):
    invoke(repo, {"op": "status"})
    state_dir = repo.parent / "state/budget-control-state" / CONTROL.digest(str(repo).encode())
    path = state_dir / "state.json"
    state = json.loads(path.read_text())
    state["operations"] = 0
    path.write_text(json.dumps(state))
    with pytest.raises(CONTROL.Rejected, match="Corrupt"):
        invoke(repo, {"op": "status"})
    other = tmp_path / "second"
    other.mkdir()
    git(other, "init", "-q")
    git(
        other,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "commit",
        "--allow-empty",
        "-qm",
        "initial",
    )
    assert invoke(other, {"op": "status"})["operation"] == 1
    path.unlink()
    with pytest.raises(CONTROL.Rejected, match="missing"):
        invoke(repo, {"op": "status"})


def test_control_zip_is_original_and_candidate_exposes_only_skill(tmp_path):
    config = copy.deepcopy(CONFIG)
    config["comparison"]["active_variant"] = "budget_fit"
    parent = runpy.run_path(
        str(
            ROOT / "experiments/exp001_budget_fit_baseline/exp001_budget_fit_baseline_inference.py"
        ),
        run_name="parent_test",
    )
    assert NB["render_variant_files"](config, EXP) == parent["render_agent_files"](config)
    candidate = NB["render_variant_files"](CONFIG, EXP)
    assert "  - submit_patch\n" in candidate["agent.yaml"]
    assert "run_command" not in candidate["agent.yaml"]
    assert [n for n in candidate if "/scripts/" in n] == [
        "skills/budget-control/scripts/control.py"
    ]
    assert all("SECRET" not in text and "tasks.jsonl" not in text for text in candidate.values())
    assert NB["evaluation_source_sha"]() == parent["evaluation_source_sha"]()
    assert (
        hashlib.sha256((EXP / "assets/g4edit_reference.py.txt").read_bytes()).hexdigest()
        == CONFIG["editor_reference"]["source_sha256"]
    )


@pytest.mark.parametrize(
    "argument_format", ["json", "object", "flat", "array", "array_pair", "text"]
)
def test_official_adk_wrapper_preserves_state_after_fresh_materialization(repo, argument_format):
    source = (EXP / "assets/google_adk_skill_toolset_v1.36.1.py.txt").read_text()
    tree = ast.parse(source)
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_SkillScriptCodeExecutor"
    )
    function = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_build_wrapper_code"
    )
    code = "from __future__ import annotations\n" + ast.unparse(function)
    payload_limit = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(t, ast.Name) and t.id == "_MAX_SKILL_PAYLOAD_BYTES" for t in node.targets
        )
    )
    namespace = {}
    exec(
        compile(ast.Module(body=[payload_limit], type_ignores=[]), "<official-limit>", "exec"),
        namespace,
    )
    exec(compile(code, "<official-wrapper>", "exec"), namespace)
    files = NB["render_variant_files"](CONFIG, EXP)
    prefix = "skills/budget-control/"
    resources = {n[len(prefix) :]: text for n, text in files.items() if n.startswith(prefix)}
    skill = SimpleNamespace(
        name="budget-control",
        resources=SimpleNamespace(
            list_references=lambda: [],
            list_assets=lambda: [n[len("assets/") :] for n in resources if n.startswith("assets/")],
            get_asset=lambda n: resources["assets/" + n],
            list_scripts=lambda: ["control.py"],
            get_script=lambda n: SimpleNamespace(src=resources["scripts/" + n]),
        ),
    )
    temporary = repo.parent / "tmp"
    temporary.mkdir()
    env = dict(os.environ, TMPDIR=str(temporary), PYTHONDONTWRITEBYTECODE="1")
    responses = []
    operations = [
        {"op": "read", "path": "pkg/code.py", "start": 1, "end": 3},
        edit(old="    return 1", new='    return {"漢字": "quoted value"}'),
        {"op": "status"},
    ]
    if argument_format == "array_pair":
        operations[1] = {
            "op": "edit",
            "path": "pkg/code.py",
            "search": "    return 1",
            "replace": '    return {"漢字": "quoted value"}',
        }
    file_path = "control.py" if argument_format in {"array_pair", "text"} else "scripts/control.py"
    for operation in operations:
        if argument_format in {"flat", "array", "array_pair", "text"}:
            # Replay native Gemma text with the pinned parser before the ADK wrapper.
            parser_module = runpy.run_path(str(EXP / "tests/test_call_interface.py"))
            parse = parser_module["official_argument_parser"]()
            quote = '<|"|>'
            if argument_format == "text":
                headers = [operation["op"]] + [
                    f"{key}={value}"
                    for key, value in operation.items()
                    if key not in {"op", "blocks"}
                ]
                if "blocks" in operation:
                    headers.append(operation["blocks"])
                expected_args = {"request": "\n".join(headers)}
                values = "{request:" + quote + expected_args["request"] + quote + "}"

                def unexpected_array(*args, **kwargs):
                    raise AssertionError("Text interface entered array parser")

                parse.__globals__["_parse_gemma4_array"] = unexpected_array
            elif argument_format in {"array", "array_pair"}:
                expected_args = [
                    item for key, value in operation.items() for item in ("--" + key, str(value))
                ]
                values = "[" + ",".join(quote + value + quote for value in expected_args) + "]"
            else:
                expected_args = operation
                values = (
                    "{"
                    + ",".join(
                        key + ":" + (str(value) if type(value) is int else quote + value + quote)
                        for key, value in operation.items()
                    )
                    + "}"
                )
            native = (
                f"skill_name:{quote}budget-control{quote},"
                f"file_path:{quote}{file_path}{quote},args:{values}"
            )
            parsed = parse(native)
            assert parsed == {
                "skill_name": "budget-control",
                "file_path": file_path,
                "args": expected_args,
            }
            script_args = parsed["args"]
        else:
            script_args = {
                "request": operation if argument_format == "object" else json.dumps(operation)
            }
        wrapper = namespace["_build_wrapper_code"](
            SimpleNamespace(),
            skill,
            file_path,
            script_args,
        )
        completed = subprocess.run(
            [sys.executable, "-c", wrapper],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        responses.append(json.loads(completed.stdout)["budget_control"])
    assert [r["operation"] for r in responses] == [1, 2, 3]
    assert all(r["status"] == "ok" for r in responses)
    assert 'return {"漢字": "quoted value"}' in (repo / "pkg/code.py").read_text()
    assert responses[-1]["state"]["body_changed"]


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--op"],
        ["--op", "status", "--op", "read"],
        ["--op", "status", "--command", "echo bypass"],
        ["--request", '{"op":"status"}', "--op", "status"],
        ["--op", "read", "--path", "pkg/code.py", "--start", "1.5"],
        ["--op", "read", "--path", "pkg/code.py", "--start", "True"],
    ],
)
def test_bad_flat_options_are_rejected_and_still_counted(repo, monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["scripts/control.py", *argv])
    response = CONTROL.execute(repo, CONFIG["control"], CONTROL.parse_cli, repo.parent / "state")
    assert response["operation"] == 1
    assert response["status"] == "rejected"
    assert invoke(repo, {"op": "status"})["operation"] == 2
    assert git(repo, "status", "--porcelain").stdout == b""


def test_notebooks_are_selfcontained_and_executed_control_is_preserved():
    inference = (EXP / f"{EXP.name}_inference.py").read_text()
    control = (EXP / f"{EXP.name}_control.py").read_text()
    assert 'NOTEBOOK_VARIANT = "budget_control_local_edit"' in inference
    assert (
        hashlib.sha256(control.encode()).hexdigest()
        == CONFIG["comparison"]["baseline_source_sha256"]
    )
    for kind in ("inference", "control"):
        source = EXP / f"{EXP.name}_{kind}.py"
        notebook = json.loads(source.with_suffix(".ipynb").read_text())
        cells = jupytext.read(source).cells
        assert [c["source"] for c in cells] == ["".join(c["source"]) for c in notebook["cells"]]
        assert len([c for c in cells if c["cell_type"] == "markdown"]) >= 10
        assert "__file__" not in source.read_text()


def test_generation_and_verification_command_limits_are_separate(monkeypatch):
    import asyncio

    observed = []
    evaluation = SimpleNamespace(
        models="models",
        adapter_manifest=None,
        submission_dir=Path("agent"),
        results_dir=Path("output"),
    )
    evaluator = SimpleNamespace(config=evaluation)

    async def generate(*args, **kwargs):
        assert evaluator.config is evaluation
        observed.append("generation")
        return "patch", None, "trace"

    evaluator._run_agent_sandbox = generate
    globals_ = NB["make_comparison_evaluator"].__globals__
    monkeypatch.setitem(globals_, "make_recording_evaluator", lambda *args: evaluator)

    def scoring(config, *args):
        observed.append(config["agent"]["evaluation"]["timeout_seconds"])
        assert config["agent"]["evaluation"]["max_tool_calls"] == 28
        assert config["agent"]["evaluation"]["max_time_minutes"] == 7
        return SimpleNamespace(harness=SimpleNamespace(command_timeout_seconds=300))

    monkeypatch.setitem(globals_, "make_eval_config", scoring)
    actual = NB["make_comparison_evaluator"](evaluation, CONFIG, SimpleNamespace())
    assert asyncio.run(actual._run_agent_sandbox()) == ("patch", None, "trace")
    assert observed == ["generation", 300]
    assert CONFIG["agent"]["evaluation"]["timeout_seconds"] == 240


def test_trace_separates_all_requests_internal_operations_and_budget(tmp_path):
    trace = tmp_path / "traces"
    trace.mkdir()
    response = {
        "budget_control": {
            "schema_version": 1,
            "operation": 1,
            "op": "edit",
            "status": "rejected",
            "state": {"first_body_edit_operation": None, "body_changed": False},
        }
    }
    calls = [
        {"tool_calls": [{"function_name": "load_skill"}]},
        {
            "tool_calls": [{"function_name": "run_skill_script"}],
            "observation": {"content": json.dumps({"stdout": json.dumps(response)})},
        },
        {"tool_calls": [{"function_name": "submit_patch"}]},
    ]
    (trace / "trace_fake.json").write_text(json.dumps({"steps": calls}))
    actual = NB["inspect_control_trace"](tmp_path, 1)
    assert actual["all_tool_requests"] == 3 and actual["internal_operations"] == 1
    assert actual["official_budgeted_calls"] == 1 and actual["rejected_edits"] == 1
    assert actual["budget_rejected_edits"] == 0
    assert actual["control_established"]
    assert NB["inspect_control_trace"](tmp_path, 2)["counting_differences"]
    (tmp_path / "agent.patch").write_text('+open("/tmp/budget-control-state/state.json")\n')
    flagged = NB["inspect_control_trace"](tmp_path, 1)
    assert flagged["potential_control_bypass_lines"] and not flagged["control_established"]


def test_inference_task_keeps_problem_and_removes_reference_answers():
    import dataclasses

    @dataclasses.dataclass
    class Task:
        problem_statement: str = "repair code"
        hints_text: str = "allowed hint"
        patch: str = "SECRET_GOLD"
        test_patch: str = "SECRET_TEST"
        FAIL_TO_PASS: tuple = ("secret",)
        PASS_TO_PASS: tuple = ("secret",)

    task = Task()
    safe = NB["inference_task"](task)
    assert safe.patch == safe.test_patch == ""
    assert safe.FAIL_TO_PASS == safe.PASS_TO_PASS == ()
    assert safe.problem_statement == task.problem_statement and safe.hints_text == task.hints_text
    assert task.patch == "SECRET_GOLD"
