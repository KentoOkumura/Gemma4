"""Pin the already evaluated seven-minute ZIP without regenerating the agent."""

import copy
import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/submission_v3"
EXPECTED = "259b4ab00d65c13c89ed0532c829094763de33ae283d20a729f671a6eb73180c"


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def preserve(path, payload):
    if path.exists():
        assert path.read_bytes() == payload, f"Refusing to overwrite {path}"
    else:
        path.write_bytes(payload)


ROOT.mkdir(parents=True, exist_ok=True)
assert not (ROOT / "submission_identity.json").exists(), "Already submitted"
audit = json.loads((EXP / "artifacts/kaggle_inference_v15/agent_zip_audit.json").read_text())
archive_path = EXP / audit["archive"]
payload = archive_path.read_bytes()
assert sha(payload) == audit["archive_sha256"] == EXPECTED
assert audit["kernel_version"] == 15 and audit["official_compile_passed"]
manifest = json.loads((archive_path.parent / "manifest.json").read_text())
compiled = json.loads((archive_path.parent / "official_compile.json").read_text())
assert compiled["passed"] is True
with zipfile.ZipFile(archive_path) as archive:
    assert archive.testzip() is None
    assert len(archive.namelist()) == len(set(archive.namelist())) == 8
    members = {name: sha(archive.read(name)) for name in sorted(archive.namelist())}
    assert yaml.safe_load(archive.read("eval_config.yaml"))["evaluation"]["max_time_minutes"] == 7
assert members == manifest["contract"]["agent_file_sha256"] == audit["member_sha256"]
preserve(EXP / "assets/submission_v15.zip", payload)
preserve(ROOT / "evaluated_submission.zip", payload)
config_path = EXP / "config.yaml"
snapshot = ROOT / "evaluation_config_before_submission.yaml"
if not snapshot.exists():
    snapshot.write_bytes(config_path.read_bytes())
before = yaml.safe_load(snapshot.read_text())
config = yaml.safe_load(config_path.read_text())
config["runtime"]["submission_packaging"] = {
    "output_file": "submission.zip",
    "archive": "assets/submission_v15.zip",
    "archive_sha256": EXPECTED,
    "file_sha256": members,
    "evaluated_kernel": "kentookumura/exp004-budget-control-local-edit-inference",
    "evaluated_kernel_version": 15,
}
submission = config["runtime"]["kaggle"]["submission"]
submission["bootstrap_files"] = [
    "config.yaml", f"{EXP.name}_submission.py", "assets/submission_v15.zip"
]
assert submission["enable_gpu"] is False and submission["enable_internet"] is False
assert submission["machine_shape"] is None
normalized = copy.deepcopy(config)
normalized["runtime"]["submission_packaging"] = before["runtime"]["submission_packaging"]
normalized["runtime"]["kaggle"]["submission"] = before["runtime"]["kaggle"]["submission"]
assert normalized == before
source = EXP / f"{EXP.name}_inference.py"
source_sha = "730d5fd123226fb2de30c6aab9d4389dd51156b1b1a14dac51519c5210f97ab1"
assert sha(source.read_bytes()) == source_sha
config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True, width=1000))
report = {
    "observed_at": datetime.now(UTC).isoformat(),
    "user_authorization": "7分設定で評価済みのZIPを使って公式提出してください。",
    "kernel": "kentookumura/exp004-budget-control-local-edit-inference",
    "kernel_version": 15,
    "submission_sha256": EXPECTED,
    "file_sha256": members,
    "official_compile": compiled,
    "evaluated_download_evidence": "artifacts/kaggle_inference_v15/agent_zip_audit.json",
    "public_evaluation_manifest_members_match": True,
    "only_submission_packaging_config_changed": True,
    "inference_source_unchanged": True,
    "model_generation_run": False,
    "parser_guard_in_submission": False,
}
(ROOT / "evaluated_zip_audit.json").write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + "\n"
)
print(json.dumps(report, indent=2, ensure_ascii=False))
