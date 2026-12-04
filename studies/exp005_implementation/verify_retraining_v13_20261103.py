"""Verify v13 using bounded saved evidence; never fetch weights or start jobs."""

import argparse
import hashlib
import json
import re
from datetime import datetime

import retry_retraining_v13_20261103 as run
import verify_training_completion_20261030 as common

DIRECTORY = run.ART / "completion_evidence"
SNAPSHOT = DIRECTORY / "snapshot.json"
EXTRA = {"edit_supervision_verification.json", "training_process_receipt.json"}
CHECKPOINT = {"trainer_state.json", "exp005_progress.json", "exp005_contract.json"}
VERIFICATION = DIRECTORY / "verification.json"


def fetch():
    job = run.load(run.STATE)
    remote = run.read(lambda: run.first.inspect(job), 90)
    assert job["version"] == remote["latest_version"] == 13
    assert remote["matches_latest_version"]
    assert remote["version_status"]["status"] == "COMPLETE"
    files = common.inventory(job)
    names = {common.PREFIX + name for name in common.SMALL_FILES}
    names |= {common.PREFIX + "edit_supervision_verification.json"}
    names.add("artifacts/training_process_receipt.json")
    names |= {common.PREFIX + "checkpoint-128/" + name for name in CHECKPOINT}
    original = common.SMALL_FILES
    common.SMALL_FILES = original | EXTRA | CHECKPOINT
    evidence = {}
    try:
        for name in sorted(names & files.keys()):
            relative = run.first.Path(name).relative_to("artifacts")
            directory = DIRECTORY / relative.parent
            directory.mkdir(parents=True, exist_ok=True)
            common.small_json(files[name], relative.name, directory)
            path = directory / relative.name
            evidence[name] = {"path": str(path), "sha256": run.sha(path)}
    finally:
        common.SMALL_FILES = original
    after = run.read(lambda: run.first.inspect(job), 90)
    assert after["matches_latest_version"] and after["latest_version"] == 13
    assert after["version_status"]["status"] == "COMPLETE"
    run.execution.save(
        SNAPSHOT,
        dict(
            at_jst=run.now(),
            version=13,
            kernel=job["kernel"],
            remote=after,
            output_file_names=sorted(files),
            evidence=evidence,
            weight_bodies_downloaded=False,
        ),
    )
    print(json.dumps(dict(snapshot=str(SNAPSHOT), files=len(files), evidence=list(evidence))))


def verify():
    snapshot, job, plan = map(run.load, (SNAPSHOT, run.STATE, run.PLAN))
    assert snapshot["version"] == job["version"] == plan["version"] == 13
    assert snapshot["remote"]["version_status"]["status"] == "COMPLETE"
    for item in snapshot["evidence"].values():
        assert run.sha(item["path"]) == item["sha256"]
    directory = DIRECTORY / "training"
    values = {
        name: run.load(directory / name)
        for name in common.SMALL_FILES
        if (directory / name).is_file()
    }
    result = common.audit(values, snapshot["output_file_names"], plan, directory)
    assert result["complete"] and not result["resume_required"]
    assert result["finite_loss_count"] == 128
    assert plan["fresh_base"] and plan["resume_from"] is None
    assert run.sha(run.first.SOURCE) == plan["source_sha256"]
    assert run.sha(run.first.SOURCE.with_suffix(".ipynb")) == plan["notebook_sha256"]
    supervision = run.load(directory / "edit_supervision_verification.json")
    repaired = run.load(run.prior.REPAIR / "assessment.json")["proof"]
    assert repaired["all_files_verified"] and repaired["all_examples_verified"]
    assert supervision["stage"] == "training_edit_supervision_verified"
    assert supervision["resume_from"] is None
    for split in ("train", "dev"):
        assert supervision[split] == repaired["supervision"][split]
    assert (
        supervision["corpus_manifest_sha256"]
        == repaired["manifest_sha256"]
        == plan["input_manifest_sha256"]
    )
    input_path = run.ART / "input_evidence/artifacts/training_corpus/input_manifest.json"
    assert run.sha(input_path) == plan["input_manifest_sha256"]
    contract = values["exp005_contract.json"]
    assert contract["contract"]["corpus"] == run.load(input_path)
    receipt = run.load(DIRECTORY / "training_process_receipt.json")
    assert receipt["source_sha256"] == plan["source_sha256"]
    cfg = run.execution.config()
    assert cfg["runtime"]["notebook_time_limit_hours"] * 3600 == 43200
    cfg["training"].pop("job_deadline_unix")
    config_sha = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()
    assert receipt["config_sha256"] == config_sha
    assert receipt["job_deadline_unix"] == job["reported_deadline_unix"]
    inferred_start = receipt["job_deadline_unix"] - 43200
    pushed = datetime.fromisoformat(job["pushed_at_jst"]).timestamp()
    assert pushed <= inferred_start <= pushed + 3600
    checkpoint = directory / "checkpoint-128"
    assert run.load(checkpoint / "exp005_contract.json") == contract
    progress = run.load(checkpoint / "exp005_progress.json")
    completion = values["epoch_complete.json"]
    for key in ("optimizer_steps", "epoch", "finite_logged_losses", "max_backward_length"):
        assert progress[key] == completion[key]
    trainer = run.load(checkpoint / "trainer_state.json")
    assert trainer["global_step"] == 128 and trainer["epoch"] == 1.0
    checkpoint_prefix = common.PREFIX + "checkpoint-128/"
    required = set(CHECKPOINT) | {"scheduler.pt", "tokens_state.json"}
    required |= {f"rng_state_{rank}.pth" for rank in range(4)}
    for subdirectory in ("optimizer_0", "pytorch_model_fsdp_0"):
        required.add(subdirectory + "/.metadata")
        required |= {f"{subdirectory}/__{rank}_0.distcp" for rank in range(4)}
    assert {checkpoint_prefix + name for name in required} <= set(snapshot["output_file_names"])
    result.update(
        repaired_supervision_verified=True,
        teacher_examples=2148,
        supervision=supervision,
        fresh_base=True,
        resume_from=None,
        contract_sha256=contract["sha256"],
        last_logged_loss=completion["finite_logged_losses"][-1],
        first_update=values["first_update.json"],
        notebook_session_seconds=43200,
        reported_deadline_unix=receipt["job_deadline_unix"],
        quota_used_as_deadline=False,
        checkpoint_128_progress_verified=True,
        checkpoint_128_required_files_published=sorted(required),
        checkpoint_weight_contents_verified=False,
        adapter_hashes_locally_verified=["adapter_config.json"],
        adapter_weight_hash_source="v13 Kaggle-generated adapter_manifest.json",
        experiment_decision="pending_user",
        comparison="pending_inference",
        automation_status="PAUSED",
    )
    run.execution.save(
        VERIFICATION,
        dict(**snapshot, verified_at_jst=run.now(), verification=result),
    )
    print(json.dumps(result, ensure_ascii=False))


def record():
    proof, job = run.load(VERIFICATION), run.load(run.STATE)
    assert proof["version"] == job["version"] == 13
    assert proof["verification"]["complete"]
    for item in proof["evidence"].values():
        assert run.sha(item["path"]) == item["sha256"]
    summary = dict(
        **proof["verification"],
        verified_at_jst=proof["verified_at_jst"],
        kernel=job["kernel"],
        version=13,
        phase="training_complete_verified",
        verification_path=str(VERIFICATION),
        verification_sha256=run.sha(VERIFICATION),
    )
    summary_path = run.ART / "completion.json"
    run.execution.save(summary_path, summary)
    job.update(phase="training_complete_verified", completion_evidence=str(summary_path))
    run.execution.save(run.STATE, job)
    run.execution.record(
        {
            "execution.retraining_v13_20261103": job,
            "execution.retraining_completion_20261103": summary,
            "execution.jobs.train.13": {
                "kind": "train",
                "version": 13,
                "metadata": job["metadata"],
                "outcome": job["phase"],
                "pushed_at_jst": job["pushed_at_jst"],
                "verified_at_jst": proof["verified_at_jst"],
                "completion_evidence": str(summary_path),
            },
        },
        status="running",
    )
    link = "[v13学習完了の証拠](artifacts/retraining_20261103/v13/completion.json)"
    message = (
        f"{proof['verified_at_jst']} 学習v13のCOMPLETEと保存出力を確認。"
        "修復済み教師2,148例（train 2,047・dev 101）の全行検証記録とmanifest SHAが一致し、"
        "現在の編集だけを損失対象に固定ベースから128 steps・1 epochを完了。"
        "step 2の正の学習率・有限非ゼロ勾配・parameter変化、128件の有限損失を確認。"
        "Kaggle実行内の最終adapter全tensorの有限値・保存/再読込一致を保存証拠で確認し、"
        "adapter manifest・契約・設定SHAを照合。checkpoint-128の進捗と必要ファイル公開も確認。"
        "重み本文はローカル未取得で、checkpoint重み全内容の再検証はしていない。"
        "quotaに依存しない12時間期限を照合済み。新adapterの比較評価・採否判断は未了。 " + link
    )
    action = (
        "保存済みv13 adapterを固定し、指定推論モデルへの適用確認とadapter有無の比較評価へ進む。"
        "新adapterの比較は未実行。旧v11の結果はv13の評価へ混ぜない。定期監視はPAUSED。 " + link
    )
    for name, heading, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        path = run.EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text, count = re.subn(
                r"(## 現在の作業\n).*?(?=\n## )",
                lambda match: match[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
            assert count == 1
        text, count = re.subn(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda match: match[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        assert count == 1
        marker = f"## {history}\n\n"
        assert marker in text
        if message not in text.split(marker, 1)[1]:
            text = text.replace(marker, marker + "- " + message + "\n\n", 1)
        if name == "result.md":
            text = text.replace(
                "2026-11-02の調査で、現在のadapterは",
                "2026-11-02の調査で、旧v11 adapterは",
                1,
            )
            interpretation = (
                "2026-11-03に、修復済み教師を使ったv13の1 epoch完了を確認した。"
                "現在の編集だけを学習する全行検証と実更新、最終adapter保存は成立した。"
                "課題解決数の改善はまだ未検証で、v13のadapter有無の比較を次に行う。"
                "旧学習とは損失対象のtoken範囲が異なるため、損失値だけで改善を判定しない。 " + link
            )
            if interpretation not in text:
                text = text.replace("## 解釈\n\n", "## 解釈\n\n" + interpretation + "\n\n", 1)
        path.write_text(text)
    path = run.EXP / "README.md"
    text, count = re.subn(r"^- 次:.*$", "- 次: " + action, path.read_text(), count=1, flags=re.M)
    assert count == 1
    text = re.sub(
        r"^- リスク:.*$",
        "- リスク: 修復済み教師によるv13の再学習は成立した。"
        "指定推論モデルへのadapter適用と課題解決数の改善は未検証。",
        text,
        count=1,
        flags=re.M,
    )
    path.write_text(text)
    print(json.dumps(dict(summary=str(summary_path), phase=job["phase"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["fetch", "verify", "record"])
    globals()[parser.parse_args().action]()
