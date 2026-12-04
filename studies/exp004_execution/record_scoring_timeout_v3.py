"""Record the confirmed seven-minute scoring timeout without changing the agent."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/submission_v3"
REF = "57825080"
failure_path = OUT / f"scoring_timeout_{REF}.json"
failure = json.loads(failure_path.read_text())
timing_path = OUT / "public_timing_for_timeout.json"
timing = json.loads(timing_path.read_text())
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
preserved = {key: metrics.get(key) for key in ("cv", "public_lb", "private_lb", "status")}
old_refs = {key: value for key, value in metrics["submissions"].items() if key != REF}
record = metrics["submissions"][REF]
assert record["submission_status"] == "runtime_limit_exceeded"
assert record["public_lb"] is None and record["private_lb"] is None
assert record["cv"] == 43 / 129
assert failure["download_submission"]["matches_evaluated_zip"]
assert failure["download_submission"]["sha256"] == record["submission_sha256"]
manifest = failure["packaging_manifest"]
assert hashlib.sha256((EXP / "config.yaml").read_bytes()).hexdigest() == manifest["config_sha256"]
source = EXP / f"{EXP.name}_submission.py"
assert hashlib.sha256(source.read_bytes()).hexdigest() == manifest["source_sha256"]
log = (OUT / "scoring_once_20261102.log").read_text().splitlines()
first_terminal = next(
    line.split(" ", 1)[0]
    for line in log
    if "submission-status: error" in line and f"ref: {REF}" in line
)
elapsed = round(
    (
        datetime.fromisoformat(first_terminal)
        - datetime.fromisoformat(record["monitor_started_at"])
    ).total_seconds()
    / 60,
    2,
)
record.update(
    {
        "raw_api_status": failure["get_submission"]["api_status"],
        "error_description": failure["get_submission"]["error_description"],
        "failure_reason": "runtime_limit_exceeded",
        "root_cause": "unidentified: aggregate hidden runtime versus stalled operation",
        "first_terminal_observed_at": first_terminal,
        "error_detail_observed_at": failure["observed_at"],
        "scoring_elapsed_minutes": elapsed,
        "scoring_elapsed_basis": (
            "first_ref_specific_status_observation_to_terminal_observation_upper_bound"
        ),
        "scoring_elapsed_note": (
            "Includes queue and unmonitored interval; "
            "not actual hidden execution time or failure time."
        ),
        "failure_evidence": str(failure_path.relative_to(EXP)),
        "hidden_elapsed_seconds": None,
    }
)
official = metrics["evidence"]["official_submission_v3"]
official["terminal_observation"] = failure | {
    "artifact": str(failure_path.relative_to(EXP)),
    "artifact_sha256": hashlib.sha256(failure_path.read_bytes()).hexdigest(),
    "first_terminal_observed_at": first_terminal,
    "agent_code_changed": False,
}
official["public_timing_readout"] = timing | {
    "artifact": str(timing_path.relative_to(EXP)),
    "public_task_deadline_effective": True,
    "not_evidence_of_hidden_parser_failure": True,
}
official["unverified"] = [
    "hidden task count and failure stage",
    "hidden parser progress",
    "actual hidden execution time",
]
metrics["notes"] = metrics["notes"].replace(
    "7分設定を公式提出済み（ref 57825080、採点待ち）。",
    "7分設定の公式ref 57825080は時間制限超過でLB未取得。"
    "公開の課題時間上限は動作しており最大420.10秒。hidden側の詳細原因は未特定。",
)
metrics["updated_at"] = datetime.now(UTC).isoformat()
assert {key: metrics.get(key) for key in preserved} == preserved
assert {key: value for key, value in metrics["submissions"].items() if key != REF} == old_refs
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")

heading = "2026-11-02: 7分設定の公式採点も時間制限超過"
anchor = "2026-11-02-7分設定の公式採点も時間制限超過"
link = f"[7分設定の公式採点の時間制限超過](result.md#{anchor})"
path = EXP / "result.md"
text = path.read_text()
section = (
    f"## {heading}\n\n"
    "提出ref `57825080`の詳細APIと一覧APIで、時間制限超過を確認した。"
    "APIの生statusはCOMPLETEだがエラー本文があり、Public/Private LBは空欄のため、"
    "採点成功ではなく`runtime_limit_exceeded`と記録する。"
    "提出ファイルを再取得し、評価済み7分ZIPとバイト単位・SHAの完全一致を確認した。"
    "コピー用CPU Notebookは提出前に正常終了済み。今回のversion指定status APIは404で、"
    "この404を採点失敗の原因とは扱わない。\n\n"
    "公開終了128課題では7分上限が働き、agent実行時間の最大は420.096秒、"
    "421秒を超えた課題は0、7分のsession timeout記録は50件だった。"
    "生成処理合計は11時間36分54秒で、12時間との差は約23分6秒。"
    "この合計には各課題のsandbox準備を含むが、中断した1課題と共通session準備は含まない。"
    "別計測のパッチ採点31分25秒を、公式agent時間予算へ加算して原因と断定しない。\n\n"
    "7分への変更が未反映だったという証拠はない。今回確認できたのは、"
    "評価済みの7分構成でも公式評価を時間内に完走できなかったこと。"
    "hidden課題数・各課題の所要時間・停止位置が得られず、"
    "総時間の積み上がりとparser等の停止を区別できない。"
    "公開実測からhiddenの原因や必要な次の分数を確定しない。\n\n"
    "構造化された証拠は`metrics.json.evidence.official_submission_v3.terminal_observation`と"
    '同`public_timing_readout`、提出別状態は`metrics.json.submissions["57825080"]`。'
    "実験status・代表CV・公開43/129・過去提出を保持した。"
    "次はこの結果を踏まえて時間予算を再変更するかのユーザー判断。"
    "モデル・thinking・生成上限・7分設定の変更、再実行・再提出・定期監視は行っていない。\n\n"
)
if f"## {heading}" not in text:
    text = text.replace("## 実行証拠\n\n", "## 実行証拠\n\n" + section, 1)
    text = text.replace(
        "固定refで一度確認した採点状態は`pending`。Public/Private LBは未取得。",
        f"提出直後は`pending`だった。その後[時間制限超過](#{anchor})を確認し、LBは未取得。",
        1,
    )
    text = text.replace(
        "今回の公式採点で確認する。採点待ちを成功スコアとして扱わない。",
        f"今回も[公式採点の時間制限超過](#{anchor})となった。",
        1,
    )
    text = text.replace(
        "次は同じrefの公式結果確認と、ユーザーによる採否・実験完了の判断。",
        f"公式結果は[時間制限超過](#{anchor})を参照。採否・実験完了は未判断。",
        1,
    )
path.write_text(text)

path = EXP / "README.md"
lines = path.read_text().splitlines()
for i, line in enumerate(lines):
    if line.startswith("- 次: "):
        lines[i] = (
            f"- 次: {link}を踏まえ、時間予算を再変更するかをユーザーが判断する。"
            "実験の採否・完了は未判断。進捗は[現在の作業](SESSION_NOTES.md#現在の作業)を参照。"
        )
path.write_text("\n".join(lines) + "\n")

path = EXP / "SESSION_NOTES.md"
text = path.read_text()
current = (
    f"- 2026-11-02、ユーザーのタイムアウト連絡を受け、{link}をref `{REF}`で確認。"
    "提出ZIPは評価済み7分版と一致し、公開実行の7分上限も動作している。"
    "LB未取得、hidden側の詳細原因は不明。次は時間予算を再変更するかの判断。"
    "再実行・再提出・設定変更・定期監視は行っていない。以下は当時の履歴。\n\n"
)
if current not in text:
    text = text.replace("## 現在の作業\n\n", "## 現在の作業\n\n" + current, 1)
    start = text.index("## 次のアクション\n\n")
    end = text.index("\n### ", start)
    text = (
        text[:start]
        + (
            f"## 次のアクション\n\n1. {link}を踏まえ、"
            "時間予算を再変更するかをユーザーが判断する。\n"
            "2. 方針が決まった場合だけ契約を改訂する。現行の生成設定と評価済みZIPは保持する。\n"
            "採否・実験完了は未判断。定期監視は設定しない。\n"
        )
        + text[end:]
    )
    text += (
        f"\n### {heading}\n\n"
        "- ユーザーの依頼原文: 「タイムアウトしました」。"
        f"`monitor_submission.py --submission-ref {REF} --once`で失敗を確認。"
        f"最初の失敗観測は`{first_terminal}`、詳細取得は`{failure['observed_at']}`。\n"
        "- `inspect_scoring_timeout_v3.py`でref固定の詳細・一覧・提出ZIPを取得。"
        f"エラー本文: {failure['get_submission']['error_description']}\n"
        "- 提出ZIPは評価済みZIPと完全一致。公開agentの最大時間と7分timeout件数を"
        "`readout_submission_v3_timeout.py`で保存結果から再集計した。"
        "結果は`artifacts/submission_v3/public_timing_for_timeout.json`。\n"
        f"- 初回ref固定観測から今回の失敗観測までは{elapsed}分。"
        "定期監視なしの未観測区間とqueueを含む上限で、実際の採点時間・失敗時刻ではない。"
        "hidden実行時間は未取得。\n"
        "- `record-exp`へ同じref、runtime_limit_exceeded、Public/Private LB=nullを渡し、"
        "`record-submission`で同じ提出行を更新する。代表値・公開CV・旧ref・実験statusは保持。"
        "設定変更や新規Kaggle実行は行っていない。\n"
    )
path.write_text(text)
print(
    json.dumps(
        {
            "submission_ref": REF,
            "status": record["submission_status"],
            "scoring_elapsed_minutes_upper_bound": elapsed,
            "agent_seconds_max": timing["agent_seconds_max"],
            "preserved": preserved,
        },
        ensure_ascii=False,
        indent=2,
    )
)
