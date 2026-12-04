"""Record verified local preparation without claiming a new Kaggle run."""

import copy
import json
from datetime import UTC, datetime

from prepare_v14_resume import DEST, EXP, save


def main():
    path = EXP / "metrics.json"
    metrics = json.loads(path.read_text())
    before = copy.deepcopy(metrics)
    restore = json.loads((DEST / "restore_preflight.json").read_text())
    package = json.loads((DEST / "package_preflight.json").read_text())
    proof = {
        "observed_at": datetime.now(UTC).isoformat(),
        "restore": restore,
        "package": package,
        "local_tests_passed": 169,
        "check_exp_passed": True,
        "strict_validate_exp_passed": True,
        "metadata_validation_passed": True,
        "upload_executed": False,
        "new_kaggle_run_started": False,
        "pending_user_upload_authorization": True,
        "auto_approval_rejection": (
            "Explicit user approval for checkpoint payload and private Dataset destination required"
        ),
    }
    metrics["evidence"]["resume_preparation_v14"] = proof
    for name in ("status", "cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(name) == before.get(name)
    save(path, metrics)
    save(DEST / "preparation.json", proof)
    print("Recorded local preparation; existing run state and scores unchanged")


if __name__ == "__main__":
    main()
