"""Capture bounded log events with their source timestamps using the CLI stream."""

import json
import signal
import sys
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

A = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
prior = json.loads((A / "data_v3_quiet_log_diagnosis_20261020.json").read_text())
assert prior["remote"]["latest_version"] == prior["remote"]["version"] == 3
kernel = prior["remote"]["kernel"]
api = KaggleApi()
api.authenticate()
events = []
timed_out = False
event_path = A / "data_v3_log_events_20261020T0727.jsonl"


def end_capture(signum, frame):
    global timed_out
    timed_out = True
    raise TimeoutError("Bounded read finished; Kaggle job was not modified")


signal.signal(signal.SIGALRM, end_capture)
signal.alarm(0 if "--saved" in sys.argv else 35)
started = datetime.now(UTC).isoformat()
termination = "stream_end"
try:
    if "--saved" in sys.argv:
        events = [json.loads(line) for line in event_path.read_text().splitlines()]
        termination = "saved_events_after_bounded_read_timeout"
    else:
        with event_path.open("w") as output:
            for event in api.kernels_logs_stream(kernel):
                saved = {key: event[key] for key in ("stream_name", "time", "data") if key in event}
                output.write(json.dumps(saved) + "\n")
                output.flush()
                events.append(saved)
except Exception:
    if not timed_out:
        raise
    termination = "bounded_read_timeout"
finally:
    signal.alarm(0)
report = {
    "summary_started_at" if "--saved" in sys.argv else "capture_started_at": started,
    "summary_finished_at" if "--saved" in sys.argv else "capture_finished_at": datetime.now(UTC).isoformat(),
    "termination": termination,
    "kernel": kernel,
    "version_before_capture": 3,
    "events": len(events),
    "first_event": events[0] if events else None,
    "last_events": events[-4:],
}
(A / "data_v3_log_times_20261020.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
