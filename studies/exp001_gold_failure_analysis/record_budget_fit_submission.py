"""Record the exact approved submission without changing experiment adoption."""

import argparse
import json
import re
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP_NAME = "exp001_budget_fit_baseline"
EXP = ROOT / "experiments" / EXP_NAME
parser = argparse.ArgumentParser()
parser.add_argument("--submission-ref", required=True)
args = parser.parse_args()
if not args.submission_ref.isdigit():
    raise ValueError("Submission ref must be numeric")
observed = json.loads((EXP / "artifacts/submission_ref_current.json").read_text())
if observed["submission_ref"] != args.submission_ref:
    raise ValueError("Ref differs from the explicitly selected submission")
metrics = json.loads((EXP / "metrics.json").read_text())
package = metrics["evidence"]["submission_packaging"]["runs"]["1"]
rescore = metrics["evidence"]["evaluation_environment_repair"]["runs"]["rescore_v1"]
if not package["zip_matches_original"] or package["worker_status"] != "COMPLETE":
    raise ValueError("CPU submission package is not verified")
source_evidence = (
    metrics["evidence"].get("competition_submissions", {}).get(args.submission_ref, {})
)
monitor_started = source_evidence.get("monitor_started_at", observed["observed_at"])
submitted = datetime.fromisoformat(observed["submitted_at"])
if submitted.tzinfo is None:
    # Kaggle's API datetime field is UTC; the SDK returns a naive datetime.
    submitted = submitted.replace(tzinfo=UTC)
status = "error" if observed["error_description"] else observed["submission_status"]
terminal = status in {
    "complete",
    "error",
    "failed",
    "cancelled",
    "canceled",
    "runtime_limit_exceeded",
    "notebook_unhandled_error",
}
source_evidence.update(
    {
        "kernel": package["kernel"],
        "kernel_version": package["kernel_version"],
        "kernel_version_url": "https://www.kaggle.com" + observed["url"],
        "submission_sha256": package["submission_sha256"],
        "cv_evaluation_kind": rescore["summary"]["evaluation_kind"],
        "cv_source_run": "rescore_v1",
        "original_generation_kernel_version": 2,
        "reference_audit_kernel_version": 7,
        "monitor_started_at": monitor_started,
        "observed_at": observed["observed_at"],
        "packaging_elapsed_seconds": package["manifest"]["notebook_runtime_seconds"],
        "raw_manifest_timing_scope": (
            "Starts after imports/bootstrap and measures ZIP packaging; "
            "full notebook runtime is not measured."
        ),
    }
)
if terminal:
    first_terminal_observed = source_evidence.get(
        "first_terminal_observed_at", observed["observed_at"]
    )
    elapsed = (
        datetime.fromisoformat(first_terminal_observed) - datetime.fromisoformat(monitor_started)
    ).total_seconds() / 60
    source_evidence["first_terminal_observed_at"] = first_terminal_observed
    source_evidence["scoring_elapsed_minutes"] = elapsed
    source_evidence["scoring_elapsed_basis"] = (
        "First ref-specific status check to first observed terminal status. "
        "An upper bound including queueing and monitoring gaps; "
        "the actual completion timestamp and execution duration are unavailable."
    )
    source_evidence["error_description"] = observed["error_description"]
assignment = f"competition_submissions.{args.submission_ref}=" + json.dumps(
    source_evidence, ensure_ascii=False
)
extra = shlex.join(
    [
        "--submission-status",
        status,
        "--submitted-at",
        submitted.isoformat(),
        "--notes",
        "Initial official agent ZIP submitted; public saved-patch score retained separately.",
        "--evidence",
        assignment,
    ]
).replace("$", "$$")
subprocess.run(
    [
        "make",
        "record-exp",
        f"EXP={EXP_NAME}",
        f"SUBMISSION_REF={args.submission_ref}",
        f"CV={rescore['summary']['resolution_rate']}",
        "PUBLIC_LB="
        + str(
            float(observed["public_lb"])
            if status == "complete" and observed["public_lb"] is not None
            else "null"
        ),
        "PRIVATE_LB="
        + str(
            float(observed["private_lb"])
            if status == "complete" and observed["private_lb"] is not None
            else "null"
        ),
        f"EXTRA_ARGS={extra}",
    ],
    cwd=ROOT,
    check=True,
)
notes = f"submission_status={status}; cv_evaluation=saved_patches_in_repaired_public_environment"
if terminal:
    notes += f"; scoring_elapsed_minutes={elapsed:.2f}"
    notes += "; scoring_elapsed_basis=first_status_check_to_terminal_observation_upper_bound"
subprocess.run(
    [
        "make",
        "record-submission",
        f"EXP={EXP_NAME}",
        f"SUBMISSION_REF={args.submission_ref}",
        f"SUBMISSION={EXP / 'artifacts/kaggle_submission_v1/submission.zip'}",
        f"EXTRA_ARGS=--notes '{notes}'",
    ],
    cwd=ROOT,
    check=True,
)


def replace_section(path, title, body):
    text = path.read_text()
    pattern = rf"(?ms)^## {re.escape(title)}\n.*?(?=^## |\Z)"
    section = f"## {title}\n\n{body}\n\n"
    match = re.search(pattern, text)
    if match:
        # The recorder owns the first two summary paragraphs. Preserve later
        # interpretation and user decisions when refreshing the same ref.
        existing_body = match.group().split("\n", 1)[1].strip()
        paragraphs = existing_body.split("\n\n", 2)
        if len(paragraphs) == 3:
            section += paragraphs[2].rstrip() + "\n\n"
        text = re.sub(pattern, lambda _: section, text)
    else:
        text = text.rstrip() + "\n\n" + section
    path.write_text(text.rstrip() + "\n")


outcome = (
    "採点終了とPublic LBを確認した。結果の数値と証拠はmetricsの当該submission refを参照する。"
    if status == "complete"
    else "採点が失敗または取消で終了した。LBは未取得で、取得した失敗理由はmetricsへ保存した。"
    if terminal
    else "提出を受け付け済みで、API状態はpending。"
    "待機と採点実行中の区別は確認できない。Public LBは未取得。"
)
decision = (
    "本実験の完了判断は[ユーザー判断](#ユーザー判断)を参照する。"
    if metrics["status"] == "completed"
    else "実験の採用・完了は未判断。"
)
replace_section(
    EXP / "result.md",
    "初回の公式提出",
    (
        f"submission ref `{args.submission_ref}`。提出元はCPU Notebook "
        "`kentookumura/exp001-budget-fit-baseline-submission` version 1の `submission.zip`。"
        "Kaggle実機で元と同じZIPを出力し、source/configと全4ファイルのSHAを照合して提出した。"
        f"{outcome} 正本は `metrics.json.submissions.{args.submission_ref}` と "
        f"`evidence.competition_submissions.{args.submission_ref}`。\n\n"
        "提出別CV欄は保存解答のCPU再採点値で、元の代表CVは保持する。"
        "公開課題と非公開課題の集合・評価環境・生成条件が異なるため、"
        f"1回の提出だけでCV/LBの相関やモデル改善を判断しない。{decision}"
    ),
)
session_path = EXP / "SESSION_NOTES.md"
session = session_path.read_text()
current_paragraph = (
    f"初回公式提出ref `{args.submission_ref}`。{outcome} "
    "CPU提出Notebookの実行証拠、採点状態・CV/LBの正本は[metrics.json](metrics.json)、"
    "解釈は[result.md](result.md#初回の公式提出)。公開129件のGPU再生成は行っていない。"
    "基準採用と実験完了は未判断。[次のアクション](#次のアクション)を参照。"
)
next_paragraph = (
    f"submission ref `{args.submission_ref}` の公式採点結果と公開評価の条件差を確認し、"
    "基準採用と実験完了をユーザーが判断する。"
    if terminal
    else f"submission ref `{args.submission_ref}` だけを監視し、"
    "採点終了後に取得したLBまたは失敗状態を記録する。"
    "保存済み解答の再採点値との評価条件の差を併記する。基準採用と実験完了は未判断。"
)
# Update only the submission paragraphs, preserving independent EDA and other
# work recorded in the same current/next-action sections.
session = re.sub(
    rf"(?m)^初回公式提出ref `{re.escape(args.submission_ref)}`.*$",
    lambda _: current_paragraph,
    session,
)
session = re.sub(
    rf"(?m)^submission ref `{re.escape(args.submission_ref)}`.*$",
    lambda _: next_paragraph,
    session,
)
session_path.write_text(session)
readme_path = EXP / "README.md"
readme = readme_path.read_text()
replacement = (
    "参照解不合格の原因調査、CPU監査と保存パッチの再採点を確認した。"
    f"ユーザー承認による初回公式提出ref `{args.submission_ref}`。{outcome} "
    "次の作業は[SESSION_NOTES.md](SESSION_NOTES.md#次のアクション)、"
    "現在の解釈は[result.md](result.md#初回の公式提出)を参照する。"
)
readme = re.sub(r"(?m)^課題別証拠と集計の照合.*$", lambda _: replacement, readme)
readme = re.sub(r"(?m)^参照解不合格の原因調査、CPU監査.*$", lambda _: replacement, readme)
readme_path.write_text(readme)
session_path = EXP / "SESSION_NOTES.md"
event = (
    f"### {observed['observed_at']}: 提出ref {args.submission_ref} の採点状態\n\n"
    f"- 状態 `{status}` を当該refで確認。元のAPI提出時刻は `{observed['submitted_at']}` "
    f"（UTC）、timezone付き記録は `{submitted.isoformat()}`。\n"
    "- 先にrecord-expへ当該refの公開再採点値・取得したLBと状態を渡し、"
    "同じrefでrecord-submissionを更新。元の代表CVと実験statusは変更しない。\n"
)
session = session_path.read_text()
if "\n## コマンドログ\n" not in session:
    raise ValueError("Session log heading is missing")
session_path.write_text(session.replace("\n## コマンドログ\n", "\n## コマンドログ\n\n" + event, 1))
print(
    json.dumps(
        {"submission_ref": args.submission_ref, "submission_status": status, "terminal": terminal}
    )
)
