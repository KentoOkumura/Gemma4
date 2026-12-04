"""Record a verified Kaggle rebuild without enabling or launching training."""

import json
import re

import run_corpus_repair_20261102 as run

job = run.load(run.STATE)
assert job["phase"] == "verified"
proof = job["proof"]
assert proof["all_files_verified"] and proof["all_examples_verified"]
tests = (run.ART / ("v2-test-exp.log" if job["version"] == 2 else "test-exp.log")).read_text()
passed = int(re.search(r"(\d+) passed", tests)[1])
summary = {
    "at_jst": run.now(),
    "kernel": job["kernel"],
    "version": job["version"],
    "proof": proof,
    "downloaded_evidence": job["files"],
    "test_exp_passed": passed,
    "resource": "CPU",
    "training_started": False,
    "training_input_binding_changed": False,
    "next_action": (
        "Pin the repaired output and start new training from the fixed base after user approval"
    ),
}
run.save_json(run.ART / "assessment.json", summary)
run.execution.record({"repairs.corpus_rebuild_20261102": summary}, status="debug_completed")
link = "[教師2,148例の再構築・全件検証](artifacts/corpus_repair_20261102/assessment.json)"
message = (
    f"{summary['at_jst']} Kaggle CPUで教師2,148例（train 2,047・dev 101）の再構築・全件検証を完了。"
    f"元入力{proof['source_files_verified']}ファイル、再構築後{proof['output_files_verified']}ファイルをSHA照合し、"
    "全行の再読込と現在の編集だけのlabelsを検証。課題・repo・分割・順序・問題文・履歴・編集内容を保持し、除外0。"
    f"学習対象tokenは{proof['old_supervised_tokens']:,}から{proof['new_supervised_tokens']:,}へ修正。"
    "元出力を保持し、再学習・比較は未実施。 " + link
)
run.note(message)
next_action = (
    "Kaggleで検証済みの修復後教師を新しい学習入力として固定し、固定ベースから再学習する。"
    "v11とcheckpoint-95は旧教師による学習結果として保持し、修正版の再開元にしない。"
    "学習入力の切替と再学習は未実施。 " + link
)
session = run.EXP / "SESSION_NOTES.md"
text = session.read_text()
start = text.index("## 次のアクション\n")
session.write_text(text[:start] + "## 次のアクション\n\n" + next_action + "\n")
readme = run.EXP / "README.md"
lines = readme.read_text().splitlines()
for i, line in enumerate(lines):
    if line.startswith("- 次:"):
        lines[i] = "- 次: " + next_action
    elif line.startswith("- リスク:"):
        lines[i] = (
            "- リスク: 教師2,148例の修復と全件検証は完了したが、v11には旧学習の影響が残る。"
            "修復後教師で再学習し、比較するまで有効性は未判定。"
        )
    elif line.startswith("- 現在のdata/train Notebook"):
        lines[i] = (
            "- 教師の再構築はKaggleで完了。検証済み出力と実行証拠は "
            + link
            + " を参照する。旧入力を前提にした過去の起動処理は再実行しない。"
        )
readme.write_text("\n".join(lines) + "\n")
result = run.EXP / "result.md"
text = result.read_text().replace("## 実行証拠\n\n", "## 実行証拠\n\n- " + message + "\n\n", 1)
begin = text.index("## 次\n")
end = text.find("\n## ", begin + 1)
assert end > begin
result.write_text(text[:begin] + "## 次\n\n" + next_action + "\n" + text[end:])
report = run.ROOT / "docs/surveys/exp005-adapter-loss-mask_20261102.md"
text = report.read_text()
addition = (
    "2026-11-02追記（Kaggle全件検証後）: 下記3も完了し、"
    "保存済み全2,148例を内容・課題・分割を保持して再構築した。"
    "元入力と修復後出力の全ファイルSHA、全行の保存後再読込、現在の編集だけのlabelsを検証し、除外は0件。"
    "再学習と比較は未実施。[全件検証証拠](../../experiments/exp005_external_rebench_edit_sft/artifacts/corpus_repair_20261102/assessment.json)を参照する。"
)
text = text.replace("## 次のアクション\n\n", "## 次のアクション\n\n" + addition + "\n\n", 1)
text = text.replace(
    "保存済み全教師の再構築と再学習は未実施。",
    "このコード修正時点では保存済み全教師の再構築と再学習は未実施だった。",
)
report.write_text(text)
print(
    json.dumps(
        {
            "assessment": str(run.ART / "assessment.json"),
            "examples": 2148,
            "manifest_sha256": proof["manifest_sha256"],
            "training_started": False,
        }
    )
)
