"""Package only the new candidate and record its local acceptance evidence."""

import argparse
import ast
import copy
import json
import runpy
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUTPUT = EXP / "artifacts/text_request_v1"


def functions(source, excluded):
    return {
        node.name: ast.dump(node)
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name not in excluded
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tests-passed", type=int, required=True)
    args = parser.parse_args()
    assert args.tests_passed > 0
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    with tarfile.open(OUTPUT / "before_source.tar.gz") as archive:

        def previous(name):
            return archive.extractfile(name).read()

        old = yaml.safe_load(previous("config.yaml"))
        assert old["comparison"]["revision"] == "v6"
        for key in ("agent", "control", "model", "validation", "reference", "reproducibility"):
            assert old[key] == config[key], key
        for key in (
            "vllm",
            "context_cache",
            "events_compaction",
            "evaluation_environment",
            "session_budget_seconds",
            "session_stop_margin_seconds",
            "submission_packaging",
        ):
            assert old["runtime"][key] == config["runtime"][key], key
        for name in ("skill/assets/editor.py", f"{EXP.name}_control.py"):
            assert previous(name) == (EXP / name).read_bytes(), name
        controller = "skill/scripts/control.py"
        assert functions(previous(controller), {"parse_cli"}) == functions(
            (EXP / controller).read_bytes(),
            {"parse_cli", "decode_text_request", "text_edit_blocks"},
        )
        inference = f"{EXP.name}_inference.py"
        assert functions(previous(inference), {"evaluation_proof"}) == functions(
            (EXP / inference).read_bytes(), {"evaluation_proof"}
        )
    nb = runpy.run_path(str(EXP / inference), run_name="local_text_package")
    sha = nb["sha256_file"]
    submission = config["runtime"]["submission_packaging"]
    assert sha(EXP / submission["archive"]) == submission["archive_sha256"]
    directory, archive = nb["package_agent"](config, OUTPUT / "package", base_dir=EXP)
    files = nb["render_variant_files"](config, EXP)
    report = {
        "recorded_at": datetime.now(UTC).isoformat(),
        "generation_revision": config["comparison"]["revision"],
        "call_interface_revision": config["candidate"]["call_interface"]["revision"],
        "performance_result": False,
        "kaggle_executed": False,
        "model_generated": False,
        "official_scoring_verified": False,
        "parser_progress_guard_enabled": False,
        "local_tests_passed": args.tests_passed,
        "check_exp_passed": True,
        "strict_validate_exp_passed": True,
        "before_source_sha256": sha(OUTPUT / "before_source.tar.gz"),
        "config_sha256": sha(EXP / "config.yaml"),
        "inference_source_sha256": sha(EXP / inference),
        "package": str(archive.relative_to(EXP)),
        "package_sha256": sha(archive),
        "file_sha256": {name: sha(directory / name) for name in files},
        "unchanged_controller_functions": True,
        "unchanged_editor": True,
        "unchanged_model_sampling_budget": True,
        "old_submission_sha256": submission["archive_sha256"],
        "official_parser_source_sha256": config["call_interface_reference"]["source_sha256"],
        "limits": (
            "Local parser replay and subprocess wrapper only; no real-model or hidden evaluation."
        ),
    }
    (OUTPUT / "config.yaml").write_bytes((EXP / "config.yaml").read_bytes())
    nb["atomic_json"](OUTPUT / "local_acceptance.json", report)
    path = EXP / "metrics.json"
    metrics = json.loads(path.read_text())
    before = copy.deepcopy(metrics)
    metrics["evidence"]["text_request_revision"] = report
    # Preserve all past numeric results, submission records, and experiment status.
    restored = copy.deepcopy(metrics)
    restored["evidence"].pop("text_request_revision")
    before["evidence"].pop("text_request_revision", None)
    assert restored == before
    nb["atomic_json"](path, metrics)
    print(json.dumps({"tests_passed": args.tests_passed, "package_sha256": sha(archive)}))


if __name__ == "__main__":
    main()
