"""Record verified local parser and checkpoint remediation, without changing run status."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--tests-passed", type=int, required=True)
args = parser.parse_args()
replay = json.loads((EXP / "artifacts/parser_guard_saved_replay.json").read_text())
resume = json.loads((EXP / "artifacts/parser_guard_resume_preflight.json").read_text())
config = yaml.safe_load((EXP / "config.yaml").read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert resume["source_sha256"] == sha(EXP / f"{EXP.name}_inference.py")
assert resume["config_file_sha256"] == sha(EXP / "config.yaml")
assert resume["parser_progress_guard"] == config["runtime"]["server_failure_capture"]["parser_progress_guard"]
assert replay["successful_saved_parser_outputs_unchanged"] == 349
assert len(replay["previously_hung_requests_returned"]) == 1
assert replay["newly_rejected_previously_returned_requests"] == 0
now = datetime.now(UTC)
proof = {
    "observed_at": now.isoformat(), "local_validation_passed": True,
    "check_exp_passed": True, "test_exp_passed": True, "tests_passed": args.tests_passed,
    "validate_exp_strict_passed": True,
    "source_sha256": {name: sha(EXP / name) for name in (
        "parser_progress_guard.py", "server_failure_capture.py", "raw_call_capture.py",
        f"{EXP.name}_inference.py", f"{EXP.name}_inference.ipynb", "config.yaml",
        "assets/parser_nonprogress_v9.json", "compare_runs.py",
    )},
    "saved_parser_replay": replay,
    "resume_preflight": resume,
    "kaggle_parser_guard_verified": False,
    "new_kaggle_run_started": False,
    "same_parser_conditions_as_saved_control": False,
    "prior_first_attempts_replaced": False,
    "local_evidence": ["artifacts/parser_guard_saved_replay.json", "artifacts/parser_guard_resume_preflight.json"],
}
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
metrics["evidence"]["parser_stop_remedy"] = proof
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
notes = EXP / "SESSION_NOTES.md"
heading = "## 2026-10-21: parser停止対策とversion 9からの再開準備"
assert heading not in notes.read_text()
with notes.open("a") as handle:
    handle.write(
        f"\n{heading}\n\n"
        f"- 記録日時: {now.astimezone(ZoneInfo('Asia/Tokyo')).isoformat()}。依頼: 「parser停止の対処をしてください」。契約をrequirementsの同日停止対策節へ追加。\n"
        "- 固定parserの配列解析でindexが進まない場合だけ例外にし、公式の既存エラー処理へ戻す。raw recorderとagentのファイルはversion 9と一致。モデルの不正な引数は補完しない。\n"
        "- 最初の検証でNotebook未同期、テスト側のメソッド名・停止しない入力の期待、plugin欠落時の例外表現を検出して修正し、最終の実験テストを再実行した。\n"
        "- `replay_v9_parser_guard.py`: 保存済み350入力を再生し、349件の既存parser出力が一致、停止した1件は元の本文を返して終了。protocol型を置換したローカル検証であり、実モデル生成ではない。\n"
        "- `fetch_v9_checkpoint.py`: 取得制限HTTP 429後に間隔を空けて継続し、697ファイルをSHA照合。`prepare_guard_resume.py`: archive復元後の全初回記録が一致し、17課題保持・112課題未開始・先頭requests_7205を確認。\n"
        f"- `make check-exp test-exp validate-exp EXP={EXP.name}`: lint/format、{args.tests_passed}テスト、strict検証を通過。Notebookも同期済み。\n"
        "- 修正前後を同一parser条件と扱わないよう、比較時はmanifestと再開履歴のparser差を拒否する。以前の実行status・解決数は変更せず、証拠をmetrics.json.evidence.parser_stop_remedyへ追加。\n"
        "- Kaggleへpush・新規実行は行っていない。次はquota・package照合後の未開始課題の継続で、plugin導入と再開位置を実機確認する。\n"
    )
print(json.dumps({"recorded": True, "tests_passed": args.tests_passed, "experiment_status_preserved": metrics["status"], "new_kaggle_run_started": False}))
