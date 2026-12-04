"""Record verified v11 training completion without deciding experiment adoption."""

import json
import re

import run_training_20261030 as first
from training_retry_control_20261030 import paths


def main():
    directory = first.ART / "training_v11_completion_evidence_20261030"
    verification_path = directory / "verification.json"
    proof = first.load(verification_path)
    job = first.load(paths(11)[0])
    assert proof["version"] == job["version"] == 11
    assert proof["remote"]["version_status"]["status"] == "COMPLETE"
    assert job["observation"]["version_status"]["status"] == "COMPLETE"
    assert proof["verification"]["complete"] is True
    for evidence in proof["evidence"].values():
        assert first.sha(first.Path(evidence["path"])) == evidence["sha256"]
    complete = first.load(directory / "epoch_complete.json")
    update = first.load(directory / "first_update.json")
    prior = first.load(first.ART / "training_v9_completion_evidence_20261030/resume_required.json")[
        "progress"
    ]
    assert prior["optimizer_steps"] == 95
    assert len(prior["finite_logged_losses"]) == 95
    assert complete["finite_logged_losses"][:95] == prior["finite_logged_losses"]
    assert len(complete["finite_logged_losses"][95:]) == 33
    assert update["optimizer_step"] == 96 and update["initial_zero_lr_steps"] == []
    assert update["parameter_squared_delta"] > 0 and update["gradient_squared_norm"] > 0
    assert all(rate > 0 for rate in update["learning_rates"])
    contract = first.load(directory / "exp005_contract.json")
    input_proof = next(
        event
        for event in job["startup_events"]
        if event["stage"] == "training_resume_checkpoint_input_verified"
    )
    assert input_proof["contract_sha256"] == contract["sha256"]
    assert input_proof["optimizer_steps_saved"] == 95
    assert input_proof["files_verified"] == 26
    summary = {
        "verified_at_jst": proof["at_jst"],
        "kernel": job["kernel"],
        "version": 11,
        "phase": "training_complete_verified",
        "verification_path": str(verification_path),
        "verification_sha256": first.sha(verification_path),
        **proof["verification"],
        "resumed_from_optimizer_step": 95,
        "first_resumed_update": update,
        "new_optimizer_steps": 33,
        "inherited_loss_history_matches": True,
        "last_logged_loss": complete["finite_logged_losses"][-1],
        "contract_sha256": contract["sha256"],
        "experiment_decision": "pending_user",
        "comparison": "pending_inference",
        "automation_status": "PAUSED",
    }
    summary_path = first.ART / "training_completion_20261031.json"
    first.execution.save(summary_path, summary)
    job.update(phase="training_complete_verified", completion_evidence=str(summary_path))
    first.execution.save(paths(11)[0], job)
    partial_path = first.ART / "training_partial_20261031.json"
    partial = first.load(partial_path)
    partial.update(
        phase="continuation_complete_verified",
        continuation_version=11,
        continuation_completion_evidence=str(summary_path),
        continuation_completed_optimizer_steps=128,
        continuation_remaining_optimizer_steps=0,
    )
    first.execution.save(partial_path, partial)
    first.execution.record(
        {
            "execution.training_completion_20261031": summary,
            "execution.training_v11_run_20261030": job,
            "execution.training_partial_20261031": partial,
            "execution.jobs.train.11": {
                "kind": "train",
                "version": 11,
                "metadata": job["metadata"],
                "outcome": job["phase"],
                "pushed_at_jst": job["pushed_at_jst"],
                "verified_at_jst": proof["at_jst"],
                "completion_evidence": str(summary_path),
            },
        },
        status="running",
    )
    message = (
        f"{proof['at_jst']} 学習v11のCOMPLETEと保存出力を検証。"
        "保存済み95 stepsの損失履歴が一致し、step 96の正の学習率・有限非ゼロ勾配・"
        "parameter変化を確認。残り33更新で総128 steps・1 epochに到達した。"
        "128件の損失は有限、8,192 tokenの逆伝播、最終adapterの有限値・"
        "保存/再読込によるtensor完全一致・manifest SHA照合をKaggle上で確認済み。"
        "重みはローカル取得していない。学習工程の成立であり、推論比較と採否判断は未了。"
        " [完了証拠](artifacts/training_completion_20261031.json)"
    )
    action = (
        "保存済みv11 adapterを固定して推論入力と適用を確認し、"
        "親と同じ課題・採点条件でadapter有無の比較評価へ進む。"
        "学習の追加pushは不要。定期automationはPAUSED。"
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
        if message not in text.split(f"## {history}\n\n", 1)[1]:
            text = text.replace(f"## {history}\n\n", f"## {history}\n\n- {message}\n\n", 1)
        path.write_text(text)
    path = first.EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$",
        "- 次: " + action + " [学習完了の証拠](artifacts/training_completion_20261031.json)",
        path.read_text(),
        count=1,
        flags=re.M,
    )
    text = text.replace(
        "- リスク: 外部環境の復元、8,192 tokenでのBF16学習、"
        "量子化した推論モデルでのadapter適用は実行時に確認する。",
        "- リスク: 学習は成立したが、量子化した指定推論モデルでのadapter適用と"
        "課題解決数への効果は未検証。",
    )
    text = re.sub(
        r"^- 教師データ統合v1は終了済み。.*$",
        "- 教師データ統合と学習は終了済み。現在の入口は保存済みv11 adapterを使う推論比較。"
        "[学習完了の証拠](artifacts/training_completion_20261031.json)を参照する。"
        "過去の学習起動処理は再実行しない。",
        text,
        count=1,
        flags=re.M,
    )
    path.write_text(text)
    path = first.EXP / "result.md"
    text = path.read_text().replace(
        "学習損失、解決数、メモリ、指定GPUでのbackward、実際のadapter reloadと出力確率差は未測定。"
        "静的検査と小規模な入力によるテストだけで、学習の成立や仮説の支持・反証は判断できない。"
        "実行時のログと生成物から改めて確認する。",
        "2026-10-31にKaggleのL4×4で学習v11の1 epoch完了と保存出力を確認した。"
        "95 stepsからの継続、正の学習率による実更新、有限損失、8,192 tokenの逆伝播、"
        "最終adapterの全tensorの有限値と保存/再読込一致が成立した。"
        "[完了証拠](artifacts/training_completion_20261031.json)を参照。"
        "指定推論モデルへのadapter適用後の出力確率差と課題解決数の比較は未実施であり、"
        "追加学習の有効性はまだ判断できない。",
    )
    path.write_text(text)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
