"""Capture source timestamps from a bounded read of the completed data v4 log."""

import json
import signal
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

ART = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
before = json.loads((ART / "data_v4_end_observation_20261022.json").read_text())["remote"]
assert before["version"] == before["latest_version"] == 4
api = KaggleApi()
api.authenticate()
markers, first, last, count = [], None, None, 0


def timeout(signum, frame):
    raise TimeoutError("Bounded log read ended")


signal.signal(signal.SIGALRM, timeout)
signal.alarm(30)
termination = "stream_end"
try:
    for event in api.kernels_logs_stream(before["kernel"]):
        count += 1
        saved = {k: event[k] for k in ("stream_name", "time", "data") if k in event}
        if first is None:
            first = saved
        last = saved
        text = str(saved.get("data", ""))
        if any(s in text for s in (
            "official_wheels_verified", "teacher_repair_input_verified", "split_counts",
            '"completed": 1,', '"completed": 575,', '"instance_id": "ploomber__jupysql-770"',
            "Save partial corpus", "max allowed execution duration",
        )):
            markers.append(saved)
except TimeoutError:
    termination = "bounded_read_timeout"
finally:
    signal.alarm(0)
report = {"version": 4, "events": count, "termination": termination,
          "first_event": first, "last_event": last, "markers": markers}
(ART / "data_v4_event_times_20261022.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
