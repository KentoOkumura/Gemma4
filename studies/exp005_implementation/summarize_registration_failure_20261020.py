"""Keep the full failed-upload output in artifacts and summarize its record."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/exp005_external_rebench_edit_sft"
ARTIFACTS = EXPERIMENT / "artifacts"
sys.path.insert(0, str(EXPERIMENT))
import run_execution  # noqa: E402


def main():
    original = ARTIFACTS / "dataset_registration_failure_20261020.json"
    state = json.loads(original.read_text())
    summary = {
        "failed_at_utc": state["at"],
        "old_process_id": state["process_id"],
        "dataset": "kentookumura/exp005-training-wheels",
        "command_returncode": 1,
        "error": "Dataset create response could not be decoded: Expecting value: line 1 column 1 (char 0)",
        "secondary_error": "Failure recording exceeded the OS argument limit because CLI progress stderr was embedded in make arguments.",
        "original_error_characters": len(state["error"]),
        "original_evidence": str(original.relative_to(EXPERIMENT)),
        "remote_status_query": "403 Forbidden",
        "owner_dataset_list": "No datasets found",
        "upload_receipt_present": (
            ARTIFACTS / "kaggle_metadata/dataset-exp005-training-wheels.json"
        ).exists(),
        "fix": "Bound the exception detail to the final 4000 characters; full output remains in execution.log.",
        "dependency_outputs_unchanged": True,
        "restart_attempts": 0,
        "same_cause_restart_limit": 1,
    }
    report = ARTIFACTS / "dataset_registration_recovery_20261020.json"
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    notes = EXPERIMENT / "SESSION_NOTES.md"
    lines = notes.read_text().splitlines(keepends=True)
    prefix = f"- {state['at']}: 継続処理を停止"
    replaced = 0
    for index, line in enumerate(lines):
        if line.startswith(prefix) and len(line) > 8192:
            lines[index] = (
                prefix + "。Dataset登録の応答JSONを読めず終了し、長い進捗ログにより停止記録も失敗した。"
                "[元のエラー](artifacts/dataset_registration_failure_20261020.json)と"
                "[復旧記録](artifacts/dataset_registration_recovery_20261020.json)を参照する。\n"
            )
            replaced += 1
    if replaced:
        notes.write_text("".join(lines))
    run_execution.record(
        {
            "execution.recovery_events.dataset_registration_20261020": summary,
            "execution.stop_reason": summary["error"],
            "execution.runner.state": "stopped",
            "execution.runner.stop_reason": summary["error"],
        },
        status="failed",
    )
    print(json.dumps({"report": str(report), "oversized_note_entries_replaced": replaced}))


if __name__ == "__main__":
    main()
