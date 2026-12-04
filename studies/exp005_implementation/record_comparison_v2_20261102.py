"""Record verified partial completion without adopting or completing the experiment."""

import json
import re
import shutil

import run_comparison_20261031 as run
from prepare_comparison_v2_20261101 import V2


def main():
    evidence = run.ART / "comparison_v2_evidence_20261102"
    assessment = run.load(evidence / "assessment.json")
    assert assessment["kaggle_status"] == "COMPLETE"
    assert assessment["remaining_first_comparison"] == 121
    assert assessment["inherited_result_hashes_unchanged"]
    assert not assessment["unfinished_attempts"]
    assert assessment["readouts"][-1]["partial"]
    hashes = run.load(evidence / "evidence_sha256.json")
    sealed = run.load(evidence / "comparison_sha256.json")
    for name, digest in hashes.items():
        assert run.sha(evidence / name) == digest
        if name != "comparison_sha256.json":
            assert sealed[name] == digest
    raw = (run.ART / "comparison_quota_20261102.json").read_text()
    quota = json.loads(raw[raw.index("[") :])
    paired = assessment["completed_common_public"]
    adapter = assessment["results"]["repeat_01/adapter/public"]
    job = run.load(V2 / "run.json")
    startup = V2 / "v2_startup.log"
    if not startup.exists():
        shutil.copyfile(V2 / "v2.log", startup)
    shutil.copyfile(evidence / "v2.log", V2 / "v2.log")
    job.update(
        phase="partial_saved",
        remote=run.load(evidence / "remote_after.json"),
        observed_at_jst=assessment["observed_at_jst"],
        log_sha256=assessment["log_sha256"],
        log_observation_timeout=False,
        outcome="complete_with_partial_evaluation",
        inherited_results=147,
        total_results=213,
        new_results=66,
        remaining_first_comparison=121,
        further_retry_authorized=False,
    )
    run.execution.save(V2 / "run.json", job)
    report = dict(
        recorded_at_jst=run.now(),
        kernel=job["kernel"],
        version=2,
        notebook_status="COMPLETE",
        comparison_complete=False,
        termination_reason=assessment["readouts"][-1]["reason"],
        original_results_unchanged=147,
        total_results=213,
        new_results=66,
        remaining=dict(
            base_public=0, base_external=0, adapter_public=83, adapter_external=38, total=121
        ),
        results=assessment["results"],
        completed_common_public=paired,
        output_integrity=dict(
            small_files_verified=assessment["verified_small_files"],
            sealed_files=assessment["sealed_files"],
            all_sealed_files_published=True,
            all_large_files_verified=False,
            manifest_sha256=assessment["manifest_sha256"],
            checksum_manifest_sha256=assessment["checksum_manifest_sha256"],
        ),
        quota=quota,
        automation_status="PAUSED",
        additional_push=False,
        experiment_judgment="pending",
        evidence=str((evidence / "assessment.json").relative_to(run.ROOT)),
    )
    artifact = run.ART / "comparison_v2_completion_20261102.json"
    run.execution.save(artifact, report)
    compact = {k: v for k, v in job.items() if k != "remote"}
    compact["remote_status"] = "COMPLETE"
    run.execution.record(
        {
            "execution.comparison_resume_20261101.inference": compact,
            "execution.comparison_resume_20261101.current.at_jst": run.now(),
            "execution.comparison_resume_20261101.current.inference_phase": "partial_saved",
            "execution.comparison_resume_20261101.current.latest_assessment": str(
                artifact.relative_to(run.ROOT)
            ),
            "execution.comparison_v2_completion_20261102": report,
        },
        "debug_completed",
    )
    link = "[比較v2の終了確認](artifacts/comparison_v2_completion_20261102.json)"
    message = (
        f"{report['recorded_at_jst']} 比較inference v2のCOMPLETEを確認。"
        "時間上限前に途中保存して正常終了し、比較全体は未完了。"
        "元147結果のSHA一致、新規66結果、累計213/334、残り121件を確認。"
        f"同じ公開{paired['tasks']}課題ではadapterなし{paired['base_resolved']}件・"
        f"あり{paired['adapter_resolved']}件解決。adapter条件は時間上限"
        f"{adapter['timeout_count']}件、その他のagent上限等"
        f"{len(adapter['errors']) - adapter['timeout_count']}件。"
        "未着手を失敗へ加算せず、全体の採否判断は保留。"
        f"小さな証拠{assessment['verified_small_files']}ファイルのSHAと、"
        f"manifest宣言{assessment['sealed_files']}ファイルの存在を照合。"
        "新出力の全ファイル内容検証は未実施。追加pushなし。 " + link
    )
    action = (
        "adapterありの時間・ターン上限到達の原因を保存ログで調べる。"
        "再開時は新出力の全ファイルをKaggleで検証して213結果を継承し、残り121件だけを継続する。"
        "追加retryの承認とGPU利用枠の確認が必要。定期automationはPAUSED。 " + link
    )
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
            lambda m: m[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        path.write_text(text)
    path = run.EXP / "README.md"
    text = re.sub(r"^- 次:.*$", "- 次: " + action, path.read_text(), count=1, flags=re.M)
    text = re.sub(
        r"^- リスク:.*$",
        "- リスク: adapterありの途中結果で時間・ターン上限への到達が多く、"
        "比較全体は未完了。原因の切り分けと残り課題の評価が必要。",
        text,
        count=1,
        flags=re.M,
    )
    path.write_text(text)
    print(
        json.dumps(
            dict(
                total=213,
                remaining=121,
                common_public={k: v for k, v in paired.items() if k != "ids"},
                adapter_error_counts=adapter["error_counts"],
                timeout_count=adapter["timeout_count"],
                verified_small_files=assessment["verified_small_files"],
                sealed_files=assessment["sealed_files"],
                quota=quota,
                evidence=str(artifact),
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
