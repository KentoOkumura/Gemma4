"""Record local repair checks while retaining all old Kaggle evidence and weights."""

import json
import re

import run_comparison_20261031 as run


def main():
    folder = run.ART / "edit_supervision_repair_20261102"
    actual = run.load(folder / "real_tokenizer_check.json")
    synced = run.load(folder / "notebook_sync.json")
    checks = {name: (folder / f"{name}.log").read_text() for name in ("check", "test")}
    assert "All checks passed!" in checks["check"]
    assert "300 files already formatted" in checks["check"]
    assert "802 passed" in checks["test"] and "FAILED" not in checks["test"]
    assert len(actual["cases"]) == 12 and actual["legacy_rows_rejected"] == 5
    assert actual["source_sha256"] == run.sha(run.EXP / "data_pipeline.py")
    for name, digest in synced["after"].items():
        assert run.sha(run.EXP / name) == digest
    metrics_before = run.load(run.EXP / "metrics.json")
    evidence = dict(
        at_jst=run.now(),
        authorization="2026-11-02 user: 修正に進んでください",
        scope="Repair original current-edit-only loss contract; no new experiment conditions",
        implementation_repaired=True,
        original_training_corpus_repaired=False,
        full_corpus_verified=False,
        training_restarted=False,
        additional_push=False,
        validation=dict(
            check_exp=True,
            test_exp_passed=802,
            actual_tokenizer_cases=12,
            actual_tokenizer_version=actual["tokenizer_version"],
            legacy_sample_rows_rejected=5,
        ),
        original_source_backup=synced["before"],
        new_notebook_files=synced["after"],
        implementation_files={
            name: run.sha(run.EXP / name)
            for name in (
                "data_pipeline.py",
                "tests/test_edit_supervision.py",
                "tests/test_edit_sft.py",
                "assets/edit_supervision/chat_template.jinja",
            )
        },
        current_config_sha256=run.sha(run.EXP / "config.yaml"),
        evidence_files={
            name: run.sha(folder / name)
            for name in ("test.log", "check.log", "real_tokenizer_check.json", "notebook_sync.json")
        },
        next_action=(
            "Reconstruct and verify all saved train/dev examples on Kaggle while preserving "
            "issue membership, split and edits; seek approval for new training from fixed base"
        ),
    )
    run.execution.save(folder / "assessment.json", evidence)
    run.execution.record({"repairs.edit_supervision_20261102": evidence})
    assert run.load(run.EXP / "metrics.json")["status"] == metrics_before["status"]
    link = "[損失対象の修復証拠](artifacts/edit_supervision_repair_20261102/assessment.json)"
    message = (
        f"{evidence['at_jst']} 最後のassistantメッセージを構造で特定し、現在の編集だけを"
        "損失対象とするよう修正。空thoughtも現在の編集直前へ置く。編集対象・token境界・"
        "template SHAを保存し、学習前に実テンプレートで再照合、旧形式の入力を拒否する。"
        "現在のdata/train Notebookへ同期し、元ソースを保存した。check-exp・test-exp 802件、"
        "固定tokenizer 0.23.1の12ケース、旧5例の拒否を確認。保存済み全教師の修復・検証と"
        "再学習は未実施。追加pushなし。 " + link
    )
    action = (
        "Kaggle上で保存済み教師2,148例（train 2,047・dev 101）を再構築・全件検証する。"
        "課題・分割・問題文・編集内容を照合し、黙って例を除外しない。確認後に固定ベースからの"
        "再学習について判断を求める。既存corpusは未修復で、新しい読込検査を通らない。"
        "v11とcheckpoint-95を再利用して修正版の学習と扱わない。 " + link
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
            lambda match: match[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        path.write_text(text)
    path = run.EXP / "README.md"
    text = re.sub(r"^- 次:.*$", "- 次: " + action, path.read_text(), count=1, flags=re.M)
    text = re.sub(
        r"^- リスク:.*$",
        "- リスク: 損失対象を選ぶコードは修正済みだが、保存済み教師とv11の学習結果には"
        "旧不具合が残る。修復済み教師で学習し直すまで有効性を判断できない。",
        text,
        count=1,
        flags=re.M,
    )
    text = re.sub(
        r"^- 教師データ統合とv11学習の実行は終了済み.*$",
        "- 現在のdata/train Notebookは損失対象の修正版。次は保存済み教師の再構築・全件検証。"
        "旧corpusを使う過去の起動処理や、終了済みworkerは再実行しない。 " + link,
        text,
        count=1,
        flags=re.M,
    )
    path.write_text(text)
    print(
        json.dumps(
            {"evidence": str(folder / "assessment.json"), "validation": evidence["validation"]}
        )
    )


if __name__ == "__main__":
    main()
