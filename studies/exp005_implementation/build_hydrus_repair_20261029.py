"""Prepare the fixed-vocabulary diagnostic, preserving prior source and outputs."""

# ruff: noqa: I001
import ast
import copy
import json
import shutil

import jupytext
import yaml

import build_experiment as build
import run_remaining_20261026 as run
from data_pipeline import file_sha

EXP, ART, ROOT, execution = run.EXP, run.ART, run.execution.ROOT, run.execution
PREPARATION = ART / "hydrus_repair_preparation_20261029.json"


def main():
    assert not PREPARATION.exists(), "Keep existing prepared repair"
    config = execution.config()
    runtime = config["runtime"]["kaggle"]["hydrus_diagnostic"]
    old_asset = ROOT / runtime["bootstrap_dependency_files"][0]["source"]
    frozen = yaml.safe_load(old_asset.read_text())
    source_path = EXP / f"{EXP.name}_hydrus_diagnostic.py"
    backup = ART / "hydrus_diagnostic_v1_source_20261029"
    backup.mkdir()
    for p in (source_path, source_path.with_suffix(".ipynb"), old_asset):
        shutil.copyfile(p, backup / p.name)
    ids = {"http-apis__hydrus-590", "http-apis__hydrus-591", "http-apis__hydrus-593"}
    tasks_path = ART / "external_inputs/tasks.jsonl"
    tasks = {}
    for line in tasks_path.read_text().splitlines():
        task = json.loads(line)
        if task["instance_id"] in ids:
            tasks[task["instance_id"]] = task
    assert set(tasks) == ids
    manifest = EXP / "assets/hydrus_vocabulary_20261029/manifest.json"
    plugin = EXP / "assets/hydrus_jsonld_pytest_plugin.py"
    policy = {
        "directory": "assets/hydrus_vocabulary_20261029", "manifest_sha256": file_sha(manifest),
        "plugin": "assets/hydrus_jsonld_pytest_plugin.py", "plugin_sha256": file_sha(plugin),
        "tasks": {key: {"base_commit": task["base_commit"],
                         "test_command": task["install_config"]["test_cmd"]}
                  for key, task in sorted(tasks.items())},
    }
    frozen["external_data"]["hydrus_offline_vocabulary"] = policy
    frozen["hydrus_diagnostic"].update(
        task_ids=sorted(ids),
        purpose="Verify pinned offline vocabulary with unchanged tests; inspect Hydrus593 cancellation.",
    )
    asset = EXP / "assets/hydrus_diagnostic_config_20261029.yaml"
    runtime["bootstrap_dependency_files"] = [
        {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"},
        *[{"source": str(p.relative_to(ROOT)), "destination": str(p.relative_to(EXP))}
          for p in (manifest, manifest.parent / "hydra-core.jsonld", plugin)],
    ]
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    source = source_path.read_text()
    old_call = "        return diagnostic_command(ORIGINAL_COMMAND, OUTPUT, argv, timeout=timeout, **kwargs)"
    assert source.count(old_call) == 1
    source = source.replace(old_call, """        if argv[:2] == ["bash", "-c"] and argv[2].startswith("pytest "):
            kwargs["env"] = hydrus_test_environment(
                TASK, CONFIG["external_data"], kwargs["env"], OUTPUT / TASK["instance_id"]
            )
        return diagnostic_command(ORIGINAL_COMMAND, OUTPUT, argv, timeout=timeout, **kwargs)""")
    helper = build.extract(EXP / "hydrus_offline.py")
    source = source.replace("# ## Verify fixed inputs", "# ## Verify fixed inputs", 1)
    position = source.index('# %% [markdown]\n# ## Verify fixed inputs')
    source = source[:position] + "# %%\n" + helper + "\n" + source[position:]
    build.write_notebook("hydrus_diagnostic", [source])
    jupytext.write(jupytext.read(source_path), source_path.with_suffix(".ipynb"))
    # Every grading function/class remains byte-for-byte equivalent at AST level.
    def definitions(text):
        return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(text).body
                if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    prior = definitions((backup / source_path.name).read_text())
    after = definitions(source_path.read_text())
    assert all(after[k] == value for k, value in prior.items())
    execution.write_config(config)
    execution.save(PREPARATION, {
        "at_jst": run.chain.now(), "policy": policy, "task_source_sha256": file_sha(tasks_path),
        "original_source_sha256": file_sha(backup / source_path.name),
        "source_sha256": file_sha(source_path), "config_sha256": file_sha(asset),
        "all_original_definitions_unchanged": True, "runtime": copy.deepcopy(runtime),
        "pushed": False,
    })
    print(json.dumps({"prepared": str(PREPARATION), "tasks": sorted(tasks), "pushed": False}))


if __name__ == "__main__":
    main()
