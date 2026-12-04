"""Prepare the authorized text-request revision locally, without Kaggle calls."""

import re
import runpy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"


def main():
    path = EXP / "config.yaml"
    config = yaml.safe_load(path.read_text())
    assert config["comparison"]["revision"] in {"v6", "v7"}
    skill = (EXP / "skill/SKILL.md").read_text()
    intro = skill.split("---", 2)[2].split("Every invocation", 1)[0].strip()
    examples = re.findall(r"```text\n(.*?)\n```", skill, re.DOTALL)
    read = next(text for text in examples if 'request:<|"|>read\n' in text)
    instruction = config["candidate"]["instruction"]
    suffix = instruction[instruction.index("Locate the relevant files,") :]
    config["candidate"]["instruction"] = (
        "You are an expert autonomous software engineer. "
        "Fix the reported issue with a minimal precise source change.\n\n"
        'Start by calling load_skill with {"skill_name":"budget-control"}.\n\n'
        + intro
        + "\n\nHere is a complete call in Gemma tool-call syntax:\n\n```text\n"
        + read
        + "\n```\n\nUse the complete operation examples in the skill.\n\n"
        + suffix
    )
    config["candidate"]["call_interface"] = {
        "revision": "text_request_v1",
        "skill_name": "budget-control",
        "file_path": "control.py",
        "operation_location": "args.request",
        "args_type": "object_with_single_string_request",
        "request_format": "operation_line_then_key_value_headers",
        "examples": "gemma_native_complete_call",
        "edit_form": "search_replace_blocks_in_request_string",
        "legacy_request_accepted_only_alone": True,
        "legacy_cli_accepted": True,
    }
    config["comparison"]["revision"] = "v7"
    config["comparison"]["evidence_revision"] = "v7"
    config["lineage"]["diff_summary"] = (
        "単一skillの固定操作、12/20回の探索終了、追加読解2回、v19由来の局所編集を保持し、"
        "args.requestの単一文字列で操作名・key=value・SEARCH/REPLACEを渡す構成"
    )
    runtime = config["runtime"]
    runtime["output_dir"] = "artifacts/full_generation_v7"
    runtime["resume_dir"] = None
    runtime.pop("resume_checkpoint", None)
    inference = runtime["kaggle"]["inference"]
    inference["dataset_sources"] = [
        value for value in inference["dataset_sources"] if "gemma4-exp004-resume-v9" not in value
    ]
    inference["bootstrap_files"] = [
        value
        for value in inference["bootstrap_files"]
        if value != "assets/resume_dataset_v9_sha256.json"
    ]
    runtime["server_failure_capture"]["parser_progress_guard"]["enabled"] = False
    diagnostic = runtime["raw_call_diagnostic"]
    diagnostic.update(
        enabled=False,
        id="requests_7505_text_request_v1",
        output_dir="artifacts/diagnostics/requests_7505_text_request_v1",
        parent_generation_revision="v6",
        generation_revision="v7",
        purpose="verify_text_request_with_unmodified_official_parser",
    )
    path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
    runpy.run_path(str(EXP / "prepare_notebooks.py"))["prepare"](EXP)


if __name__ == "__main__":
    main()
