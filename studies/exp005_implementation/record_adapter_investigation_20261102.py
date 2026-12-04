"""Record the confirmed label defect; do not modify training or launch jobs."""

import json
import re

import run_comparison_20261031 as run


def main():
    folder = run.ART / "adapter_investigation_20261102"
    trace = run.load(folder / "trace_analysis.json")
    receipt = run.load(folder / "trace_receipt.json")
    sample = run.load(folder / "training_sample_analysis.json")
    training = run.load(folder / "training_sample_receipt.json")
    reproduction = run.load(folder / "mask_reproduction.json")
    contract = run.load(run.ART / "training_v11_completion_evidence_20261030/exp005_contract.json")
    corpus = contract["contract"]["training"]["corpus_input"]
    assert corpus["kernel"] == training["kernel"]
    assert corpus["version"] == training["version"] == 1
    assert corpus["manifest_sha256"] == run.sha(folder / "input_manifest.json")
    for name, item in training["files"].items():
        assert run.sha(folder / name) == item["sha256"]
    assert len(trace["details"]) == len(receipt["files"]) == 92
    for name, item in receipt["files"].items():
        assert run.sha(folder / "traces" / name) == item["sha256"]
    assert run.sha(run.EXP / "data_pipeline.py") == reproduction["source_sha256"]
    assert reproduction["supervised_read_call"] and reproduction["supervised_tool_response"]
    assert len(sample["rows"]) == 5
    assert all(row["extra_supervised_tokens"] > 0 for row in sample["rows"])
    assert len({row["instance_id"] for row in sample["rows"]}) == 1
    metrics = run.load(run.EXP / "metrics.json")
    assert metrics["status"] == "debug_completed"
    survey = "docs/surveys/exp005-adapter-loss-mask_20261102.md"
    evidence_names = (
        "trace_analysis.json",
        "trace_receipt.json",
        "training_sample_analysis.json",
        "training_sample_receipt.json",
        "mask_reproduction.json",
        "result_summary.json",
    )
    report = dict(
        recorded_at_jst=run.now(),
        finding="confirmed_training_label_scope_defect",
        implementation_repaired=False,
        affected_adapter=dict(training_version=11, checkpoint_95_also_affected=True),
        trace_scope=dict(common_public_tasks=46, traces_verified=92, variants=trace["variants"]),
        training_input=corpus,
        training_sample=dict(
            rows=5,
            distinct_issues=1,
            full_corpus_verified=False,
            rows_with_extra_supervision=5,
            example=dict(edit_index=4, current_labels=5096, intended_current_edit=148),
        ),
        cause=dict(
            function="data_pipeline.tokenize_edit",
            mechanism=(
                "Model turn headers are shared by tool continuations; "
                "label range starts at an earlier read call"
            ),
            source_sha256=reproduction["source_sha256"],
            template_sha256=reproduction["template_sha256"],
            behavioral_causality=(
                "Consistent with observed repetition; "
                "contribution requires corrected retraining comparison"
            ),
        ),
        next_action=(
            "Repair exact current-edit labels, audit all train/dev rows on Kaggle, "
            "then seek approval for retraining from fixed base"
        ),
        comparison_v11_remaining=121,
        old_results_retained=213,
        additional_push=False,
        experiment_judgment="pending",
        report=survey,
        evidence_sha256={name: run.sha(folder / name) for name in evidence_names},
    )
    artifact = folder / "assessment.json"
    run.execution.save(artifact, report)
    run.execution.record({"diagnostics.adapter_loss_mask_20261102": report})
    assert run.load(run.EXP / "metrics.json")["status"] == metrics["status"]
    link = f"[原因調査](../../{survey})"
    note = (
        f"{report['recorded_at_jst']} 比較v2の共通46課題・92 traceのSHA照合と教師範囲の調査を完了。"
        "実テンプレートの連続tool callに対して、最後の編集だけでなく読み取り・応答・過去の編集にも"
        "損失が掛かる不具合を再現。固定学習入力v1の先頭5例（同一課題）でも確認した。"
        "全教師の検査と悪化への寄与の測定は未実施。修復・再学習を優先し、v11の残り比較は再開しない。"
        "コード修正・追加pushなし。実験と仮説の判断は保留。 " + link
    )
    action = (
        "現在の編集だけに損失が掛かるよう境界と空のthoughtの位置を修復し、実テンプレートで検査する。"
        "Kaggle上で全教師を再構築・照合した後、固定ベースからの再学習について判断を求める。"
        "v11・checkpoint-95の継続では誤った学習を解消できない。旧比較213結果は保持する。 " + link
    )
    for name in ("SESSION_NOTES.md", "result.md"):
        path = run.EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(?<=## 現在の作業\n).*?(?=\n## コマンドログ)",
                "\n- " + note + "\n",
                text,
                flags=re.S,
            )
        heading = "コマンドログ" if name == "SESSION_NOTES.md" else "実行証拠"
        text = text.replace(f"## {heading}\n\n", f"## {heading}\n\n- {note}\n\n", 1)
        if name == "result.md":
            text = text.replace(
                "## 解釈\n\n",
                "## 解釈\n\n2026-11-02の調査で、現在のadapterは契約外の入力トークンも"
                "学習していたことを確認した。"
                "学習更新・保存の成立と、意図した教師による学習の成立は区別する。"
                "現状は編集操作だけを学習する仮説への反証と扱わない。 " + link + "\n\n",
                1,
            )
        heading = "次のアクション" if name == "SESSION_NOTES.md" else "次"
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda match: match[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        path.write_text(text)
    path = run.EXP / "README.md"
    text = path.read_text()
    text = re.sub(r"^- 次:.*$", "- 次: " + action, text, count=1, flags=re.M)
    text = re.sub(
        r"^- リスク:.*$",
        "- リスク: 保存済み教師の損失対象が編集以外へ広がる不具合を確認。"
        "現在のadapterによる結果は、"
        "契約どおりの追加学習の効果を評価する証拠として使えない。",
        text,
        count=1,
        flags=re.M,
    )
    text = re.sub(
        r"^- 教師データ統合と学習は終了済み。.*$",
        "- 教師データ統合とv11学習の実行は終了済みだが、教師の損失対象の不具合が判明した。"
        "現在はその修復準備が入口。旧学習・比較の起動処理は再実行しない。 " + link,
        text,
        count=1,
        flags=re.M,
    )
    path.write_text(text)
    print(
        json.dumps(
            {"evidence": str(artifact), "finding": report["finding"], "variants": trace["variants"]}
        )
    )


if __name__ == "__main__":
    main()
