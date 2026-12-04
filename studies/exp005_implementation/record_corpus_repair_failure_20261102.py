"""Record the failed first run and the validated fix awaiting retry approval."""

import re

import run_corpus_repair_20261102 as run

job = run.load(run.STATE)
assert job["version"] == 1 and job["phase"] == "stopped_retry_not_authorized"
preflight = run.load(run.ART / "v2-preflight.json")
metadata, package = run.verify_package()
assert package == preflight["package"]
assert preflight["previous_version"]["version_status"]["status"] == "ERROR"
tests = (run.ART / "v2-test-exp.log").read_text()
assert " failed" not in tests and "FAILED" not in tests
passed = int(re.search(r"(\d+) passed", tests)[1])
for filename, marker in (
    ("v2-check-exp.log", "files already formatted"),
    ("v2-validate-exp.log", "experiment validation passed (strict)"),
    ("v2-notebook-test.log", "Reading"),
):
    text = (run.ART / filename).read_text()
    assert marker in text and "Traceback" not in text
local = run.load(run.ART / "local_check.json")
assert local["transport"]["verified_file_count"] == 8
assert local["actual_tokenizer_cases"] == 12 and local["saved_sample_rows"] == 5
assessment = {
    "at_jst": run.now(),
    "kernel": job["kernel"],
    "failed_version": 1,
    "failure_observed_at_jst": job["observed_at_jst"],
    "reason": "FileNotFoundError: dataset uses flattened tokenizer paths, v1 assumed directories",
    "processed_examples": 0,
    "original_source": preflight["source"],
    "original_source_preserved": True,
    "fix": ("Reuse verified_teacher_tokenizer_input to verify 8 files and restore directories"),
    "intended_retry_version": 2,
    "retry_authorized": False,
    "retry_pushed": False,
    "plan_sha256": preflight["plan_sha256"],
    "package": package,
    "test_exp_passed": passed,
    "local_check": local,
    "kaggle_all_examples_verified": False,
    "training_started": False,
}
run.save_json(run.ART / "v2-prepared-assessment.json", assessment)
run.execution.record(
    {"repairs.corpus_rebuild_20261102": {**job, "repair_preparation": assessment}}, status="failed"
)
link = "[失敗原因と修正版の検証](artifacts/corpus_repair_20261102/v2-prepared-assessment.json)"
message = (
    f"{assessment['at_jst']} 再構築用corpus_repair v1はtokenizer入力のFileNotFoundErrorでERROR。"
    "Dataset内の平坦なファイル名を階層パスとして読んだ実装不備で、教師処理前に停止した。"
    "元の教師2,148例は保持。既存の検証済み読込処理へ統一し、8ファイルのSHA・"
    f"実tokenizerの12ケース・保存済み5例・test-exp {passed}件・check-exp・strict validate-exp・"
    "Notebook変換とv2送信パッケージを検証。Kaggle全件再構築・検証は未完了。"
    "同じ対象の追加retryは別途承認というユーザー指定に従い、v2の追加pushだけ承認待ち。 " + link
)
run.note(message)
next_action = (
    "修正版corpus_repair v2を1回実行する承認を得た後、Kaggleで教師2,148例を再構築・全件検証する。"
    "課題・分割・問題文・履歴・編集を保持し、除外はしない。成功後に固定ベースからの再学習を判断する。"
    "旧corpus・v11・checkpoint-95は修復済みと扱わない。 " + link
)
readme = run.EXP / "README.md"
lines = readme.read_text().splitlines()
for index, line in enumerate(lines):
    if line.startswith("- 次:"):
        lines[index] = "- 次: " + next_action
    elif line.startswith("- 現在のdata/train Notebook"):
        lines[index] = (
            "- 現在のdata/train Notebookは損失対象の修正版。教師の再構築v1は入力読込で失敗し、"
            "修正版v2の追加実行承認待ち。旧入力を前提とする起動処理は再実行しない。 " + link
        )
readme.write_text("\n".join(lines) + "\n")
result = run.EXP / "result.md"
text = result.read_text().replace("## 実行証拠\n\n", "## 実行証拠\n\n- " + message + "\n\n", 1)
start = text.index("## 次\n")
end = text.find("\n## ", start + 1)
assert end > start
result.write_text(text[:start] + "## 次\n\n" + next_action + "\n" + text[end:])
print(f"Recorded v1 failure and prepared v2; {passed} tests passed; no retry pushed")
