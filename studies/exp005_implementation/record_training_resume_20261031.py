"""Record the quota recovery and continuation without treating startup as training progress."""

import re

import run_training_20261030 as first
import training_retry_control_20261030 as retry


def main():
    job = first.load(retry.paths(10)[0])
    preflight = first.load(retry.paths(10)[1])
    assert job["version"] == 10 and job["remote_metadata_verified"]
    assert job["resume_optimizer_steps"] == 95
    retry.record(10)
    job = first.load(retry.paths(10)[0])
    partial_path = first.ART / "training_partial_20261031.json"
    partial = first.load(partial_path)
    partial.update(
        phase="continuation_dispatched",
        continuation_version=10,
        continuation_kernel=job["kernel"],
        continuation_evidence=str(retry.paths(10)[0]),
        continued_at_jst=job["pushed_at_jst"],
        latest_quota=next(q for q in preflight["quota"] if q["resource"] == "GPU"),
    )
    first.execution.save(partial_path, partial)
    first.execution.record(
        {
            "execution.training_partial_20261031": partial,
            "execution.observation_fixes.queued_status_20261031": {
                "reason": "SDK dictionary serialization omits enum zero QUEUED",
                "training_notebook_changed": False,
                "source_sha256": first.sha(
                    first.ROOT / "studies/exp005_implementation/inspect_output_inventory.py"
                ),
                "tests_passed": 9,
                "test_log": "artifacts/training_v10_queued_status_test_20261031.log",
                "check_log": "artifacts/training_v10_queued_status_check_20261031.log",
            },
        },
        status="running",
    )
    audit_path = first.ART / "training_gpu_blocked_audit_20261031.json"
    audit = first.load(audit_path)
    audit.update(
        condition_resolved=True,
        condition_resolved_at_jst=job["pushed_at_jst"],
        consecutive_blocked_goal_turns=0,
        current_goal_turn_classification=(
            "progress: quota recovered and continuation v10 dispatched"
        ),
        last_gpu_remaining=partial["latest_quota"]["remaining"],
        next_action=(
            "Observe existing v10 and verify checkpoint restore, first resumed update, "
            "full 128 steps and final adapter; do not repeat the launch."
        ),
    )
    first.execution.save(audit_path, audit)
    message = (
        f"{job['pushed_at_jst']} GPU枠の回復後、学習v10を1回push。"
        "検証済みcheckpoint-95から残り33/128 optimizer stepsを同条件で継続する設定。"
        "新規条件の追加なし、model/config各1・固定train/dev分割1回（CVなし）、"
        "booster 0、対照再学習なし。"
        "L4×4、GPU残量45.00h、公式倍率2。保存状態の実際の復元とstep 96以降の更新はログで確認する。"
        f" 最新照合={job['observed_at_jst']}、"
        f"Kaggle状態={job['observation']['version_status'].get('status', '未確認')}。"
        " [再開前確認](artifacts/training_v10_preflight_20261030.json)"
        "・[v10実行証拠](artifacts/training_v10_run_20261030.json)"
    )
    action = (
        "送信済み学習v10のcheckpoint-95復元・step 96以降の更新・総128 stepsと1 epoch完了・"
        "最終adapterの保存/再読込検証を確認する。launchを繰り返さない。定期automationはPAUSED。"
    )
    for name, heading, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        path = first.EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(## 現在の作業\n).*?(?=\n## )",
                lambda match: match[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda match: match[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        path.write_text(text.replace(f"## {history}\n\n", f"## {history}\n\n- {message}\n\n", 1))
    path = first.EXP / "README.md"
    path.write_text(
        re.sub(
            r"^- 次:.*$",
            "- 次: " + action + " [v10実行証拠](artifacts/training_v10_run_20261030.json)",
            path.read_text(),
            count=1,
            flags=re.M,
        )
    )
    print(message)


if __name__ == "__main__":
    main()
