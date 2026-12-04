"""Update only comparison cleanup/readout, retaining the dispatched v1 evidence."""

import ast
import hashlib
import json
from pathlib import Path

import jupytext

from prepare_comparison_20261031 import embed

EXP = Path("experiments/exp005_external_rebench_edit_sft")
ART = EXP / "artifacts"
SOURCE = EXP / f"{EXP.name}_inference.py"


def main():
    backup = ART / "comparison_cleanup_repair_20261101"
    backup.mkdir(exist_ok=True)
    original = SOURCE.read_text()
    if not (backup / SOURCE.name).exists():
        (backup / SOURCE.name).write_text(original)
        (backup / SOURCE.with_suffix(".ipynb").name).write_bytes(
            SOURCE.with_suffix(".ipynb").read_bytes()
        )
    source = embed(original, "comparison_runtime.py")
    if "import tempfile\n" not in source:
        source = source.replace("import tarfile\n", "import tarfile\nimport tempfile\n", 1)
    source = source.replace(
        "stop_server_preserving_log(SERVER, OUTPUT)", "finalize_comparison(SERVER, OUTPUT)"
    )
    source = source.replace(
        "        finalize_comparison(SERVER, OUTPUT)\n        seal_comparison(OUTPUT)",
        "        finalize_comparison(SERVER, OUTPUT)",
    )
    # Keep the parent-style legacy helper for existing compatibility tests.
    # Only the actual comparison readouts use the corrected incomplete display.
    start = source.index("# ## 7. Generate and grade")
    source = source[:start] + source[start:].replace("paired_readout(", "comparison_readout(")
    before_tree = ast.parse((backup / SOURCE.name).read_text())
    after_tree = ast.parse(source)
    before = {
        n.name: ast.dump(n)
        for n in before_tree.body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    after = {
        n.name: ast.dump(n)
        for n in after_tree.body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    changed = [name for name, value in before.items() if after[name] != value]
    assert changed == ["stop_server_preserving_log"]
    SOURCE.write_text(source)
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    proof = dict(
        changed_existing_functions=changed,
        new_functions=sorted(after.keys() - before.keys()),
        original_source_sha256=hashlib.sha256((backup / SOURCE.name).read_bytes()).hexdigest(),
        repaired_source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        config_changed=False,
        grading_and_generation_changed=False,
        retry_pushed=False,
    )
    (backup / "proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
