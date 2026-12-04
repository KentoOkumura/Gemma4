"""Prepare CPU preservation v2; retain v1 evidence and do not dispatch."""

import ast
import json
import shutil
from urllib.parse import urlsplit

import jupytext
import run_comparison_20261031 as run
from build_comparison_preservation_20261101 import SOURCE
from prepare_comparison_preservation_20261101 import DIRECTORY


def main():
    state = run.load(DIRECTORY / "run.json")
    assert state["version"] == 1 and state["phase"] == "failed"
    backup = DIRECTORY / "v1_before_host_repair"
    backup.mkdir(exist_ok=True)
    for path in (
        SOURCE,
        SOURCE.with_suffix(".ipynb"),
        DIRECTORY / "run.json",
        DIRECTORY / "v1.log",
    ):
        if not (backup / path.name).exists():
            shutil.copyfile(path, backup / path.name)
    module = (run.EXP / "comparison_preservation.py").read_text()
    replacement = next(
        node
        for node in ast.parse(module).body
        if getattr(node, "name", None) == "preserve_comparison"
    )
    original = SOURCE.read_text()
    current = next(
        node
        for node in ast.parse(original).body
        if getattr(node, "name", None) == "preserve_comparison"
    )
    lines = original.splitlines(keepends=True)
    fixed = (
        "".join(lines[: current.lineno - 1])
        + ast.get_source_segment(module, replacement)
        + "\n"
        + "".join(lines[current.end_lineno :])
    )
    SOURCE.write_text(fixed)
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    catalog = run.load(DIRECTORY / "catalog.json")
    assert all(
        urlsplit(url).scheme == "https" and urlsplit(url).hostname == "www.kaggleusercontent.com"
        for url in catalog.values()
    )
    run.execution.save(
        DIRECTORY / "host_repair.json",
        dict(
            at_jst=run.now(),
            source_before=state["package"]["source_sha256"],
            source_after=run.sha(SOURCE),
            observed_output_hosts=["www.kaggleusercontent.com"],
            catalog_files=len(catalog),
            previous_version=1,
            next_version=2,
            retry_authorized=False,
            cause=(
                "The host allowlist wrongly rejected the official Kaggle output host "
                "before downloading any file"
            ),
            original_results_preserved=True,
            inference_v2_dispatched=False,
        ),
    )
    print(json.dumps(dict(repaired=True, catalog_files=len(catalog), dispatched=False)))


if __name__ == "__main__":
    main()
