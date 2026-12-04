"""Synchronize self-contained partition notebooks and validate their frozen base input."""

import ast
import gzip
import json

import jupytext
import run_comparison_v13_20261107 as run


def main():
    art = run.prior.ART / "adapter_partitions_20261107"
    plan = run.load(art / "prepared.json")
    source = run.prior.SOURCE
    before = ast.parse((art / "before_inference.py").read_text())
    after = ast.parse(source.read_text())
    old = {n.name: ast.dump(n) for n in before.body if isinstance(n, ast.FunctionDef)}
    new = {n.name: ast.dump(n) for n in after.body if isinstance(n, ast.FunctionDef)}
    assert all(new[name] == value for name, value in old.items())
    for row in plan["partitions"]:
        target = run.EXP / f"{run.EXP.name}_{row['kind']}.py"
        target.write_bytes(source.read_bytes())
        jupytext.write(jupytext.read(target), target.with_suffix(".ipynb"))
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    import comparison_partitions as helper

    cfg = run.execution.config()
    policy = cfg["comparison"]["saved_base"]
    bundle = json.loads(gzip.decompress((run.EXP / policy["bundle_path"]).read_bytes()))
    current = json.loads(bundle["manifest"])
    current["config"] = cfg

    class Verify:
        @staticmethod
        def check(path, digest):
            assert run.sha(path) == digest

        @staticmethod
        def note(*args, **kwargs):
            pass

    records, _ = helper.load_saved_baseline(run.EXP, current, Verify())
    plan.update(source_sha256=run.sha(source), config_sha256=run.sha(run.EXP / "config.yaml"))
    run.execution.save(art / "prepared.json", plan)
    print(
        json.dumps(
            dict(
                base={key: len(value) for key, value in records.items()},
                functions_unchanged=len(old),
                source_sha256=plan["source_sha256"],
            )
        )
    )


if __name__ == "__main__":
    main()
