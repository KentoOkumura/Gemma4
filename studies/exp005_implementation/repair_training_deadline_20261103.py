"""Record the user-directed correction without cancelling or pushing a Kaggle job."""

import argparse
import json
import re

import jupytext
import run_retraining_20261103 as run
import yaml

EXP, execution = run.EXP, run.execution
ART = run.ART / "deadline_correction"
SOURCE = run.first.SOURCE


def sync():
    before = yaml.safe_load((ART / "before/config.yaml").read_text())
    config = execution.config()
    assert config["training"] == before["training"]
    assert config["comparison"] == before["comparison"]
    before["runtime"]["gpu_session_limit_seconds"] = 43200
    assert config == before
    assert config["runtime"]["notebook_time_limit_hours"] == 12
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    print("Synced the 12-hour deadline; data and training parameters are unchanged")


def record():
    validation = {}
    for name, marker in (
        ("check-exp", "files already formatted"),
        ("test-exp", " passed"),
        ("validate-exp", "experiment validation passed (strict)"),
    ):
        path = ART / f"{name}.log"
        content = path.read_text()
        assert marker in content and "FAILED" not in content and " failed" not in content
        validation[name] = dict(path=str(path), sha256=run.sha(path))
        if name == "test-exp":
            validation[name]["passed"] = int(re.search(r"(\d+) passed", content)[1])
    metadata, package = run.package_checks.inspect_package(execution.config())
    assert metadata["id"] == "kentookumura/exp005-external-rebench-edit-sft-train"
    assert metadata["kernel_sources"] == ["kentookumura/exp005-corpus-label-repair"]
    previous = run.load(run.STATE)
    assert previous["version"] == 12
    observation = previous["observation"]
    assert observation["matches_latest_version"]
    status = observation["version_status"]["status"]
    proof = dict(
        at_jst=run.now(),
        user_instruction="quotaがなくなってもそのジョブは12時間まで動きます。",
        previous_version=12,
        previous_status=status,
        previous_observed_at_jst=previous["observed_at_jst"],
        previous_latest_stage=previous["latest_stage"],
        previous_optimizer_progress_confirmed=previous["optimizer_progress_confirmed"],
        previous_output_inventory=observation["output_inventory"],
        previous_run_evidence=str(run.STATE),
        cancelled_by_this_task=False,
        cancellation_cause="not_established",
        quota_used_as_deadline=False,
        low_quota_rejection_removed=True,
        notebook_session_seconds=43200,
        checkpoint_save_margin_seconds=600,
        training_conditions_unchanged=True,
        running_or_pushed_versions_modified=False,
        new_version_pushed=False,
        additional_retry_requires_user_approval=True,
        validation=validation,
        config_sha256=run.sha(EXP / "config.yaml"),
        source_sha256=run.sha(SOURCE),
        notebook_sha256=run.sha(SOURCE.with_suffix(".ipynb")),
        metadata=metadata,
        package=package,
    )
    execution.save(ART / "assessment.json", proof)
    execution.record({"execution.training_deadline_correction_20261103": proof})
    link = (
        "[期限処理の修正とv12の確認]"
        "(artifacts/retraining_20261103/deadline_correction/assessment.json)"
    )
    message = (
        f"{proof['at_jst']} ユーザー指摘に基づき、週のGPU quotaをジョブ期限へ換算する誤りを修正。"
        "quota残量や消費倍率で期限を短縮せず、Notebook開始から12時間と保存余裕10分を使用する。"
        "古い短縮値が設定に残っていても学習Notebookは参照しない。"
        f"入力・学習条件は維持。実験テスト{validation['test-exp']['passed']}件と検査・送信内容の検証を通過。"
        f"v12のKaggle状態={status}、最後はモデルハッシュ検証で学習更新・保存出力は未確認。"
        "この作業からcancelは実行していない。学習ステップ後の期限判定より前であり、取消原因は未確定。"
        "送信済みv12には修正を適用できない。修正版は未push。 " + link
    )
    action = "修正版の追加実行承認を確認してから学習v13へ進む。定期監視はPAUSED。 " + link
    for name, heading, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(## 現在の作業\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        path.write_text(
            text.replace(f"## {history}\n\n", f"## {history}\n\n- " + message + "\n\n", 1)
        )
    path = EXP / "README.md"
    path.write_text(re.sub(r"^- 次:.*$", "- 次: " + action, path.read_text(), count=1, flags=re.M))
    print(
        json.dumps(
            {
                "status": status,
                "new_version_pushed": False,
                "passed": validation["test-exp"]["passed"],
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["sync", "record"])
    globals()[parser.parse_args().action]()
