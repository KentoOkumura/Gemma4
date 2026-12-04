"""Read current teacher-worker versions, bounded output receipts, and live/saved logs."""

import inspect_teacher_results_20261024 as inspect_run

inspect_run.REPORT = inspect_run.ART / "teacher_round4_observation_20261026.json"
inspect_run.DEST = inspect_run.ART / "teacher_round4_outputs_20261026"

if __name__ == "__main__":
    inspect_run.main()
