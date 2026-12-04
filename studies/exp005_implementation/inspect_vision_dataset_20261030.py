"""Read-only inspection after unacknowledged input registration."""
import json
import run_training_20261030 as first
from kaggle.api.kaggle_api_extended import KaggleApi

api = KaggleApi()
api.authenticate()
identifier = "kentookumura/exp005-training-vision-wheels"
rows = first.read_with_deadline(lambda: api.dataset_list(mine=True, search="exp005-training-vision-wheels"), 60)
result = {"at_jst": first.now(), "matches": [{"ref": r.ref, "version": r.current_version_number, "private": r.is_private} for r in rows if r and r.ref == identifier]}
try:
    result["status"] = first.read_with_deadline(lambda: api.dataset_status(identifier), 60)
except Exception as exc:
    result["error"] = type(exc).__name__
    result["http_status"] = getattr(getattr(exc, "response", None), "status_code", None)
first.execution.save(first.ART / "vision_compatibility_review_20261030/remote_inspection.json", result)
print(json.dumps(result))
