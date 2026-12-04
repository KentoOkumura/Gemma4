"""Prepare input-check fixes without changing any already-authorized retry payload."""

import ast
import hashlib
import json
import os
import subprocess

import build_experiment as build
import jupytext

EXP = build.DIRECTORY
DESTINATION = EXP / "artifacts/input_verification_candidates_20261023"
MARKER = "# %% [markdown]\n# ## 5. Setup and input checks"


def candidate(source):
    helpers = "\n".join(
        [
            build.extract(
                EXP / "dependency_inputs.py", ["external_input_view", "verified_dependency_roots"]
            ),
            build.extract(EXP / "training.py", ["verify_input_manifest"]),
            build.extract(EXP / "environment_repair.py", ["attach_verified_repair_inputs"]),
        ]
    )
    names = {
        node.name
        for node in ast.parse(helpers).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }
    if "    INPUT_VERIFICATION = InputVerification(CONFIG)" in source:
        embedded = {
            node.name: ast.dump(node)
            for node in ast.parse(source).body
            if isinstance(node, (ast.FunctionDef, ast.ClassDef))
        }
        for node in ast.parse(helpers).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                assert embedded.get(node.name) == ast.dump(node), "Embedded input helper differs"
        return source
    removed = {
        line
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names
        for line in range(node.lineno - 1, node.end_lineno)
    }
    source = "".join(
        line for i, line in enumerate(source.splitlines(keepends=True)) if i not in removed
    )
    assert source.count(MARKER) == 1
    source = source.replace(MARKER, build.code(helpers) + MARKER)
    old = "    INPUT = external_input_view(CONFIG)\n    verified_dependency_roots(CONFIG)"
    new = (
        "    INPUT_VERIFICATION = InputVerification(CONFIG)\n"
        "    INPUT = external_input_view(CONFIG, INPUT_VERIFICATION)\n"
        "    verified_dependency_roots(CONFIG, INPUT_VERIFICATION)"
    )
    assert source.count(old) == 1
    source = source.replace(old, new)
    assert source.count("    attach_verified_repair_inputs(CONFIG)") == 1
    source = source.replace(
        "    attach_verified_repair_inputs(CONFIG)",
        "    attach_verified_repair_inputs(CONFIG, INPUT_VERIFICATION)",
    )
    for root in ("INPUT", "RESUME"):
        old = f'verify_input_manifest({root}, CONFIG["external_data"]["revision"])'
        assert source.count(old) == 1
        source = source.replace(old, old[:-1] + ", INPUT_VERIFICATION)")
    source = source.replace(
        "    ROWS = [json.loads(line)",
        '    INPUT_VERIFICATION.note("input_setup_verified", force=True)\n'
        "    ROWS = [json.loads(line)",
        1,
    )
    # Remove the redundant tokenizer verification in 005; retain the first call.
    assignments = [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "verified_teacher_tokenizer_input"
    ]
    removed = {line for node in assignments[1:] for line in range(node.lineno - 1, node.end_lineno)}
    return "".join(
        line for i, line in enumerate(source.splitlines(keepends=True)) if i not in removed
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    DESTINATION.mkdir(parents=True, exist_ok=True)
    before = {
        path: sha(path)
        for path in [
            EXP / "config.yaml",
            EXP / "assets/corpus_workers_001_004_config_20261023.yaml",
            *EXP.glob(EXP.name + "_data_worker_*.py"),
            *EXP.glob(EXP.name + "_data_worker_*.ipynb"),
            *(EXP / "kaggle").glob("data_worker_*/*"),
        ]
        if path.is_file()
    }
    report = {"candidate_only": True, "kaggle_push_performed": False, "workers": {}}
    previous = build.DIRECTORY
    try:
        build.DIRECTORY = DESTINATION
        for i in range(1, 6):
            kind = f"data_worker_{i:03d}"
            original = EXP / f"{EXP.name}_{kind}.py"
            path = DESTINATION / original.name
            build.write_notebook(kind, [candidate(original.read_text())])
            notebook = jupytext.read(path)
            jupytext.write(notebook, path.with_suffix(".ipynb"))
            compile(path.read_text(), str(path), "exec")
            for cell in notebook.cells:
                if cell.cell_type == "code":
                    compile(cell.source, str(path), "exec")
            report["workers"][kind] = {
                "original_sha256": before[original],
                "candidate_source_sha256": sha(path),
                "candidate_notebook_sha256": sha(path.with_suffix(".ipynb")),
                "source": str(path),
                "notebook": str(path.with_suffix(".ipynb")),
            }
    finally:
        build.DIRECTORY = previous
    subprocess.run(
        [str(build.ROOT / ".venv/bin/ruff"), "check", str(DESTINATION)],
        check=True,
        env=dict(os.environ, RUFF_CACHE_DIR="/tmp/ruff-cache"),
    )
    assert all(sha(path) == digest for path, digest in before.items()), (
        "Existing retry payload changed"
    )
    report["existing_sources_configs_packages_unchanged"] = True
    (DESTINATION / "build.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
