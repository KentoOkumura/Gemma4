"""Preserve comparison evidence when stopping or reaching the runtime limit."""

import shutil
import tempfile
from pathlib import Path

from data_pipeline import paired_readout
from evaluation import seal_comparison


def stop_server_preserving_log(server, directory):
    """The pinned server deletes its live log, even when it is an output file."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    live = Path(server.log_path)
    # The temporary directory also handles equal paths, symlinks and hardlinks.
    with tempfile.TemporaryDirectory(prefix="vllm-log-", dir=directory) as staging:
        saved = Path(staging) / "vllm.log"
        copied = False
        try:
            handle = getattr(server, "_log_file_handle", None)
            if handle is not None and not handle.closed:
                handle.flush()
            if live.is_file():
                shutil.copy2(live, saved)
                copied = True
        finally:
            try:
                server.stop()
            finally:
                if copied:
                    saved.replace(directory / "vllm.log")


def finalize_comparison(server, directory):
    """Seal new results even if stopping the serving process raises."""
    try:
        stop_server_preserving_log(server, directory)
    finally:
        seal_comparison(directory)


def comparison_readout(base, adapter, expected_ids):
    """Do not report unattempted tasks as model failures or paired regressions."""
    result = paired_readout(base, adapter, expected_ids)
    complete_states = {"completed", "finished"}
    records = {
        "base": {row["instance_id"]: row for row in base},
        "adapter": {row["instance_id"]: row for row in adapter},
    }
    result["completed_tasks"] = {
        variant: sum(row.get("state") in complete_states for row in rows.values())
        for variant, rows in records.items()
    }
    result["unattempted_ids_by_variant"] = {
        variant: [
            issue
            for issue in expected_ids
            if issue not in rows or rows[issue].get("state") == "unattempted"
        ]
        for variant, rows in records.items()
    }
    result["missing_ids"] = [
        issue
        for issue in expected_ids
        if any(issue in missing for missing in result["unattempted_ids_by_variant"].values())
    ]
    result["execution_error_ids"] = [
        issue
        for issue in expected_ids
        if any(
            rows.get(issue, {}).get("state") in {"error", "interrupted"}
            for rows in records.values()
        )
    ]
    result["execution_complete"] = all(
        rows.get(issue, {}).get("state") in complete_states
        for rows in records.values()
        for issue in expected_ids
    )
    for variant, count in result["completed_tasks"].items():
        if count == 0:
            result[variant + "_resolved"] = None
    if not result["execution_complete"]:
        for key in ("improved", "regressed", "both_solved", "both_failed"):
            result[key] = None
    return result
