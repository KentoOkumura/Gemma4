"""Bind the first paired inference run to v11, keeping scientific settings fixed."""

import ast
import copy
import hashlib
import json
from pathlib import Path

import jupytext
import yaml

EXP = Path("experiments/exp005_external_rebench_edit_sft")
ART = EXP / "artifacts"
SOURCE = EXP / f"{EXP.name}_inference.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def embed(source, module, selected=None):
    code = (EXP / module).read_text()
    definitions = [
        n for n in ast.parse(code).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    ]
    for node in definitions:
        if selected is not None and node.name not in selected:
            continue
        replacement = ast.get_source_segment(code, node)
        existing = next(
            (n for n in ast.parse(source).body if getattr(n, "name", None) == node.name), None
        )
        if existing:
            lines = source.splitlines(keepends=True)
            source = (
                "".join(lines[: existing.lineno - 1])
                + replacement
                + "\n"
                + "".join(lines[existing.end_lineno :])
            )
        else:
            marker = "# %% [markdown]\n# ## 5. Setup and contract checks"
            source = source.replace(marker, replacement + "\n\n\n" + marker, 1)
    return source


def main():
    snapshot = ART / "comparison_before_20261031"
    assert not snapshot.exists(), "Preparation already performed; edit maintained sources directly"
    snapshot.mkdir()
    protected = [EXP / f"{EXP.name}_train.py", EXP / f"{EXP.name}_train.ipynb", EXP / "training.py"]
    hashes = {str(p): sha(p) for p in protected}
    for p in [EXP / "config.yaml", SOURCE, SOURCE.with_suffix(".ipynb")]:
        (snapshot / p.name).write_bytes(p.read_bytes())
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    original = copy.deepcopy(config)
    evidence = ART / "training_v11_completion_evidence_20261030"
    adapter_manifest = json.loads((evidence / "adapter_manifest.json").read_text())
    kernel = "kentookumura/exp005-external-rebench-edit-sft-train"
    owner, slug = kernel.split("/")
    comparison = config["comparison"]
    comparison["adapter_input"] = {
        "kernel": kernel,
        "version": 11,
        "manifest_sha256": sha(evidence / "adapter_manifest.json"),
        "contract_sha256": adapter_manifest["contract_sha256"],
        "optimizer_steps": 128,
        "input_dirs": [
            f"/kaggle/input/notebooks/{owner}/{slug}/artifacts/training",
            f"/kaggle/input/{slug}/artifacts/training",
        ],
    }
    comparison["adapter_dir"] = comparison["adapter_input"]["input_dirs"][0]
    comparison["corpus_input"] = copy.deepcopy(config["training"]["corpus_input"])
    comparison["corpus_dir"] = comparison["corpus_input"]["input_dirs"][0]
    comparison["expected_confirmation_tasks"] = 38
    setting = config["runtime"]["kaggle"]["inference"]
    for source in [kernel, comparison["corpus_input"]["kernel"]]:
        if source not in setting["kernel_sources"]:
            setting["kernel_sources"].append(source)
    setting.update(include_experiment_sources=False, bootstrap_files=["config.yaml", SOURCE.name])
    assert config["training"] == original["training"]
    (EXP / "config.yaml").write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True, width=100)
    )
    source = SOURCE.read_text()
    source = embed(
        source,
        "environment.py",
        {
            n.name
            for n in ast.parse((EXP / "environment.py").read_text()).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        }
        - {"official_schemas"},
    )
    source = embed(
        source,
        "dependency_inputs.py",
        {"InputVerification", "dependency_part_root", "external_input_view"},
    )
    source = embed(source, "training.py", {"verify_input_manifest"})
    source = embed(source, "task_dependency_inputs.py")
    source = embed(source, "comparison_inputs.py")
    start = source.index('    CORPUS = Path(CONFIG["comparison"]["corpus_dir"])')
    end = source.index("    CONFIG_CONTRACT = ", start)
    source = (
        source[:start]
        + """    INPUT_VERIFICATION = InputVerification(CONFIG)
    ADAPTER, CORPUS, CORPUS_MANIFEST, CONFIRM = resolve_comparison_inputs(
        CONFIG, INPUT_VERIFICATION
    )
    CONFIG["comparison"]["adapter_dir"] = str(ADAPTER)
    CONFIG["comparison"]["corpus_dir"] = str(CORPUS)
    EXTERNAL_INPUT = external_input_view(CONFIG, INPUT_VERIFICATION)
    INPUT_MANIFEST = verify_input_manifest(
        EXTERNAL_INPUT, CONFIG["external_data"]["revision"], INPUT_VERIFICATION
    )
    TASK_INPUTS = TaskDependencyInputs(CONFIG, EXTERNAL_INPUT, INPUT_MANIFEST, INPUT_VERIFICATION)
    TASK_VIEWS = {}
"""
        + source[end:]
    )
    source = source.replace(
        '"model_files": hash_tree(CONFIG["runtime"]["model_dir"]),',
        '"model_files": comparison_model_files('
        'CONFIG["runtime"]["model_dir"], INPUT_VERIFICATION),',
    )
    source = source.replace(
        """                            ENVIRONMENT = ExternalEnvironment(
                                ROW, EXTERNAL_INPUT, DIRECTORY, CONFIG["external_data"]
                            )""",
        """                            if ROW["instance_id"] not in TASK_VIEWS:
                                TASK_VIEWS[ROW["instance_id"]] = TASK_INPUTS.stage(ROW)
                            TASK_INPUT, TASK_SETTINGS = TASK_VIEWS[ROW["instance_id"]]
                            ENVIRONMENT = ExternalEnvironment(
                                ROW, TASK_INPUT, DIRECTORY, TASK_SETTINGS
                            )""",
    )
    source = source.replace(
        "    METRICS = json.loads(METRICS_PATH.read_text())",
        "    METRICS = json.loads(METRICS_PATH.read_text()) if METRICS_PATH.is_file() else {}",
    )
    SOURCE.write_text(source)
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    assert all(sha(Path(p)) == digest for p, digest in hashes.items())
    (ART / "comparison_setup_20261031.json").write_text(
        json.dumps(
            {
                "authorization": (
                    "保存済みのv11のadapterを使って、"
                    "adapter有無の比較評価に進んでください。"
                ),
                "protected_training_sha256": hashes,
                "adapter": comparison["adapter_input"],
                "corpus": comparison["corpus_input"],
                "public_tasks": 129,
                "confirmation_tasks": 38,
                "variants": comparison["variants"],
                "training_config_unchanged": True,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    print("Comparison inputs bound; training source and conditions unchanged")


if __name__ == "__main__":
    main()
