"""Record the local repair without resuming stopped Kaggle execution."""

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    artifacts = execution.ARTIFACTS
    report_path = artifacts / "environment_repair_20261020.json"
    assert not report_path.exists(), "Repair already recorded"
    metrics = json.loads((EXP / "metrics.json").read_text())
    state_path = artifacts / "teacher_preparation_state.json"
    state = json.loads(state_path.read_text())
    assert metrics["status"] == "failed"
    assert state["phase"] == "user_stopped_pending_repair"
    assert state["data"]["version"] == 3 and state["data"]["phase"] == "blocked"
    assert len(state["jobs"]) == 31
    assert all(job["phase"] == "verified" for job in state["jobs"].values())
    runner = metrics["evidence"]["execution"]["runner"]
    assert not Path(f"/proc/{runner['process_id']}").exists()
    preserved_paths = [
        state_path,
        artifacts / "execution_state.json",
        artifacts / "execution_heartbeat.json",
        artifacts / "dependency_parallel_state.json",
    ]
    preserved_sha = {str(path.relative_to(ROOT)): digest(path) for path in preserved_paths}

    check = artifacts / "environment_repair_check_20261020.log"
    tests = artifacts / "environment_repair_tests_20261020.log"
    assert "All checks passed!" in check.read_text()
    assert "files already formatted" in check.read_text()
    match = re.search(r"(\d+) passed in ([0-9.]+)s", tests.read_text())
    assert match and int(match[1]) == 183
    config = yaml.safe_load((EXP / "config.yaml").read_text())["external_data"]
    next_sha = hashlib.sha256(
        b"\n".join(
            (EXP / name).read_bytes()
            for name in ("prepare_external_dependencies.py", "environment.py")
        )
    ).hexdigest()
    assert next_sha == config["dependency_preparation_next_source_sha256"]
    assert next_sha != config["dependency_preparation_source_sha256"]
    names = [
        "environment.py",
        "prepare_external_dependencies.py",
        "data_pipeline.py",
        "notebook_progress.py",
        "config.yaml",
        "requirements.md",
        "tests/test_environment_repair.py",
        "tests/test_notebook_progress.py",
        "tests/test_dependency_migration.py",
        "tests/test_capacity_recovery.py",
        "tests/test_parallel_dependencies.py",
    ]
    names += [
        f"{EXP.name}_{kind}.{extension}"
        for kind in ("dependencies", "data", "inference")
        for extension in ("py", "ipynb")
    ]
    source_sha = {str((EXP / name).relative_to(ROOT)): digest(EXP / name) for name in names}
    for name in ("build_experiment.py", "rebuild_environment_repair.py"):
        path = ROOT / "studies/exp005_implementation" / name
        source_sha[str(path.relative_to(ROOT))] = digest(path)
    at = datetime.now(UTC)
    report = {
        "at": at.isoformat(),
        "at_jst": at.astimezone(ZoneInfo("Asia/Tokyo")).isoformat(),
        "authorization": "User requested code repair after stopping data v3",
        "scope": "Local environment construction and verification repair",
        "changes": [
            "Collect actual isolated build dependency versions, including hook dependencies",
            "Require fresh offline install replay before marking new preparation ready",
            "Propagate failed preparation receipt before starting an environment",
            "Install each patched grading source into its own environment to rebuild native modules",
            "Preserve excluded task checkpoints only under the same input/config/source contract",
            "Log environment verification and teacher generation outcomes separately",
            "Enforce aggregate installation timeout and terminate shell child processes",
        ],
        "validation": {
            "check": {"path": str(check.relative_to(ROOT)), "sha256": digest(check)},
            "tests": {
                "path": str(tests.relative_to(ROOT)),
                "sha256": digest(tests),
                "passed": int(match[1]),
                "elapsed_seconds": float(match[2]),
            },
            "native_compilation": "Tiny local C fixture; patched implementation and isolation verified",
            "notebook_roundtrip": "dependencies/data/inference Python and ipynb roundtrips verified",
        },
        "source_sha256": source_sha,
        "historical_preparation_source_sha256": config["dependency_preparation_source_sha256"],
        "next_preparation_source_sha256": next_sha,
        "preserved_execution_state_sha256": preserved_sha,
        "runner_pid": runner["process_id"],
        "runner_process_alive": False,
        "limitations": [
            "Existing saved wheel archives have not been supplemented",
            "Actual failed tasks have not been rerun on Kaggle with the repair",
            "Recorded Python 3.7, source, license and other preparation failures are not repaired by propagation",
            "Collection errors remain excluded under the unchanged acceptance criteria",
            "Fresh preparation requires a separate contract from historical saved outputs",
        ],
        "additional_push_performed": False,
        "data_unblocked": False,
        "recurring_monitor_resumed": False,
        "model_training_or_comparison_performed": False,
        "next_action": "Prepare Kaggle supplementation/verification of missing wheels before authorized data retry",
    }
    execution.save(report_path, report)
    execution.record({
        "execution.environment_repair_20261020": {
            "at": report["at"],
            "evidence": str(report_path),
            "check_exp": "passed",
            "test_exp_passed": int(match[1]),
            "next_preparation_source_sha256": next_sha,
            "actual_task_kaggle_validation": "not_run",
            "additional_push_performed": False,
            "data_unblocked": False,
        }
    })
    assert json.loads((EXP / "metrics.json").read_text())["status"] == metrics["status"]
    assert all(digest(ROOT / name) == expected for name, expected in preserved_sha.items())
    assert json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]["runner"] == runner

    evidence = "[修復証拠](artifacts/environment_repair_20261020.json)"
    current = (
        "- 環境構築・検証のコード修正とローカル検査を完了。"
        "保存済みwheelへの不足分の追加と実課題のKaggle検証は未実施。"
        "data v3の停止・再実行保留と定期監視PAUSEDを維持。"
        + evidence + "と次のアクションを参照。"
    )
    next_actions = (
        "- 保存済み入力を保持したまま、新しい準備契約で不足するビルド依存をKaggle上で"
        "補充し、保存manifest・SHAと実課題のオフライン再構築を確認する。"
        "旧workerをそのまま再pushする方法は使わない。\n"
        "- 確認後にdataの再実行を判断する。追加push・保留解除は新しいユーザー承認後。"
        "テスト収集エラーの合格条件は変更していない。定期監視はPAUSED、"
        "Gemmaの学習・比較は未実施。\n"
    )
    notes_path = EXP / "SESSION_NOTES.md"
    notes = notes_path.read_text()
    notes = re.sub(
        r"## 現在の作業\n.*?(?=\n## )",
        "## 現在の作業\n\n" + current + "\n",
        notes,
        count=1,
        flags=re.S,
    )
    entry = f"""### {at.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d %H:%M JST")} data v3停止後の環境構築・検証の修復

- ユーザーの「修正してください」に従ってコードを修復した。pipの隔離ビルド環境から版付き依存を保存し、新しい環境で保存wheelだけによる再導入が通った場合に準備成功とする。既存の保存済みwheelへの追加は未実施。
- 失敗receiptの元理由を環境起動前に引き継ぎ、同一契約で除外済みの課題を毎回処理し直さないよう修正。環境検証と教師生成の結果を課題ログで区別した。
- パッチごとに独立したソース・venvへinstallを実行し、コンパイル済みモジュールを再構築する。小さなCライブラリの回帰テストでパッチによる結果の変化と作業領域の分離を確認した。実際のQiskit課題は未検証。
- install全体の時間制限と、時間切れ時のpip・コンパイラ・pytestを含む子プロセス終了を修正。教師生成の保存余裕を追加install回数に合わせた。テスト収集エラーを合格扱いにする変更は行っていない。
- `make check-exp EXP=exp005_external_rebench_edit_sft`通過、`make test-exp EXP=exp005_external_rebench_edit_sft`は183件通過。dependencies・data・inferenceのPythonとNotebookを再生成し往復変換を確認した。
- 保存済み入力の実装SHAと次の修正版SHAを区別した。31本の保存済みstate、data v3のblocked、監視停止を維持。Kaggle再push・保留解除・定期監視再開は行っていない。{evidence}を参照する。

"""
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = re.sub(
        r"## 次のアクション\n.*\Z",
        "## 次のアクション\n\n" + next_actions,
        notes,
        flags=re.S,
    )
    notes_path.write_text(notes)
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$",
        "- 次: コード修復とローカル検査後、Kaggle上で不足wheelの補充と実課題の検証が必要。"
        "再実行は保留、定期監視はPAUSED。[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(),
        count=1,
        flags=re.M,
    ))
    result = EXP / "result.md"
    text = result.read_text().replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n- 2026-10-20、停止後に依存保存・失敗理由の引き継ぎ・"
        "独立した検証環境・再開・時間切れ処理を修復した。"
        + evidence + "にローカル検査と生成NotebookのSHAを記録。"
        "既存wheelの補充と実課題のKaggle検証は未実施で、学習効果は判断できない。\n\n",
        1,
    )
    text = re.sub(
        r"## 次\n.*\Z",
        "## 次\n\nコード修復後の不足wheel補充・実課題検証は"
        "[次のアクション](SESSION_NOTES.md#次のアクション)を参照する。"
        "再実行は保留、定期監視はPAUSED。\n",
        text,
        flags=re.S,
    )
    result.write_text(text)
    print(json.dumps({"evidence": str(report_path), "tests_passed": int(match[1]),
                      "execution_state_preserved": True}, ensure_ascii=False))
