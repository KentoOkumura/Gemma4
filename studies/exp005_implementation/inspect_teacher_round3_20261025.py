"""Read the latest round-three worker outputs and logs without remote changes."""

import inspect_teacher_results_20261024 as inspect_run

inspect_run.REPORT = inspect_run.ART / "teacher_round3_observation_20261025.json"
inspect_run.DEST = inspect_run.ART / "teacher_round3_outputs_20261025"

if __name__ == "__main__":
    inspect_run.main()
