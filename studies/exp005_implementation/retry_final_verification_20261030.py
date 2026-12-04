"""Execute the explicitly approved round7 v2 retry once, using the checked package."""

# ruff: noqa: I001
import argparse
import json
import os
import re
from pathlib import Path

import run_audits_20261026 as runner
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha
from inspect_output_inventory import inspect

ART, EXP, execution = runner.ART, runner.EXP, runner.execution
KIND = "corpus_verify_round7"
STATE = ART / "corpus_verify_round7_run_20261030.json"
ATTEMPT = ART / "corpus_verify_round7_v2_retry_20261030.json"
AUTHORIZATION = "2026-10-30 user selected 修正版v2を1回再実行してよいですか？ and replied いいです"


def note(message, next_action):
    link = "[保存検証v2の再実行](artifacts/corpus_verify_round7_v2_retry_20261030.json)"
    item = runner.chain.now() + " " + message + " " + link
    for filename, current, next_heading, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / filename
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + item + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {next_heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + " " + link + "\n",
            text,
            count=1,
            flags=re.S,
        )
        heading = f"## {history}\n\n"
        path.write_text(text.replace(heading, heading + "- " + item + "\n\n", 1))
    path = EXP / "README.md"
    path.write_text(
        re.sub(
            r"^- 次:.*$",
            "- 次: " + next_action + " " + link,
            path.read_text(),
            count=1,
            flags=re.M,
        )
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume-local-validation", action="store_true")
    args = parser.parse_args()
    with execution.execution_lock(ART / "execution.lock"):
        previous = None
        if args.resume_local_validation:
            previous = json.loads(ATTEMPT.read_text())
            assert previous["phase"] == "dispatching" and "pushed_at_jst" not in previous
            log = ART / "corpus_verify_round7_v2_dispatch_20261030.log"
            text = log.read_text()
            assert (
                "Kaggle metadata validation failed: prepared package is stale; metrics.json differs"
                in text
            )
            assert ".venv/bin/kaggle kernels push" not in text
            assert "successfully pushed" not in text
            previous["local_failure_log"] = {"path": str(log), "sha256": file_sha(log)}
        else:
            assert not ATTEMPT.exists(), "An attempt exists; observe, never push again"
        old = json.loads(STATE.read_text())
        assert old["version"] == 1
        repair_path = ART / "corpus_verify_round7_repair_20261030.json"
        repair = json.loads(repair_path.read_text())
        package = repair["prepared_package"]
        body = Path(package["path"])
        metadata_path = body.parent / "kernel-metadata.json"
        assert file_sha(body) == package["sha256"]
        assert file_sha(metadata_path) == package["metadata_sha256"]
        assert file_sha(EXP / f"{EXP.name}_{KIND}.py") == package["source_sha256"]
        assert (
            file_sha(EXP / "assets/corpus_verify_round7_config_20261030.yaml")
            == package["config_sha256"]
        )
        for check in repair["tests"].values():
            assert check["passed"] and file_sha(Path(check["path"])) == check["sha256"]
        metadata = json.loads(metadata_path.read_text())
        assert metadata == old["metadata"]
        assert metadata["is_private"] and not metadata["enable_gpu"]
        assert not metadata["enable_internet"] and not metadata["model_sources"]
        assert not metadata.get("machine_shape")
        source = read_with_deadline(lambda: inspect(old), 90)
        assert source["matches_latest_version"] and source["version_status"]["status"] == "ERROR"
        plan = json.loads((ART / "corpus_verify_round7_plan_20261030.json").read_text())
        assert digest(plan) == repair["corrected_plan_sha256"]
        inputs = []
        for spec in plan["sources"]:
            job = {**spec, "kind": spec["name"]}
            observation = read_with_deadline(lambda job=job: inspect(job), 90)
            assert observation["matches_latest_version"]
            assert observation["version_status"]["status"] == "COMPLETE"
            inputs.append(observation)
        protected = json.loads((ART / "final_preparation_20261030.json").read_text())[
            "protected_files"
        ]
        assert all(file_sha(Path(p)) == sha for p, sha in protected.items())
        attempt = {
            "authorization": AUTHORIZATION,
            "at_jst": runner.chain.now(),
            "kind": KIND,
            "kernel": metadata["id"],
            "version": 2,
            "phase": "dispatching",
            "launcher_pid": os.getpid(),
            "prepared_package": package,
            "v1_preflight": source,
            "input_preflight": inputs,
            "further_retry_authorized": False,
        }
        if previous:
            attempt["local_validation_failure_before_remote_push"] = previous
        execution.save(ATTEMPT, attempt)
        repair.update(
            retry_authorized=True, retry_authorization=AUTHORIZATION, retry_attempt=str(ATTEMPT)
        )
        execution.save(repair_path, repair)
        note(
            "ユーザーが修正版v2を1回承認。v1のERRORと元4本v1のCOMPLETEをversion指定で確認。"
            "502件のテストを通過したパッケージのSHAを再照合。CPU・internet無効、GPU quota対象外。",
            "同じNotebookのv2を1回送信し、全ファイル検証後にHydrus3課題へ進む。",
        )
        # record-exp changes metrics.json: refresh local source snapshots without
        # changing any byte of the already reviewed notebook or its input config.
        refreshed = runner.chain.prepare(KIND)
        assert refreshed == metadata
        assert file_sha(body) == package["sha256"]
        assert file_sha(metadata_path) == package["metadata_sha256"]
        response = execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
        match = re.search(r"Kernel version (\d+) successfully pushed", response.stdout)
        assert match and int(match[1]) == 2, "Push outcome uncertain; do not repeat"
        attempt.update(phase="running", pushed_at_jst=runner.chain.now())
        execution.save(ATTEMPT, attempt)
        current = {
            "kind": KIND,
            "kernel": metadata["id"],
            "version": 2,
            "phase": "running",
            "authorization": AUTHORIZATION,
            "at_jst": attempt["at_jst"],
            "pushed_at_jst": attempt["pushed_at_jst"],
            "metadata": metadata,
            "source_sha256": package["source_sha256"],
            "package_sha256": package["sha256"],
            "further_retry_authorized": False,
            "retry_evidence": str(ATTEMPT),
        }
        execution.save(STATE, current)
        read_with_deadline(lambda: execution.verify_remote_metadata(KIND, metadata, 2), 90)
        current["remote_metadata_verified"] = True
        execution.save(STATE, current)
        execution.record(
            {
                "execution.corpus_parallel.final_verification_v2_20261030": str(ATTEMPT),
                "execution.corpus_parallel.phase": "round7_v2_verifying_saved_outputs",
            },
            status="running",
        )
        note(
            "保存検証の修正版v2を1回開始し、送信metadataを照合。"
            "v1の失敗とは分けて記録。新4本の全ファイル検証は結果待ち。定期監視PAUSED。",
            "v2の検証receiptと全ファイル・課題集合を確認後、Hydrus3課題の教師生成へ進む。",
        )
        print(
            json.dumps(
                {"version": 2, "pushed_at_jst": attempt["pushed_at_jst"], "phase": "running"}
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
