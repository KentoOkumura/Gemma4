"""Observe the five continuation versions without overwriting prior evidence."""

import inspect_teacher_results_20261024 as inspect_run

inspect_run.REPORT = inspect_run.ART / "teacher_workers_end_observation_20261025.json"
inspect_run.DEST = inspect_run.ART / "teacher_workers_end_20261025"

if __name__ == "__main__":
    inspect_run.main()
