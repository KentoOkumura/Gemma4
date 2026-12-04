"""Record current authorized preservation/resumption without changing experiment judgment."""

import json
import re

import run_comparison_20261031 as run
from prepare_comparison_preservation_20261101 import DIRECTORY
from prepare_comparison_v2_20261101 import V2


def main():
    saved = run.load(DIRECTORY / "run.json")
    resumed = run.load(V2 / "run.json") if (V2 / "run.json").exists() else None
    catalog = run.load(DIRECTORY / "dataset_registration.json")
    report = dict(
        at_jst=run.now(),
        preservation_phase=saved["phase"],
        preservation_kernel=saved["kernel"],
        preservation_version=saved["version"],
        source_version=1,
        target_version=2,
        original_results=147,
        remaining_first_comparison=187,
        catalog_dataset=catalog["dataset"],
        catalog_private=catalog["is_private"],
        catalog_ready=catalog["ready"],
        catalog_create_calls=catalog["create_calls"],
        authorization=(
            "2026-11-01 全ファイル検証とv2再開、および具体的な非公開Dataset登録をユーザーが明示承認"
        ),
        automation_status="PAUSED",
        experiment_judgment="pending",
        checks=dict(
            test_exp_passed=int(
                re.findall(
                    r"(\d+) passed",
                    (run.ART / "comparison_resume_test-exp_20261101.log").read_text(),
                )[-1]
            ),
            check_exp=True,
            strict_validation=True,
        ),
        evidence=dict(
            preservation=str((DIRECTORY / "run.json").relative_to(run.ROOT)),
            preservation_retry=str((DIRECTORY / "host_repair.json").relative_to(run.ROOT)),
            source_migration=str((V2 / "source_proof.json").relative_to(run.ROOT)),
        ),
    )
    if saved["phase"] == "verified":
        proof = run.load(DIRECTORY / "verification.json")
        report.update(
            source_files_verified=proof["source_files_verified"],
            verification_sha256=run.sha(DIRECTORY / "verification.json"),
            preservation_manifest_sha256=proof["manifest_sha256"],
            result_files_unchanged=147,
            environment_check_results_preserved=len(proof["result_sha256"]) - 147,
            all_published_files_present=saved["published_files_present"],
        )
    if resumed:
        report.update(
            inference_phase=resumed["phase"],
            inference_version=resumed["version"],
            inference_kernel=resumed["kernel"],
            pushed_at_jst=resumed.get("pushed_at_jst"),
            resume_confirmed=resumed.get("resume_confirmed", False),
        )
        report["evidence"]["inference"] = str((V2 / "run.json").relative_to(run.ROOT))
        log = V2 / "v2.log"
        if log.exists():
            assert run.sha(log) == resumed["log_sha256"]
            report["evidence"]["inference_log"] = str(log.relative_to(run.ROOT))
            for line in log.read_text().splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict) or "stage" not in event:
                    continue
                report["last_stage"] = event["stage"]
                if event["stage"] == "comparison_resumed":
                    assert event["inherited_results"] == 147
                    assert event["expected_remaining"] == 187
                    report["resume_evidence"] = event
    if saved["phase"] == "failed":
        report["preservation_failure"] = run.load(DIRECTORY / "host_repair.json")
    run.execution.save(run.ART / "comparison_resume_20261101.json", report)
    failed = saved["phase"] == "failed" or (resumed and resumed["phase"] == "failed")
    run.execution.record(
        {"execution.comparison_resume_20261101.current": report}, "failed" if failed else "running"
    )
    if resumed:
        message = (
            f"{report['at_jst']} v1保存出力2,111ファイルをKaggle CPUで全検証・保存し、"
            "元147結果のSHA完全一致と公開出力を確認。固定train v11 adapterと比較条件を維持し、"
            f"{resumed['pushed_at_jst']}に比較inference v2を1回push。"
            f"現在={resumed['phase']}、"
            f"実機での147件継承確認={resumed.get('resume_confirmed', False)}。"
        )
        action = "比較v2の入力検証、147件の継承と未処理187件の生成・採点をversion別ログで確認する。"
        if report.get("resume_evidence"):
            action = "147件の継承を確認済み。比較v2の未処理187件の生成・採点と途中保存を確認する。"
    elif saved["phase"] == "failed":
        message = (
            f"{report['at_jst']} CPU保存検証v1は取得前のホスト検査でERROR。"
            "こちらのallowlistがKaggle APIのwww.kaggleusercontent.comを誤って拒否した。"
            "ホスト対応と回帰テストを修正し、CPU検証v2の送信内容を検証済み。"
            "元147結果は保持。比較inference v2は未送信。"
        )
        action = (
            "CPU検証v2の追加retry承認後に1回実行し、"
            "全ファイル検証の成立後、承認済み比較v2を1回起動する。"
        )
    else:
        message = (
            f"{report['at_jst']} 承認された非公開カタログDatasetのreadyを確認し、"
            f"CPU保存検証v{saved['version']}を1回push。現在={saved['phase']}。"
            "検証対象はv1保存出力2,111ファイル、継承対象147結果。比較v2は未送信。"
        )
        action = (
            "CPU保存検証の完了と全出力の公開を確認し、"
            "147結果を継承して承認済み比較v2を1回起動する。"
        )
    action += "定期automationはPAUSED。 "
    link = "[保存検証と再開の証拠](artifacts/comparison_resume_20261101.json)"
    message += " " + link
    for name in ("SESSION_NOTES.md", "result.md"):
        path = run.EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(?<=## 現在の作業\n).*?(?=\n## コマンドログ)",
                "\n- " + message + "\n",
                text,
                flags=re.S,
            )
        heading = "コマンドログ" if name == "SESSION_NOTES.md" else "実行証拠"
        text = text.replace(f"## {heading}\n\n", f"## {heading}\n\n- {message}\n\n", 1)
        heading = "次のアクション" if name == "SESSION_NOTES.md" else "次"
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + action + link + "\n",
            text,
            count=1,
            flags=re.S,
        )
        path.write_text(text)
    path = run.EXP / "README.md"
    path.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + action + link, path.read_text(), count=1, flags=re.M)
    )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
