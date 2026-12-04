"""Reconcile downloaded v1 evidence and record the tested cleanup repair."""

import json
import re
from collections import Counter
from pathlib import PurePosixPath

import run_comparison_20261031 as run


def main():
    evidence = run.ART / "comparison_v1_evidence_20261101"
    assessment = run.load(evidence / "assessment.json")
    hashes = run.load(evidence / "evidence_sha256.json")
    receipt = run.load(evidence / "comparison_sha256.json")
    summaries = {}
    for name, expected in hashes.items():
        path = evidence / name
        assert run.sha(path) == expected
        if name in receipt:
            assert expected == receipt[name]
        if not name.startswith("repeat_") or not name.endswith("/result.json"):
            continue
        value = run.load(path)
        parts = PurePosixPath(name).parts
        group = parts[1] + "/" + ("public" if parts[4] == "agent" else "external")
        row = summaries.setdefault(
            group,
            dict(records=0, resolved=0, states=Counter(), execution_errors=[], agent_errors=[]),
        )
        row["records"] += 1
        row["resolved"] += bool(value.get("resolved"))
        row["states"][value["state"]] += 1
        problem = dict(
            instance_id=value["instance_id"],
            state=value["state"],
            error=value.get("error") or value.get("error_message"),
        )
        if value["state"] not in {"completed", "finished"}:
            row["execution_errors"].append(problem)
        elif problem["error"]:
            row["agent_errors"].append(problem)
    assert summaries["base/public"]["records"] == 129
    assert summaries["base/external"]["records"] == 18
    assert not any(key.startswith("adapter/") for key in summaries)
    assessment["results"] = summaries
    assessment["local_reconciled_at_jst"] = run.now()
    run.execution.save(evidence / "assessment.json", assessment)

    validation = {}
    for target, marker in (
        ("check-exp", "files already formatted"),
        ("test-exp", " passed"),
        ("validate-exp", "experiment validation passed (strict)"),
    ):
        path = run.ART / f"comparison_cleanup_{target}_20261101.log"
        text = path.read_text()
        assert marker in text and "FAILED" not in text and " failed" not in text
        validation[target] = dict(path=str(path.relative_to(run.ROOT)), sha256=run.sha(path))
        if target == "test-exp":
            validation[target]["passed"] = int(re.findall(r"(\d+) passed", text)[-1])
    repair = run.load(run.ART / "comparison_cleanup_repair_20261101/proof.json")
    assert repair["repaired_source_sha256"] == run.sha(run.SOURCE)
    job = run.load(run.STATE)
    assert run.sha(run.EXP / "config.yaml") == job["package"]["config_sha256"]
    protected = run.load(run.ART / "comparison_setup_20261031.json")["protected_training_sha256"]
    assert all(run.sha(run.ROOT / name) == digest for name, digest in protected.items())
    findings = dict(
        recorded_at_jst=run.now(),
        observation=str((evidence / "assessment.json").relative_to(run.ROOT)),
        observation_sha256=run.sha(evidence / "assessment.json"),
        kernel=job["kernel"],
        version=1,
        remote_status="ERROR",
        cause=assessment["cause"],
        planned_deadline_partial=True,
        adapter_application_verified=assessment["adapter_probability_check"]["verified"],
        results=summaries,
        remaining_first_comparison=dict(base_public=0, base_external=20, adapter=167, total=187),
        paired_effect_evaluated=False,
        saved_checksum_files=assessment["sealed_files"],
        small_files_verified=assessment["verified_small_files"],
        full_saved_output_verified=False,
        partial_readout_in_saved_checksum=False,
        repair=repair,
        validation=validation,
        protected_training_unchanged=True,
        retry_pushed=False,
        continuation_ready=False,
        next_action=(
            "Verify all sealed v1 comparison files on Kaggle, preserve the 147 existing results, "
            "then prepare a source-contract migration limited to this cleanup/readout repair. "
            "Obtain the user's additional retry approval before inference v2 push."
        ),
    )
    artifact = run.ART / "comparison_failure_20261101.json"
    run.execution.save(artifact, findings)
    compact = {key: value for key, value in job.items() if key != "remote"}
    compact["remote_status"] = "ERROR"
    compact["diagnosis"] = str(artifact.relative_to(run.ROOT))
    run.execution.record(
        {
            "execution.comparison_20261031": compact,
            "execution.comparison_failure_20261101": findings,
        },
        "failed",
    )
    message = (
        f"{findings['recorded_at_jst']} 比較inference v1は期限前の途中保存後、"
        "vLLMログを同じパスへcopy2したSameFileErrorでERROR。"
        "終了処理でログを別ファイルへ退避し、公式stopによる削除後に戻してmanifestを更新するよう修正。"
        "adapter未着手を0件解決・退行と表示する集計も修正。"
        "baseは公開129課題中55件解決、外部18課題中5件解決。adapter条件は未着手だが、"
        "固定v11 adapterの入力照合と出力確率への適用は確認済み。"
        "小さな証拠296ファイルのSHA一致を確認したが、保存全2,108ファイルの検証は未了。"
        "末尾のpaired_results.jsonは保存checksumに未反映。"
        f"check-exp・test-exp {validation['test-exp']['passed']}件・strict validation通過。"
        "学習・生成・採点条件は維持。追加pushなし、automationはPAUSED。"
        " [失敗と修正の証拠](artifacts/comparison_failure_20261101.json)"
    )
    next_action = (
        "v1保存出力をKaggle上で全ファイル検証し、既存147件を保持する。"
        "終了処理だけのsource変更を明示して再開入力を整え、残り187件の推論を継続する。"
        "同対象への追加retry pushは既存のユーザー指定に従い別途承認を得る。"
        " [失敗と修正の証拠](artifacts/comparison_failure_20261101.json)"
    )
    notes = run.EXP / "SESSION_NOTES.md"
    text = re.sub(
        r"(?<=## 現在の作業\n).*?(?=\n## コマンドログ)",
        "\n- " + message + "\n",
        notes.read_text(),
        flags=re.S,
    )
    text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1)
    text = re.sub(r"(?<=## 次のアクション\n).*", "\n- " + next_action + "\n", text, flags=re.S)
    notes.write_text(text)
    readme = run.EXP / "README.md"
    text = re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
    text = text.replace(
        "学習は成立したが、量子化した指定推論モデルでのadapter適用と課題解決数への効果は未検証。",
        "指定推論モデルでのadapter適用は確認したが、adapter条件の課題採点は未着手で効果は未検証。",
    )
    readme.write_text(text)
    result = run.EXP / "result.md"
    result.write_text(
        result.read_text().replace("## 実行証拠\n\n", "## 実行証拠\n\n- " + message + "\n\n", 1)
    )
    print(json.dumps(dict(evidence=str(artifact), results=summaries), ensure_ascii=False))


if __name__ == "__main__":
    main()
