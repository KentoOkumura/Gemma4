"""Reject the pinned Gemma4 array parser's non-advancing branch.

Keep the official parser's successful results and exception handling. Only the
branch that would append empty values forever is changed; no input is repaired.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
from pathlib import Path


class ParserNonProgressError(ValueError):
    """The official array parser reached a delimiter without consuming input."""


def install_progress_guard(parser_module, expected_sha256, record):
    source_path = Path(inspect.getfile(parser_module))
    source = source_path.read_bytes()
    if hashlib.sha256(source).hexdigest() != expected_sha256:
        raise RuntimeError("Parser progress guard requires the pinned parser source")
    if getattr(parser_module, "_exp004_progress_guard_installed", False):
        return

    tree = ast.parse(source, filename=str(source_path))
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_parse_gemma4_array"
    )
    target = ast.dump(ast.parse("items.append(_parse_gemma4_value(arr_str[val_start:i]))").body[0])

    class AddGuard(ast.NodeTransformer):
        matches = 0

        def visit_Expr(self, node):
            if ast.dump(node) != target:
                return node
            self.matches += 1
            guard = ast.parse(
                "if i == val_start:\n    _exp004_reject_parser_nonprogress(arr_str, i, partial)\n"
            ).body[0]
            for child in ast.walk(guard):
                if "lineno" in child._attributes:
                    ast.copy_location(child, node)
            return [guard, node]

    transformer = AddGuard()
    transformed = transformer.visit(function)
    if transformer.matches != 1:
        raise RuntimeError("Pinned array parser no longer has exactly one target branch")

    def reject(arr_str, index, partial):
        record(
            "parser_nonprogress",
            parser_function="_parse_gemma4_array",
            array_input=arr_str,
            index=index,
            partial=partial,
            parser_source_sha256=expected_sha256,
        )
        raise ParserNonProgressError(f"Gemma4 array parser made no progress at index {index}")

    tree = ast.fix_missing_locations(ast.Module(body=[transformed], type_ignores=[]))
    namespace = parser_module.__dict__
    namespace["_exp004_reject_parser_nonprogress"] = reject
    # The function retains the official module globals, including recursive calls.
    exec(compile(tree, str(source_path), "exec"), namespace)
    parser_module._exp004_progress_guard_installed = True
    record(
        "parser_progress_guard_installed",
        parser_source_sha256=expected_sha256,
        guard_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        guarded_function="_parse_gemma4_array",
    )
