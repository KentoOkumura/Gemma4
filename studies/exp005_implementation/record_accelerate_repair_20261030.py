"""Validate and record the local Accelerate repair; no remote mutations."""

import ast
import base64
import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    job = json.loads((ART / "training_v2_run_20261030.json").read_text())
    assert job["version"] == 2 and job["phase"] == "failed_retry_not_authorized"
    assert job["fresh_process_verified"] and not job["optimizer_progress_confirmed"]
    old_source = ART / "training_v2_source_before_accelerate_repair_20261030.py"
    startup = next(e for e in job["startup_events"] if e["stage"] == "training_fresh_process_start")
    assert sha(old_source) == startup["source_sha256"]
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    baseline = yaml.safe_load(
        (ART / "training_config_before_accelerate_repair_20261030.yaml").read_text()
    )
    policy = config["training"].pop("dependency_repairs")
    assert config == baseline
    package = EXP / "kaggle/train"
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    assert metadata == job["metadata"]
    notebook = json.loads((package / metadata["code_file"]).read_text())
    assert notebook["cells"][1:] == json.loads((EXP / metadata["code_file"]).read_text())["cells"]
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    source = EXP / f"{EXP.name}_train.py"
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == {"config.yaml", "project.yml", source.name}
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = z.read(name)
            assert len(raw) == expected["bytes"]
            assert hashlib.sha256(raw).hexdigest() == expected["sha256"]
            assert raw == (ROOT / name if name == "project.yml" else EXP / name).read_bytes()
    logs = {
        name: ART / f"accelerate_repair_{name}_20261030.log"
        for name in ("targeted_tests", "environment_tests", "check-exp", "validate-exp", "prepare")
    }
    test_text = logs["targeted_tests"].read_text()
    passed = re.search(r"(\d+) passed", test_text)
    assert passed and " failed" not in test_text and "ERROR" not in test_text
    assert "2 passed" in logs["environment_tests"].read_text()
    assert "All checks passed!" in logs["check-exp"].read_text()
    assert "files already formatted" in logs["check-exp"].read_text()
    assert "experiment validation passed (strict)" in logs["validate-exp"].read_text()
    assert "Prepared Kaggle notebook directory" in logs["prepare"].read_text()
    now = datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()
    evidence = dict(
        at_jst=now,
        failed_version=2,
        kernel=job["kernel"],
        failure="accelerate.big_modeling / utils.bnb circular import during tokenizer setup",
        failed_source_sha256=sha(old_source),
        failed_log_sha256=sha(job["log"]["path"]),
        repair="Move only big_modeling imports into the two functions that use them",
        dependency_repairs=policy,
        wheel_inspection=json.loads(
            (ART / "accelerate_import_review_20261030/evidence.json").read_text()
        ),
        training_settings_unchanged_except_explicit_repair=True,
        metadata_unchanged=True,
        repair_source_sha256=sha(source),
        repair_notebook_sha256=sha(source.with_suffix(".ipynb")),
        repair_config_sha256=sha(EXP / "config.yaml"),
        package_sha256=sha(package / metadata["code_file"]),
        all_embedded_files_verified=True,
        tests_passed=int(passed[1]),
        unrelated_environment_tests_rechecked=2,
        initial_test_run={
            "path": "artifacts/accelerate_repair_tests_20261030.log",
            "result": "interrupted after 419 passed, 3 failed",
            "resolved_failures": (
                "1 existing mocked-launch test updated for the new pre-launch dependency guard; "
                "2 unrelated nested-pytest tests had child test_value deselected by inherited -k; "
                "child selection corrected and both rechecked without production changes"
            ),
        },
        checks={
            name: dict(path=str(path.relative_to(EXP)), sha256=sha(path))
            for name, path in logs.items()
        },
        local_validation_scope=(
            "Real pinned bnb source; original cycle reproduced; "
            "repaired imports/functions verified "
            "with lightweight stubs for unrelated torch/model APIs; AST calculation-body parity; "
            "version/hash/receipt guards and existing experiment tests"
        ),
        kaggle_repair_execution_verified=False,
        full_training_stack_import_verified=False,
        retry_pushed=False,
        retry_authorization="pending; standing per-retry approval restriction",
    )
    execution.save(ART / "accelerate_import_repair_20261030.json", evidence)
    execution.record({"execution.accelerate_import_repair_20261030": evidence}, status="failed")
    message = (
        f"{now} 学習v2のAccelerate循環importを局所修正。固定wheelのSHAを照合し、"
        "bnb.pyの2関数が使用するimportだけを関数内へ移した。元sourceで失敗を再現し、"
        "修正後の読み込みと関数呼び出し、計算本体の不変性、version・SHA・receiptの拒否条件を検査。"
        f"実験テスト{passed[1]}件、check-exp、validate-exp通過。送信package全3ファイルを照合済み。"
        "教師・モデル・学習条件・依存versionは維持。Kaggleでの修正確認と学習は未実施、追加pushなし。"
        " [修復証拠](artifacts/accelerate_import_repair_20261030.json)"
    )
    next_action = (
        "修正版の学習v3を1回再実行する承認待ち。承認後は最新versionとGPU枠を確認し、"
        "依存修正のSHA照合、Accelerate読み込み、tokenizer・教師入力の照合、step/lossを確認する。"
        "定期監視はPAUSEDのまま。"
    )
    for name, current, heading, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        marker = f"## {history}\n\n"
        path.write_text(text.replace(marker, marker + "- " + message + "\n\n", 1))
    path = EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$",
        "- 次: " + next_action + " [修復証拠](artifacts/accelerate_import_repair_20261030.json)",
        path.read_text(),
        count=1,
        flags=re.M,
    )
    path.write_text(text)
    print(json.dumps(evidence, ensure_ascii=False))


if __name__ == "__main__":
    main()
