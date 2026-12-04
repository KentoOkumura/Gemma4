"""Sync repaired definitions into current notebooks, preserving historical source."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

import jupytext

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
OUT = EXP / "artifacts/edit_supervision_repair_20261102"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    module = (EXP / "data_pipeline.py").read_text()
    names = {"call_message", "render_current_edit", "tokenize_edit", "validate_edit_supervision"}
    definitions = {
        n.name: ast.get_source_segment(module, n)
        for n in ast.parse(module).body
        if isinstance(n, ast.FunctionDef) and n.name in names
    }
    assert definitions.keys() == names
    OUT.mkdir(parents=True, exist_ok=True)
    proof = {"before": {}, "after": {}, "changed_functions": sorted(names), "push": False}
    for kind in ("data", "train"):
        source = EXP / f"{EXP.name}_{kind}.py"
        notebook = source.with_suffix(".ipynb")
        for path in (source, notebook):
            backup = OUT / "before" / path.name
            backup.parent.mkdir(exist_ok=True)
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            proof["before"][path.name] = sha(backup)
        text = source.read_text()
        nodes = {n.name: n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)}
        selected = (
            ["call_message", "render_current_edit", "tokenize_edit"]
            if kind == "data"
            else ["call_message", "render_current_edit", "validate_edit_supervision"]
        )
        lines = text.splitlines(keepends=True)
        replace = [(nodes[name], definitions[name]) for name in selected if name in nodes]
        for node, value in sorted(replace, key=lambda p: p[0].lineno, reverse=True):
            lines[node.lineno - 1 : node.end_lineno] = [value + "\n"]
        text = "".join(lines)
        additions = "\n\n".join(definitions[name] for name in selected if name not in nodes)
        marker = "def tokenize_edit(" if kind == "data" else "def validate_rows("
        if additions:
            text = text.replace(marker, additions + "\n\n\n" + marker, 1)
        if kind == "train":
            for rows, variable, indent in (
                ("ROWS", "EDIT_SUPERVISION", "    "),
                ("DEV_ROWS", "DEV_EDIT_SUPERVISION", "        "),
            ):
                old = f'{indent}validate_rows({rows}, CONFIG["training"]["max_tokens"])\n'
                new = old + f"{indent}{variable} = validate_edit_supervision({rows}, TOKENIZER)\n"
                if new not in text:
                    assert old in text
                    text = text.replace(old, new, 1)
        source.write_text(text)
        subprocess.run(["uv", "run", "ruff", "format", str(source)], cwd=ROOT, check=True)
        jupytext.write(jupytext.read(source), notebook)
        for path in (source, notebook):
            proof["after"][path.name] = sha(path)
    (OUT / "notebook_sync.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()
