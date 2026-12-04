"""One budgeted repository operation per official run_skill_script invocation."""

from __future__ import annotations

import ast
import configparser
import difflib
import fcntl
import fnmatch
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path, PurePosixPath

ASSETS = Path(__file__).resolve().parents[1] / "assets"
EXCLUDED = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".venv",
    "venv",
    "node_modules",
    ".tox",
    "build",
    "dist",
    ".g4edit",
    ".budget-control",
}
SCRATCH = re.compile(r"^(repro|scratch|tmp|verify)", re.I)
OPERATIONS = {"find_files", "search", "read", "edit", "syntax", "test", "status"}


class Rejected(ValueError):
    pass


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git(root, *args):
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
            "--no-pager",
            *args,
        ],
        cwd=root,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if result.returncode:
        raise Rejected("Git inspection failed: " + result.stderr.decode(errors="replace")[:500])
    return result.stdout


def workspace_root():
    # ADK materializes the skill and changes cwd; never identify the task by cwd.
    temporary = Path(os.environ.get("TMPDIR", tempfile.gettempdir())).resolve()
    candidates = [temporary.parent / "workspace", Path("/workspace")]
    for candidate in candidates:
        if candidate.is_dir() and (candidate / ".git").exists():
            root = Path(git(candidate, "rev-parse", "--show-toplevel").decode().strip()).resolve()
            if root == candidate.resolve():
                return root
    raise Rejected("Cannot identify official task workspace")


def excluded(path):
    parts = PurePosixPath(path).parts
    return any(
        part in EXCLUDED or part.startswith((".g4edit-", ".budget-control")) for part in parts
    )


def is_test(path):
    p = PurePosixPath(path)
    lower = [part.lower() for part in p.parts]
    return (
        any(part in {"test", "tests"} for part in lower[:-1])
        or p.name.lower() in {"conftest.py", "pytest.ini", "tox.ini"}
        or p.name.lower().startswith("test_")
        or p.name.lower().endswith(("_test.py", "_test.pyi"))
    )


def source_path(path):
    return (
        path.endswith((".py", ".pyi"))
        and not is_test(path)
        and not excluded(path)
        and not any(SCRATCH.match(part) for part in PurePosixPath(path).parts)
    )


def relative_name(value, pattern=False):
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 512
        or any(c in value for c in "\x00\r\n\\")
    ):
        raise Rejected("Expected one repository-relative path or pattern")
    p = PurePosixPath(value)
    if p.is_absolute() or ".." in p.parts or value.startswith("-") or excluded(value):
        raise Rejected("Path outside allowed repository files")
    if not pattern and any(c in value for c in "*?[]"):
        raise Rejected("Exact path required; globs are not accepted")
    return p.as_posix()


def safe_path(root, name, exists=True):
    name = relative_name(name)
    path = root / name
    current = root
    for part in PurePosixPath(name).parts:
        current /= part
        if current.is_symlink():
            raise Rejected("Symlink access is not allowed")
    if not path.resolve().is_relative_to(root) or excluded(name):
        raise Rejected("Path escapes repository")
    if exists and not path.is_file():
        raise Rejected("One existing regular file required")
    if path.exists() and not path.is_file():
        raise Rejected("Regular file required")
    return path


def atomic_json(path, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(raw)
    temporary.replace(path)


class Normalize(ast.NodeTransformer):
    def visit_Pass(self, node):
        return None

    def visit_Expr(self, node):
        try:
            ast.literal_eval(node.value)
            return None
        except (ValueError, TypeError):
            return self.generic_visit(node)

    def visit_FunctionDef(self, node):
        node = self.generic_visit(node)
        return node if node.body or node.decorator_list else None

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        node = self.generic_visit(node)
        return node if node.body or node.bases or node.decorator_list else None


def normalized_ast(raw):
    # Compile the original tree before stripping no-op expressions/docstrings.
    tree = ast.parse(raw)
    compile(tree, "<source>", "exec", dont_inherit=True)
    return ast.dump(Normalize().visit(tree), include_attributes=False)


def source_roots(root, tracked, commit):
    roots = set()

    def add(value):
        if isinstance(value, str) and value not in {"", "."}:
            try:
                roots.add(relative_name(value))
            except Rejected:
                pass

    if "pyproject.toml" in tracked:
        try:
            data = tomllib.loads(git(root, "show", f"{commit}:pyproject.toml").decode())
            tool = data.get("tool", {})
            setuptools = tool.get("setuptools", {})
            for value in setuptools.get("package-dir", {}).values():
                add(value)
            for value in (
                setuptools.get("packages", {}).get("find", {}).get("where", [])
                if isinstance(setuptools.get("packages"), dict)
                else []
            ):
                add(value)
            for package in tool.get("poetry", {}).get("packages", []):
                if isinstance(package, dict):
                    add(package.get("from"))
        except (ValueError, TypeError, AttributeError):
            pass
    if "setup.cfg" in tracked:
        try:
            cfg = configparser.ConfigParser(interpolation=None)
            cfg.read_string(git(root, "show", f"{commit}:setup.cfg").decode())
            for row in cfg.get("options", "package_dir", fallback="").splitlines():
                if "=" in row:
                    add(row.split("=", 1)[1].strip())
            for row in cfg.get("options.packages.find", "where", fallback="").splitlines():
                add(row.strip())
        except configparser.Error:
            pass
    if "setup.py" in tracked:
        try:
            tree = ast.parse(git(root, "show", f"{commit}:setup.py"))
            for node in ast.walk(tree):
                if isinstance(node, ast.keyword) and node.arg == "package_dir":
                    try:
                        value = ast.literal_eval(node.value)
                    except (ValueError, TypeError):
                        continue
                    if isinstance(value, dict):
                        for item in value.values():
                            add(item)
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"find_packages", "find_namespace_packages"}
                ):
                    for key in node.keywords:
                        if key.arg == "where" and isinstance(key.value, ast.Constant):
                            add(key.value.value)
        except (SyntaxError, ValueError):
            pass
    return sorted(roots)


def initial_state(root, commit, policy):
    tracked = git(root, "ls-tree", "-r", "--name-only", "-z", commit).decode().split("\0")
    tracked = [p for p in tracked if p]
    baseline, test_hashes = {}, {}
    for name in tracked:
        if source_path(name) or is_test(name):
            raw = git(root, "show", f"{commit}:{name}")
            if is_test(name):
                test_hashes[name] = digest(raw)
            else:
                try:
                    baseline[name] = normalized_ast(raw)
                except (SyntaxError, ValueError, TypeError):
                    baseline[name] = None
    return {
        "schema_version": 1,
        "identity": {
            "root": str(root),
            "initial_commit": commit,
            "policy_sha256": digest(json.dumps(policy, sort_keys=True).encode()),
        },
        "operations": 0,
        "events": [],
        "search_closed": False,
        "search_closed_at": None,
        "search_closed_without_edit": False,
        "extra_reads_used": 0,
        "first_body_edit_operation": None,
        "body_changed": False,
        "body_files": [],
        "baseline_ast": baseline,
        "test_hashes": test_hashes,
        "tracked": tracked,
        "package_dirs": sorted(
            {
                str(PurePosixPath(p).parent)
                for p in tracked
                if PurePosixPath(p).name == "__init__.py" and str(PurePosixPath(p).parent) != "."
            }
        ),
        "source_roots": source_roots(root, tracked, commit),
    }


def repository_files(root):
    files = []
    for parent, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            d for d in dirs if d not in EXCLUDED and not (Path(parent) / d).is_symlink()
        )
        for name in sorted(names):
            path = Path(parent) / name
            rel = path.relative_to(root).as_posix()
            if not path.is_symlink() and not excluded(rel) and path.is_file():
                files.append(rel)
    return sorted(files)


def changes(root, state):
    names = (
        git(
            root,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--name-only",
            "--no-renames",
            "-z",
            state["identity"]["initial_commit"],
            "--",
        )
        .decode()
        .split("\0")
    )
    new = git(root, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")
    return sorted({p for p in names + new if p and not excluded(p)})


def refresh_body(root, state):
    files = []
    for name in changes(root, state):
        if not source_path(name):
            continue
        try:
            path = safe_path(root, name)
            current = normalized_ast(path.read_bytes())
        except (Rejected, SyntaxError, ValueError, OSError):
            continue
        previous = state["baseline_ast"].get(name)
        if name in state["tracked"]:
            if current != previous:
                files.append(name)
        else:
            parents = [p.as_posix() for p in PurePosixPath(name).parents]
            allowed = name.startswith("docs_src/") or any(
                p in state["package_dirs"] or p in state["source_roots"] for p in parents
            )
            if allowed and current != ast.dump(
                ast.Module(body=[], type_ignores=[]), include_attributes=False
            ):
                files.append(name)
    state["body_files"], state["body_changed"] = files, bool(files)
    if files and state["first_body_edit_operation"] is None:
        state["first_body_edit_operation"] = state["operations"]


def transition(state, policy):
    if not state["search_closed"] and (
        state["operations"] >= policy["search_stop"]
        or state["operations"] >= policy["early_search_stop"]
        and not state["body_changed"]
    ):
        state["search_closed"] = True
        state["search_closed_at"] = state["operations"]
        state["search_closed_without_edit"] = not state["body_changed"]


def public_state(state, policy):
    allowed = sorted(OPERATIONS)
    if state["search_closed"]:
        allowed = [op for op in allowed if op not in {"find_files", "search"}]
    if state["search_closed_without_edit"] and not state["body_changed"]:
        allowed = [
            op
            for op in allowed
            if op != "test"
            and (op != "read" or state["extra_reads_used"] < policy["extra_pre_edit_reads"])
        ]
    if state["operations"] >= policy["submit_notice_operation"]:
        allowed = []
    return {
        key: state[key]
        for key in (
            "operations",
            "search_closed",
            "search_closed_at",
            "extra_reads_used",
            "body_changed",
            "body_files",
            "first_body_edit_operation",
        )
    } | {
        "remaining_budget_including_submit": max(0, policy["max_tool_calls"] - state["operations"]),
        "allowed_operations": allowed,
        "submit_next": state["operations"] >= policy["submit_notice_operation"],
    }


def validate_request(request):
    if not isinstance(request, dict) or request.get("op") not in OPERATIONS:
        raise Rejected("Expected one operation object")
    fields = {
        "find_files": {"pattern"},
        "search": {"pattern", "text"},
        "read": {"path", "start", "end"},
        "edit": {"path", "blocks"},
        "syntax": {"path"},
        "test": {"runner", "target"},
        "status": set(),
    }
    if set(request) != fields[request["op"]] | {"op"}:
        raise Rejected(
            "Missing/extra arguments; operation arrays and arbitrary options are forbidden"
        )
    return request["op"]


def run_test(root, state, request, policy):
    runner, target = request["runner"], request["target"]
    if runner not in {"pytest", "unittest"} or not isinstance(target, str) or len(target) > 512:
        raise Rejected("Expected pytest or unittest and one existing target")
    if runner == "pytest":
        name, *nodes = target.split("::")
        if any(
            not node or "\n" in node or "\x00" in node or "/" in node or "\\" in node
            for node in nodes
        ):
            raise Rejected("Invalid pytest node")
        relative_name(name)
        if not name.endswith(".py"):
            raise Rejected("One Python test file/node required")
        command = [sys.executable, "-m", "pytest", target, "-q"]
    else:
        if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", target) or target == "discover":
            raise Rejected("One dotted unittest test module/class/method required")
        components = target.split(".")
        candidates = ["/".join(components[:n]) + ".py" for n in range(len(components), 0, -1)]
        name = next(
            (n for n in candidates if n in state["test_hashes"] and n.endswith(".py")), None
        )
        if name is None:
            raise Rejected("Target is not an initial repository test")
        command = [sys.executable, "-m", "unittest", target]
    path = safe_path(root, name)
    if name not in state["test_hashes"] or digest(path.read_bytes()) != state["test_hashes"][name]:
        raise Rejected("Only unchanged initial test files may be executed")
    with tempfile.TemporaryFile() as log:
        started = time.perf_counter()
        try:
            process = subprocess.run(
                command,
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=policy["command_timeout_seconds"],
                check=False,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            )
            code, timeout = process.returncode, False
        except subprocess.TimeoutExpired:
            code, timeout = None, True
        log.seek(0, os.SEEK_END)
        size = log.tell()
        log.seek(max(0, size - policy["max_read_chars"]))
        output = log.read().decode(errors="replace")
    return {
        "command": command[1:],
        "exit_code": code,
        "timed_out": timeout,
        "seconds": time.perf_counter() - started,
        "output": output,
        "truncated": size > policy["max_read_chars"],
    }


def dispatch(root, state, request, policy):
    op = validate_request(request)
    if state["operations"] >= policy["max_tool_calls"]:
        raise Rejected("Reserve the final official operation for submit_patch")
    if state["search_closed"] and op in {"find_files", "search"}:
        raise Rejected("Broad search is closed permanently; use allowed operations")
    if state["search_closed_without_edit"] and not state["body_changed"]:
        if op == "test":
            raise Rejected("Run existing targeted tests after the source edit")
        if op == "read":
            if state["extra_reads_used"] >= policy["extra_pre_edit_reads"]:
                raise Rejected("Additional pre-edit reads exhausted")
            # Attempts at local reading also consume one of the two read slots.
            state["extra_reads_used"] += 1
    if op in {"find_files", "search"}:
        pattern = relative_name(request["pattern"], pattern=True)
        files = [
            p
            for p in repository_files(root)
            if fnmatch.fnmatchcase(p, pattern)
            or pattern.startswith("**/")
            and fnmatch.fnmatchcase(p, pattern[3:])
        ]
        if op == "find_files":
            return {
                "paths": files[: policy["max_file_matches"]],
                "truncated": len(files) > policy["max_file_matches"],
            }
        text = request["text"]
        if (
            not isinstance(text, str)
            or not text
            or any(c in text for c in "\x00\r\n")
            or len(text) > policy["max_read_chars"]
        ):
            raise Rejected("Search takes one nonempty literal string, no regex or shell")
        matches, chars, truncated = [], 0, False
        for name in files:
            try:
                with safe_path(root, name).open(encoding="utf-8") as handle:
                    for number, line in enumerate(handle, start=1):
                        if text not in line:
                            continue
                        shown = line.rstrip("\n")[: policy["max_read_chars"] - chars]
                        if (
                            len(matches) >= policy["max_search_matches"]
                            or chars + len(shown) >= policy["max_read_chars"]
                        ):
                            truncated = True
                            break
                        matches.append({"path": name, "line": number, "text": shown})
                        chars += len(shown)
                if truncated:
                    break
            except (UnicodeDecodeError, OSError):
                continue
        return {"matches": matches, "truncated": truncated}
    if op == "read":
        path = safe_path(root, request["path"])
        start, end = request["start"], request["end"]
        if (
            type(start) is not int
            or type(end) is not int
            or start < 1
            or end < start
            or end - start + 1 > policy["max_read_lines"]
        ):
            raise Rejected("Read requires an inclusive range within the configured line limit")
        rows, chars, truncated = [], 0, False
        with path.open(encoding="utf-8") as handle:
            for number, line in enumerate(handle, start=1):
                if number < start:
                    continue
                if number > end:
                    break
                row = f"{number}| {line.rstrip(chr(10))}"
                remaining = policy["max_read_chars"] - chars
                if len(row) + 1 > remaining:
                    rows.append(row[: max(0, remaining)])
                    truncated = True
                    break
                rows.append(row)
                chars += len(row) + 1
        return {"path": request["path"], "content": "\n".join(rows), "truncated": truncated}
    if op == "edit":
        name = relative_name(request["path"])
        safe_path(root, name, exists=False)
        if is_test(name) or any(SCRATCH.match(part) for part in PurePosixPath(name).parts):
            raise Rejected("Tests, helper scripts, and control files cannot be edited")
        blocks = request["blocks"]
        if not isinstance(blocks, str):
            raise Rejected("SEARCH/REPLACE blocks must be a string")
        spec = importlib.util.spec_from_file_location("_budget_editor", ASSETS / "editor.py")
        editor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(editor)
        cwd = Path.cwd()
        try:
            os.chdir(root)
            message, code = editor.run([name], blocks)
        except editor.NotApplied as error:
            raise Rejected(str(error)) from error
        finally:
            os.chdir(cwd)
        return {"message": message, "exit_code": code}
    if op == "syntax":
        name = relative_name(request["path"])
        if name not in changes(root, state) or not name.endswith((".py", ".pyi")):
            raise Rejected("Compile only a changed Python file")
        compile(safe_path(root, name).read_bytes(), name, "exec", dont_inherit=True)
        return {"path": name, "compiled": True}
    if op == "test":
        return run_test(root, state, request, policy)
    files = changes(root, state)
    diff = git(
        root,
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        "--no-renames",
        "-U2",
        state["identity"]["initial_commit"],
        "--",
    ).decode(errors="replace")
    for name in files:
        if name not in state["tracked"]:
            try:
                contents = safe_path(root, name).read_text()
                diff += "".join(
                    difflib.unified_diff(
                        [],
                        contents.splitlines(keepends=True),
                        fromfile="/dev/null",
                        tofile="b/" + name,
                    )
                )
            except (Rejected, OSError, UnicodeError):
                continue
    return {
        "changed_files": files,
        "diff": diff[: policy["max_read_chars"]],
        "truncated": len(diff) > policy["max_read_chars"],
    }


def execute(root, policy, request_factory, temporary_root=None):
    """Root/policy are supplied by the script, never by the agent request."""
    root = Path(root).resolve()
    commit = git(root, "rev-parse", "HEAD").decode().strip()
    store = (
        Path(temporary_root or tempfile.gettempdir())
        / "budget-control-state"
        / digest(str(root).encode())
    )
    store.mkdir(parents=True, exist_ok=True)
    if store.is_symlink():
        raise Rejected("Unsafe state directory")
    with (store / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = store / "state.json"
        if path.exists():
            state = json.loads(path.read_text())
            identity = {
                "root": str(root),
                "initial_commit": commit,
                "policy_sha256": digest(json.dumps(policy, sort_keys=True).encode()),
            }
            if (
                state.get("schema_version") != 1
                or state.get("identity") != identity
                or type(state.get("operations")) is not int
                or state["operations"] < 0
                or len(state.get("events", [])) != state["operations"]
            ):
                raise Rejected("Corrupt state or task/config/commit collision; refusing reset")
            if any(
                event.get("operation") != number for number, event in enumerate(state["events"], 1)
            ):
                raise Rejected("Corrupt operation history")
        else:
            if (store / "initialized").exists():
                raise Rejected("Previously initialized state is missing; refusing reset")
            state = initial_state(root, commit, policy)
            atomic_json(path, state)
            (store / "initialized").write_text(commit)
        refresh_body(root, state)
        transition(state, policy)
        state["operations"] += 1
        event = {"operation": state["operations"], "op": None, "status": "started"}
        state["events"].append(event)
        atomic_json(path, state)  # Count before parsing or executing any request.
        started = time.perf_counter()
        response = {"schema_version": 1, "operation": state["operations"]}
        try:
            request = request_factory()
            event["op"] = request.get("op") if isinstance(request, dict) else None
            response["result"] = dispatch(root, state, request, policy)
            event["status"] = "ok"
        except (
            Rejected,
            ValueError,
            TypeError,
            OSError,
            SyntaxError,
            subprocess.SubprocessError,
        ) as error:
            event.update(status="rejected", error=str(error))
            response["error"] = str(error)
        finally:
            refresh_body(root, state)
            transition(state, policy)
            event["seconds"] = time.perf_counter() - started
            event["body_changed"] = state["body_changed"]
            response.update(
                op=event["op"], status=event["status"], state=public_state(state, policy)
            )
            atomic_json(path, state)
        return response


def decode_request(raw):
    """Read JSON or the data-only dict representation used by the ADK wrapper."""
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        try:
            value = ast.literal_eval(raw)
        except (SyntaxError, ValueError, TypeError) as error:
            raise Rejected("request must contain one JSON-compatible operation object") from error

    def check(item):
        if type(item) is dict:
            if any(type(key) is not str for key in item):
                raise Rejected("Operation object keys must be strings")
            for child in item.values():
                check(child)
        elif type(item) is list:
            for child in item:
                check(child)
        elif item is not None and type(item) not in {str, int, float, bool}:
            raise Rejected("request accepts only JSON-compatible data")

    check(value)
    try:
        json.dumps(value, allow_nan=False)
    except (ValueError, TypeError) as error:
        raise Rejected("request accepts only finite JSON-compatible data") from error
    if type(value) is not dict:
        raise Rejected("Expected one operation object")
    return value


def text_edit_blocks(lines):
    """Reject text outside blocks instead of letting the editor ignore extra commands."""
    phase = "between"
    for line in lines:
        if phase == "between":
            if line == "<<<<<<< SEARCH":
                phase = "search"
            elif line:
                raise Rejected("Only SEARCH/REPLACE blocks may follow edit headers")
        elif phase == "search" and line == "=======":
            phase = "replace"
        elif phase == "replace" and line == ">>>>>>> REPLACE":
            phase = "between"
        elif line in {"<<<<<<< SEARCH", "=======", ">>>>>>> REPLACE"}:
            raise Rejected("Malformed SEARCH/REPLACE block")
    if phase != "between":
        raise Rejected("Incomplete SEARCH/REPLACE block")
    return "\n".join(lines) + "\n"


def decode_text_request(raw):
    """Decode one operation; keep SEARCH/REPLACE contents out of header parsing."""
    lines = raw.replace("\r\n", "\n").split("\n")
    if lines[-1] == "":
        lines.pop()
    if not lines or lines[0] not in OPERATIONS:
        raise Rejected("request must start with one operation name")
    request = {"op": lines[0]}
    allowed = {"pattern", "text", "path", "start", "end", "runner", "target"}
    for index, line in enumerate(lines[1:], start=1):
        if line == "<<<<<<< SEARCH" and request["op"] == "edit":
            request["blocks"] = text_edit_blocks(lines[index:])
            break
        key, separator, value = line.partition("=")
        if not separator or key not in allowed or key in request:
            raise Rejected("Expected one unique key=value header: " + line)
        if key in {"start", "end"}:
            if not re.fullmatch(r"[0-9]+", value):
                raise Rejected(key + " must be an integer line number")
            value = int(value)
        request[key] = value
    validate_request(request)
    return request


def parse_cli():
    arguments = sys.argv[1:]
    # Retain old recorded calls without allowing mixed or additional options.
    if len(arguments) == 2 and arguments[0] == "--request":
        raw = arguments[1]
        if raw.lstrip().startswith("{"):
            return decode_request(raw)
        return decode_text_request(raw)
    if not arguments or len(arguments) % 2:
        raise Rejected("Pass one operation as named option/value pairs in args")
    allowed = {
        "op",
        "pattern",
        "text",
        "path",
        "start",
        "end",
        "blocks",
        "runner",
        "target",
        "search",
        "replace",
    }
    request = {}
    for option, value in zip(arguments[::2], arguments[1::2], strict=True):
        key = option.removeprefix("--")
        if not option.startswith("--") or key not in allowed or key in request:
            raise Rejected("Unknown or duplicate operation option: " + option)
        if key in {"start", "end"}:
            if not re.fullmatch(r"[0-9]+", value):
                raise Rejected(key + " must be an integer line number")
            value = int(value)
        request[key] = value
    if "search" in request or "replace" in request:
        if (
            request.get("op") != "edit"
            or not {"search", "replace"} <= request.keys()
            or "blocks" in request
        ):
            raise Rejected("Use --search and --replace together for edit, without --blocks")
        sections = []
        for key in ("search", "replace"):
            lines = request.pop(key).replace("\r\n", "\n").split("\n")
            # A final newline terminates the last line; preserve other blank lines.
            if lines[-1] == "":
                lines.pop()
            if any(
                re.fullmatch(r"\s*(?:<{5,9} ?SEARCH|=======|>{5,9} ?REPLACE)\s*", line)
                for line in lines
            ):
                raise Rejected("Edit text contains a SEARCH/REPLACE block delimiter")
            sections.append(lines)
        request["blocks"] = "\n".join(
            ["<<<<<<< SEARCH", *sections[0], "=======", *sections[1], ">>>>>>> REPLACE", ""]
        )
    return request


def main():
    try:
        policy = json.loads((ASSETS / "policy.json").read_text())
        response = execute(workspace_root(), policy, parse_cli)
    except Exception as error:
        response = {"schema_version": 1, "status": "fatal", "error": str(error)}
    print(json.dumps({"budget_control": response}, ensure_ascii=False))


if __name__ == "__main__":
    main()
