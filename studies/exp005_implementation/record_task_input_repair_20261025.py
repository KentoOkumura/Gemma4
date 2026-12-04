"""Record the tested repair without changing running packages, configs or states."""

import json
import re
from pathlib import Path

import run_corpus_continuation_20261025 as run


def main():
    exp, art = run.EXP, run.ART
    path = art / "task_input_validation_repair_20261025.json"
    report = json.loads(path.read_text())
    sha = run.file_sha
    assert all(sha(Path(p)) == pin for p, pin in report["protected_files"].items())
    for candidate in report["candidates"].values():
        assert sha(Path(candidate["source"])) == candidate["source_sha256"]
        assert sha(Path(candidate["notebook"])) == candidate["notebook_sha256"]
        assert candidate["original_functions_unchanged"]
    test_log = art / "task_input_tests_20261025.log"
    match = re.search(r"(\d+) passed", test_log.read_text())
    assert match and "FAILED" not in test_log.read_text()
    assert int(match[1]) == 464
    assert "All checks passed!" in (art / "task_input_check_20261025.log").read_text()
    assert (
        "experiment validation passed (strict)"
        in (art / "task_input_validate_20261025.log").read_text()
    )
    observation_path = art / "task_input_worker001_observation_20261025.json"
    observation = json.loads(observation_path.read_text())
    assert observation["version"] == observation["after"]["latest_version"] == 6
    report.update(
        finished_at_jst=run.chain.now(),
        phase="repair_tested_candidates_prepared_not_dispatched",
        cause={
            "eager_dependency_roots": 128,
            "description": (
                "All preserved dependency outputs were verified and staged before any task. "
                "This included unrelated tasks and duplicate Python trees in historical roots."
            ),
            "worker002_version": 4,
            "worker002_hashed_files": 234200,
            "worker002_hashed_bytes": 284177996336,
            "worker002_verification_elapsed_seconds_at_least": 34309.847,
            "worker002_task_results": 0,
        },
        fix={
            "pinned_manifests_indexed_at_startup": True,
            "consumed_task_files_fully_verified_before_use": True,
            "same_receipt_snapshot_interpreter_precedence": True,
            "readonly_python_sha_and_file_view_reused": True,
            "writable_files_copied_and_rehashed": True,
            "unverified_inputs_not_exposed": True,
            "verification_within_corpus_deadline": True,
            "corrupt_inputs_not_sealed_as_task_results": True,
            "source": str(exp / "task_dependency_inputs.py"),
            "source_sha256": sha(exp / "task_dependency_inputs.py"),
            "builder": str(Path(__file__).with_name("build_task_input_candidates_20261025.py")),
        },
        checks={
            "test_exp_passed": int(match[1]),
            "check_exp_passed": True,
            "validate_exp_passed": True,
            "logs": {
                name: {"path": str(art / name), "sha256": sha(art / name)}
                for name in (
                    test_log.name,
                    "task_input_check_20261025.log",
                    "task_input_validate_20261025.log",
                    "task_input_candidates_build_20261025.log",
                )
            },
        },
        worker001_observation=str(observation_path),
        worker001_latest_status=observation["after"]["status"],
        worker001_last_input_verification=observation["last_input_verification"],
        worker001_new_task_results=observation["log"]["task_result_count"],
        original_sources_configs_packages_and_states_unchanged=True,
        candidate_push_performed=False,
        remote_mutations=False,
        kaggle_speedup_measured=False,
    )
    run.chain.repair.execution.save(path, report)
    # Keep the record-exp argument bounded; the full evidence is in the file.
    run.chain.repair.execution.record(
        {
            "execution.corpus_parallel.task_input_validation_repair_20261025": {
                "at_jst": report["finished_at_jst"],
                "phase": report["phase"],
                "evidence": str(path),
                "checks": {k: v for k, v in report["checks"].items() if k != "logs"},
                "source_sha256": report["fix"]["source_sha256"],
                "worker001_observation": str(observation_path),
                "candidate_push_performed": False,
                "kaggle_speedup_measured": False,
            }
        }
    )
    link = "[入力検証の修正と検査結果](artifacts/task_input_validation_repair_20261025.json)"
    message = (
        f"{report['finished_at_jst']} 入力検証の修正を完了。128個の保存出力を課題開始前に"
        "一括検証・配置していたため、002 v4は約284GBの検証に少なくとも9時間32分を使用し、"
        "新規課題0件で途中保存となった。固定manifestを索引化し、使用する課題のreceipt・wheel・"
        "snapshot・Python全ファイルを使用前に検証する方式へ修正。読み取り専用の同じPythonは"
        "SHAと検証済みファイルの配置を再利用し、使用しない過去出力は読み込まない。"
        "入力の選択順、教師生成・採点・保存関数、破損拒否、Sphinx索引、絶対期限を維持。"
        "464件のtest-exp、check-exp、validate-expが通過し、別ディレクトリに修正候補5本を生成。"
        "Kaggleへの反映と短縮時間の実測は未実施。001 v6は12:19 JSTのversion指定APIでRUNNING、"
        "検証件数は65,150ファイル・86,599,927,423 bytesへ増加、課題結果は0件。"
        "全workerの送信済みファイル・設定・stateのSHA一致を確認。追加push・cancelなし、"
        "定期監視PAUSED。 " + link
    )
    next_action = (
        "001 v6の継続を維持する。次回の再開時は新しい保存出力をKaggle上で全ファイル検証し、"
        "未処理課題への分割・継承を確定してから、今回の入力検証修正を適用したNotebookを使う。"
        "候補生成入口は[build_task_input_candidates_20261025.py]"
        "(../../studies/exp005_implementation/build_task_input_candidates_20261025.py)。"
        "現在の候補は既存分割を維持しており、そのままの追加pushはしない。学習は未開始。 " + link
    )
    readme = exp / "README.md"
    readme.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
    )
    for filename, current, next_header, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        document = exp / filename
        text = document.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {next_header}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        heading = f"## {history}\n\n"
        document.write_text(text.replace(heading, heading + "- " + message + "\n\n", 1))
    assert all(sha(Path(p)) == pin for p, pin in report["protected_files"].items())
    print(message)


if __name__ == "__main__":
    main()
