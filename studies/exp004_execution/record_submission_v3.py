"""Record the single authorized seven-minute submission and preserve prior decisions."""

import hashlib
import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/submission_v3"
identity = json.loads((ROOT / "submission_identity.json").read_text())
audit = json.loads((ROOT / "result_audit.json").read_text())
before = json.loads((ROOT / "metrics_before_submission.json").read_text())
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
ref = identity["submission"]["ref"]
assert ref == "57825080" and identity["kernel_version"] == 3
assert audit["kernel_version"] == 3 and audit["output_matches_evaluated_zip"]
assert audit["all_notebook_cells_match"] and audit["source_and_config_match"]
assert "169 passed" in (ROOT / "final_local_checks.log").read_text()
assert "submission-status: pending" in (ROOT / "scoring_once.log").read_text()
assert "0 submissions remaining today." in (ROOT / "submit.log").read_text()
for key in ("cv", "public_lb", "private_lb", "status"):
    assert metrics.get(key) == before.get(key), key
for old_ref, record in before.get("submissions", {}).items():
    assert metrics["submissions"][old_ref] == record
for filename in ("config.yaml", f"{EXP.name}_submission.py"):
    target = ROOT / filename
    data = (EXP / filename).read_bytes()
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
assert hashlib.sha256((EXP / "config.yaml").read_bytes()).hexdigest() == (
    audit["manifest"]["config_sha256"]
)
record = metrics["submissions"][ref]
assert record["cv"] == 43 / 129 and record["submission_status"] == "pending"
record.update({
    "kernel": identity["kernel"], "kernel_version": 3, "output_file": "submission.zip",
    "submission_sha256": identity["submission_sha256"], "description": identity["message"],
    "monitor_started_at": identity["observed_at"], "scoring_elapsed_minutes": None,
    "scoring_elapsed_basis": "first_ref_specific_status_observation_to_terminal_observation",
    "notebook_runtime_seconds": None,
    "cv_evaluation": "generation_v8_public_129_first_attempts_128_finished_1_interrupted",
    "parser_guard_in_submission": False,
    "identity_evidence": "artifacts/submission_v3/submission_identity.json",
    "package_evidence": "evidence.submission_package_v3",
})
metrics["evidence"]["official_submission_v3"] = {
    "submission_ref": ref, "initial_observation": identity,
    "local_tests_passed": 169,
    "input_replacement_test": (
        "actual Notebook cells; no public input and two reordered unknown IDs; no model stubs"
    ),
    "local_smoke_passed": True, "kaggle_cpu_packaging_complete": True,
    "submitted_exactly_once": True,
    "user_authorization": "7分設定で評価済みのZIPを使って公式提出してください。",
    "periodic_monitoring_enabled": False,
    "fixed_ref_once_check": "pending",
    "remaining_submissions_today_reported_by_cli": 0,
    "unverified": ["official hidden scoring result", "hidden evaluation within 12 hours"],
}
metrics["evidence"]["submission_v3_preparation"].update({
    "submission_attempted": True, "submission_ref": ref,
    "cpu_packaging_kernel_version": 3,
    "successful_push_evidence": "artifacts/submission_v3/push.log",
})
metrics["notes"] = metrics["notes"].replace(
    "7分設定の公式提出・採否・実験完了は未判断。",
    f"7分設定を公式提出済み（ref {ref}、採点待ち）。採否・実験完了は未判断。",
)
path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n")

heading = "2026-10-31: 7分設定の評価済みZIPを公式提出"
anchor = "2026-10-31-7分設定の評価済みzipを公式提出"
link = f"[7分設定の公式提出](result.md#{anchor})"
path = EXP / "result.md"
text = path.read_text()
section = f"""## {heading}

ユーザーの明示依頼に従い、inference version 15で評価済みの7分ZIPを、\
CPU・offlineの提出Notebook version 3から1回提出した。refは`{ref}`、\
固定refで一度確認した採点状態は`pending`。Public/Private LBは未取得。\
今回の公開検証値は43/129で、提出別記録へ保存し、代表CV・旧提出・実験status・採否は保持した。

Kaggle出力は評価済みZIPとバイト単位で一致し、全8ファイル、Notebook全セル、metadata、source/configのSHAを照合した。169テスト、ZIP静的検証、ローカルNotebook実行が通過し、評価時の公式compile成功も確認済み。モデル生成や公開課題の再評価は行っていない。Notebookの処理はZIPの照合とコピーだけである。

7分設定の公開評価は128課題終了・初回中断1を含む。終了課題の生成時間からhidden評価が12時間以内に完走すると確定はできず、今回の公式採点で確認する。採点待ちを成功スコアとして扱わない。定期監視は設定していない。

実行・ZIP証拠は`metrics.json.evidence.submission_package_v3`、提出別値は`metrics.json.submissions["{ref}"]`、提出前後の照合は[提出番号の特定](artifacts/submission_v3/submission_identity.json)を参照。次は同じrefの公式結果確認と、ユーザーによる採否・実験完了の判断。

"""
if f"## {heading}" not in text:
    text = text.replace("## 実行証拠\n\n", "## 実行証拠\n\n" + section, 1)
    text = text.replace(
        "最新の提出結果は[公式採点のタイムアウト]",
        f"最新の提出は[7分設定の公式提出](#{anchor})。8分設定の提出結果は[公式採点のタイムアウト]",
        1,
    )
path.write_text(text)

path = EXP / "README.md"
lines = path.read_text().splitlines()
for i, line in enumerate(lines):
    if line.startswith("- 次: "):
        lines[i] = (
            f"- 次: {link}の同じrefで採点結果を確認する。"
            "公開比較と公式結果をもとに採否・実験完了はユーザーが判断する。"
            "進捗は[現在の作業](SESSION_NOTES.md#現在の作業)を参照。"
        )
path.write_text("\n".join(lines) + "\n")

path = EXP / "SESSION_NOTES.md"
text = path.read_text()
current = (
    f"- 2026-10-31、承認済みの{link}を1回実行。ref `{ref}`は`pending`。"
    "評価済みZIPの完全一致とCPU実行終了を確認済み。次は同じrefで公式結果を確認する。"
    "定期監視は設定せず、採否・実験完了は未判断。以下は当時の履歴。\n\n"
)
if current not in text:
    text = text.replace("## 現在の作業\n\n", "## 現在の作業\n\n" + current, 1)
    start = text.index("## 次のアクション\n\n")
    end = text.index("\n### ", start)
    text = text[:start] + (
        f"## 次のアクション\n\n1. {link}の固定refで公式結果を確認して記録する。\n"
        "2. 公開課題比較と公式結果をもとに採否・実験完了をユーザーが判断する。\n"
        "定期監視は設定しない。\n"
    ) + text[end:]
    text += f"""
### {heading}

- 依頼原文: 「7分設定で評価済みのZIPを使って公式提出してください。」。\
`prepare_submission_v3.py`で固定ZIPと8ファイル・7分上限・公式compile成功を照合した。\
設定差分は提出参照とbootstrapだけ。評価時設定を\
`artifacts/submission_v3/evaluation_config_before_submission.yaml`に保存し、\
推論sourceは変更していない。
- `make check-exp test-exp validate-exp`は169テストと静的・契約検証が通過。\
`make execute-notebook-local NOTEBOOK=submission EXTRA_ARGS='--allow-local'`、\
`make submit-check`も通過。Notebookは入力不在と未知IDへの差し替えを含む実セルのテストを実施した。
- `make prepare-kaggle-notebooks EXTRA_ARGS='--notebook submission --no-src --run-on-push'`、\
`make push-kaggle-notebook NOTEBOOK=submission`でversion 3を配置。\
CPU・offline実行はCOMPLETE。`audit_submission_v3.py output --kernel-version 3`で\
実versionの出力・manifest、全セル・metadata、source/config SHAを照合した。\
Notebook全体の実行時間は未取得。
- `audit_submission_v3.py before --kernel-version 3`で提出直前一覧を保存し、\
`make submit-code EXP={EXP.name} KERNEL={identity['kernel']} \
KERNEL_VERSION=3 OUTPUT_FILE=submission.zip MESSAGE='{identity['message']}'`を1回実行。\
CLIは「0 submissions remaining today.」のみで成功文言がなかったが、\
`after`のAPI差分から新規ref `{ref}`を一意に確認した。再送はしていない。
- 提出日時は`{identity['submission']['date']}+00:00`、\
初回ref固定観測は`{identity['observed_at']}`。\
`monitor_submission.py --submission-ref {ref} --once`でも`pending`、LBなし。\
採点所要時間は未確定で、定期監視は追加していない。
- `record-exp SUBMISSION_REF={ref} CV=0.3333333333333333`の後、\
同じrefで`record-submission`へ引き渡した。旧ref・代表CV/LB・実験statusが\
更新前の保存内容と一致することを検証した。証拠は`artifacts/submission_v3/`に分離し、\
旧提出の証拠は上書きしていない。
"""
path.write_text(text)
print(f"Recorded submission {ref}: pending; previous experiment values preserved")
