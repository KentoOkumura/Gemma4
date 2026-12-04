"""Bind repaired comparison v2 to a fully verified v1 preservation receipt."""
# ruff: noqa: I001 -- run_comparison sets the experiment import path first.

import argparse
import ast
import copy
import json
import shutil

import jupytext
import run_comparison_20261031 as run
import yaml

from prepare_comparison_20261031 import embed
from prepare_comparison_preservation_20261101 import DIRECTORY, KIND, KERNEL

V2 = run.ART / "comparison_v2_resume_20261101"


def source():
    V2.mkdir(exist_ok=True)
    for path in (run.SOURCE, run.SOURCE.with_suffix(".ipynb"), run.EXP / "config.yaml"):
        if not (V2 / ("before_" + path.name)).exists():
            shutil.copyfile(path, V2 / ("before_" + path.name))
    code = embed(run.SOURCE.read_text(), "comparison_resume.py")
    code = code.replace(
        "from pathlib import Path\n", "from pathlib import Path, PurePosixPath\n", 1
    )
    original = '    initialize_comparison(OUTPUT, CONTRACT, CONFIG["runtime"]["resume_dir"])'
    replacement = """    if CONFIG["comparison"].get("resume_input"):
        initialize_preserved_comparison(
            OUTPUT, CONTRACT, CONFIG["comparison"]["resume_input"], INPUT_VERIFICATION
        )
    else:
        initialize_comparison(OUTPUT, CONTRACT, CONFIG["runtime"]["resume_dir"])"""
    if '    if CONFIG["comparison"].get("resume_input"):' not in code:
        assert code.count(original) == 1
        code = code.replace(original, replacement)
    run.SOURCE.write_text(code)
    jupytext.write(jupytext.read(run.SOURCE), run.SOURCE.with_suffix(".ipynb"))
    original_source = (run.ART / "comparison_cleanup_repair_20261101" / run.SOURCE.name).read_text()

    def definitions(text):
        return {
            node.name: ast.dump(node)
            for node in ast.parse(text).body
            if isinstance(node, (ast.FunctionDef, ast.ClassDef))
        }

    old, new = definitions(original_source), definitions(code)
    changes = [key for key in old if old[key] != new[key]]
    assert changes == ["stop_server_preserving_log"]
    proof = dict(
        previous_source_sha256=run.load(run.STATE)["package"]["source_sha256"],
        resumed_source_sha256=run.sha(run.SOURCE),
        changed_existing_functions=changes,
        added_functions=sorted(set(new) - set(old)),
        generation_and_grading_unchanged=True,
        migration="Only shutdown/readout and verified input restoration are changed",
    )
    run.execution.save(V2 / "source_proof.json", proof)
    print(json.dumps(proof))


def bind():
    job = run.load(DIRECTORY / "run.json")
    assert job["phase"] == "verified" and job["version"] in {1, 2}
    receipt = run.load(DIRECTORY / "verification.json")
    assert receipt["all_files_verified"] and receipt["source_files_verified"] == 2111
    assert {key: len(value) for key, value in receipt["records"].items()} == {
        "base/public": 129,
        "base/external": 18,
    }
    proof = run.load(V2 / "source_proof.json")
    assert proof["resumed_source_sha256"] == run.sha(run.SOURCE)
    config = run.execution.config()
    original = yaml.safe_load((DIRECTORY / "before_config.yaml").read_text())
    policy = dict(
        kernel=KERNEL,
        version=job["version"],
        source_kernel=receipt["source_kernel"],
        source_version=1,
        previous_source_sha256=proof["previous_source_sha256"],
        resumed_source_sha256=proof["resumed_source_sha256"],
        previous_manifest_sha256=receipt["original_manifest_sha256"],
        verification_sha256=run.sha(DIRECTORY / "verification.json"),
        preservation_kind=KIND,
        expected_records={"base/public": 129, "base/external": 18},
        remaining_tasks=187,
        input_dirs=[
            f"/kaggle/input/notebooks/{KERNEL}/artifacts/comparison_preservation",
            f"/kaggle/input/{KERNEL.split('/')[1]}/artifacts/comparison_preservation",
        ],
    )
    config["comparison"]["resume_input"] = policy
    settings = config["runtime"]["kaggle"]["inference"]
    if KERNEL not in settings["kernel_sources"]:
        settings["kernel_sources"].append(KERNEL)
    comparable = copy.deepcopy(config)
    comparable["comparison"].pop("resume_input")
    comparable["experiment"]["notebooks"].remove(KIND)
    comparable["runtime"]["kaggle"].pop(KIND)
    comparable["runtime"]["kaggle"]["inference"]["kernel_sources"].remove(KERNEL)
    assert comparable == original, "Unexpected config change beyond resume input"
    run.execution.write_config(config)
    run.execution.save(
        V2 / "binding.json",
        dict(
            at_jst=run.now(),
            policy=policy,
            scientific_config_unchanged=True,
            authorization="保存出力を全ファイル検証し、147課題を引き継いで修正版v2を1回実行",
        ),
    )
    print(
        json.dumps(dict(inherited=147, remaining=187, receipt_sha256=policy["verification_sha256"]))
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["source", "bind"])
    {"source": source, "bind": bind}[parser.parse_args().action]()
