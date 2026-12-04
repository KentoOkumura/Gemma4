"""Separate remote session status from observable computation progress."""

from __future__ import annotations

import json
from datetime import datetime


def observe_progress(text, *, now, started_at, grace_seconds, previous=None):
    previous = previous or {}
    counter = None
    output_seen = False
    completed = False
    transport_errors = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if "Server Error" in line or "kernels/logs/stream" in line:
            transport_errors += 1
            continue
        output_seen = True
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(event, dict):
            continue
        value = None
        if event.get("stage") in {"task_dependencies", "task_result"}:
            value = event.get("completed")
        elif event.get("stage") == "dependency_checkpoint":
            value = event.get("processed")
        elif event.get("stage") == "checkpoint_copy_progress":
            value = event.get("verified_files")
        if isinstance(value, int):
            counter = max(counter or 0, value)
        completed |= event.get("artifact_copy_finished") is True

    observed_at = previous.get("counter_observed_at")
    previous_counter = previous.get("counter")
    changed = counter is not None and (previous_counter is None or counter > previous_counter)
    if previous_counter is not None:
        counter = max(previous_counter, counter if counter is not None else previous_counter)
    if changed:
        observed_at = now.isoformat()
    reference = observed_at or started_at or now.isoformat()
    age = max(0, (now - datetime.fromisoformat(reference)).total_seconds())
    warning = not completed and age >= grace_seconds
    if completed:
        classification = "completion_log_observed"
    elif warning:
        classification = "progress_unverified"
    elif counter is not None:
        classification = "counter_observed" if changed else "counter_unchanged"
    elif output_seen:
        classification = "startup_output_only"
    else:
        classification = "no_execution_output"
    return {
        "classification": classification,
        "counter": counter,
        "counter_observed_at": observed_at,
        "execution_output_seen": output_seen,
        "transport_error_lines": transport_errors,
        "seconds_without_new_counter": age,
        "attention_required": warning,
        "stall_confirmed": False,
    }
