"""Record the partial v9 result and CPU preservation without claiming epoch completion."""

import json
import re

import build_training_checkpoint_20261031 as setup
import run_training_20261030 as first


def main():
    assert not (first.ART / "training_v10_run_20261030.json").exists(), "v10 already dispatched"
    completed_path = first.ART / "training_v9_completion_evidence_20261030/verification.json"
    completed = first.load(completed_path)
    assert completed["remote"]["version_status"]["status"] == "COMPLETE"
    assert completed["verification"]["resume_required"]
    assert not completed["verification"]["complete"]
    checkpoint = first.load(setup.DIRECTORY / "run.json")
    quota_path = first.ART / "training_resume_gpu_quota_20261031.json"
    raw = quota_path.read_text()
    quota = json.loads(raw[raw.index("[") :])
    gate_path = first.ART / "training_resume_v9_20261031/launch_gate.json"
    if gate_path.exists():
        quota = first.load(gate_path)["quota"]
        quota_path = gate_path
    gpu = next(value for value in quota if value["resource"] == "GPU")
    at = first.now()
    current = {
        "at_jst": at,
        "source_kernel": completed["kernel"],
        "source_version": 9,
        "source_status": "COMPLETE",
        "epoch_complete": False,
        "optimizer_steps": 95,
        "total_optimizer_steps": 128,
        "remaining_optimizer_steps": 33,
        "checkpoint": "checkpoint-95",
        "sampler_position": 1520,
        "preservation_phase": checkpoint["phase"],
        "preservation_kernel": checkpoint["kernel"],
        "preservation_version": checkpoint["version"],
        "preservation_evidence": str(setup.DIRECTORY / "run.json"),
        "gpu_quota": gpu,
        "gpu_quota_evidence": str(quota_path),
        "quota_refresh_timezone": "not specified by API",
        "full_epoch_success": False,
        "automation_status": "PAUSED",
        "completion_evidence": str(completed_path),
        "completion_evidence_sha256": first.sha(completed_path),
    }
    verified = checkpoint["phase"] == "verified"
    prepared_path = first.ART / "training_resume_v9_20261031/prepared.json"
    if prepared_path.exists():
        prepared = first.load(prepared_path)
        current["resume_preparation"] = {
            "path": str(prepared_path),
            "sha256": first.sha(prepared_path),
            "package_verified": prepared.get("all_embedded_files_verified", False),
            "dispatched": False,
        }
    current["phase"] = "awaiting_gpu_quota" if verified else "preserving_checkpoint"
    first.execution.save(first.ART / "training_partial_20261031.json", current)
    state_path = first.ART / "training_v9_run_20261030.json"
    job = first.load(state_path)
    job.update(
        phase="partial_checkpoint_saved",
        observation=completed["remote"],
        observed_at_jst=completed["at_jst"],
        completion_evidence=str(completed_path),
        epoch_complete=False,
        optimizer_steps=95,
        remaining_optimizer_steps=33,
    )
    first.execution.save(state_path, job)
    first.execution.record(
        {
            "execution.training_v9_run_20261030": job,
            "execution.jobs.train.9.outcome": "partial_checkpoint_saved",
            "execution.training_partial_20261031": current,
            "execution.training_checkpoint_v9_20261031": checkpoint,
        },
        status="running",
    )
    preservation = (
        "CPU Notebook v1で全26ファイル・モデル/optimizer/学習率/各rankの乱数状態を検証済み"
        if verified
        else f"CPU Notebook v1の保存検証は{checkpoint['phase']}"
    )
    message = (
        f"{at} 学習v9は期限に達して95/128 optimizer stepsで途中保存し、"
        f"NotebookはCOMPLETE。1 epoch完了ではない。{preservation}。"
        f"GPU残量は{gpu['remaining']}（refreshAt={gpu['refreshAt']}、APIの時差指定なし）。"
        "残り33 stepsは保存状態から継続し、最初から学習し直さない。"
        " [現在の証拠](artifacts/training_partial_20261031.json)"
    )
    action = (
        "検証済みcheckpointと再開パッケージを保持し、GPU残量の回復を確認後、"
        "95 stepsから同じoptimizer・学習率・乱数状態で残り33 stepsを継続する。"
        "1 epoch完了と最終adapterの再読込検証まで未了。定期automationはPAUSED。"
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
            "- 次: " + action + " [現在の証拠](artifacts/training_partial_20261031.json)",
            path.read_text(),
            count=1,
            flags=re.M,
        )
    )
    print(json.dumps(current, ensure_ascii=False))


if __name__ == "__main__":
    main()
