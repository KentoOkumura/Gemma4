"""Enable exactly the tasks selected from saved parser failures; never launch Kaggle."""

import hashlib
import json
import runpy
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
DIAGNOSTIC_ID = "parser_failure_tasks_text_request_v1"


def main():
    source = EXP / "assets/parser_failure_tasks_v1.json"
    selection = json.loads(source.read_text())
    path = EXP / "config.yaml"
    config = yaml.safe_load(path.read_text())
    assert config["candidate"]["call_interface"]["revision"] == "text_request_v1"
    assert config["runtime"]["resume_dir"] is None
    assert config["runtime"]["server_failure_capture"]["parser_progress_guard"]["enabled"] is False
    assert config["runtime"]["session_budget_seconds"] is None
    diagnostic = config["runtime"]["raw_call_diagnostic"]
    diagnostic.update(
        enabled=True,
        id=DIAGNOSTIC_ID,
        task_ids=selection["task_ids"],
        output_dir=f"artifacts/diagnostics/{DIAGNOSTIC_ID}",
        purpose="verify_text_requests_on_tasks_with_confirmed_parser_nonprogress",
        task_selection_source=str(source.relative_to(EXP)),
        task_selection_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    bootstrap = config["runtime"]["kaggle"]["inference"]["bootstrap_files"]
    if diagnostic["task_selection_source"] not in bootstrap:
        bootstrap.append(diagnostic["task_selection_source"])
    path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True, width=1000))
    runpy.run_path(str(EXP / "prepare_notebooks.py"))["prepare"](EXP)
    print(json.dumps({"diagnostic_id": DIAGNOSTIC_ID, "task_ids": selection["task_ids"]}))


if __name__ == "__main__":
    main()
