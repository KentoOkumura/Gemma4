"""Record v1 failure and validate the prepared repair without pushing v2."""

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

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


if __name__ == "__main__":
    job = json.loads((ART / "training_run_20261030.json").read_text())
    assert job["version"] == 1 and job["phase"] == "failed_retry_not_authorized"
    assert job["observation"]["version_status"]["status"] == "ERROR"
    log = Path(job["log"]["path"])
    assert "cannot import name '_center'" in log.read_text()
    assert not job["optimizer_progress_confirmed"]
    package = EXP / "kaggle/train"
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    assert metadata == job["metadata"], "Repair must preserve resource and input attachments"
    assert sha(EXP / "config.yaml") == job["prepared"]["config_sha256"]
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
        target: ART / f"training_process_repair_{target}_20261030.log"
        for target in ("test-exp", "check-exp", "validate-exp", "prepare")
    }
    assert "21 passed" in logs["test-exp"].read_text()
    assert "All checks passed!" in logs["check-exp"].read_text()
    assert "files already formatted" in logs["check-exp"].read_text()
    assert "experiment validation passed (strict)" in logs["validate-exp"].read_text()
    assert "Prepared Kaggle notebook directory" in logs["prepare"].read_text()
    now = datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()
    evidence = {
        "at_jst": now,
        "kernel": job["kernel"],
        "failed_version": 1,
        "failure_observed_at_jst": job["observed_at_jst"],
        "failure": "ImportError: cannot import name '_center' from numpy._core.umath",
        "stage": "verify_tokenizers / transformers AutoTokenizer import",
        "numpy_before_install": "2.0.2",
        "numpy_installed": "2.3.5",
        "cause_assessment": (
            "Likely mixed in-memory pre-install NumPy and newly installed files; "
            "loaded version was not logged in v1"
        ),
        "optimizer_started": False,
        "log_sha256": sha(log),
        "log_path": str(log.relative_to(EXP)),
        "failed_source_sha256": job["prepared"]["source_sha256"],
        "repair": (
            "Install pinned wheels once, run the same source in a fresh interpreter, "
            "verify source/config/wheel receipt and inherit deadline; propagate child failure"
        ),
        "config_unchanged": True,
        "metadata_unchanged": True,
        "repair_source_sha256": sha(source),
        "repair_notebook_sha256": sha(source.with_suffix(".ipynb")),
        "package_sha256": sha(package / metadata["code_file"]),
        "metadata_sha256": sha(package / "kernel-metadata.json"),
        "all_embedded_files_verified": True,
        "targeted_tests_passed": 21,
        "checks": {
            target: {"path": str(path.relative_to(EXP)), "sha256": sha(path)}
            for target, path in logs.items()
        },
        "kaggle_repair_execution_verified": False,
        "retry_pushed": False,
        "retry_authorization": "pending; user's standing additional-retry restriction",
        "reference": "https://docs.python.org/3/library/importlib.html#importlib.reload",
    }
    execution.save(ART / "training_process_repair_20261030.json", evidence)
    execution.record(
        {
            "execution.training_run_20261030": job,
            "execution.training_process_repair_20261030": evidence,
            "execution.jobs.train.1": {
                "kind": "train",
                "version": 1,
                "metadata": job["metadata"],
                "outcome": "failed_retry_not_authorized",
                "at": job["pushed_at_jst"],
            },
        },
        status="failed",
    )
    message = (
        f"{now} 学習v1のERROR終了をversion指定APIとログで確認。NumPy 2.0.2から2.3.5への導入後、"
        "AutoTokenizer import中に`numpy._core.umath`の`_center` ImportError。学習step未開始、"
        "学習効果は未評価。旧モジュールがメモリに残った可能性が高いがv1ではloaded versionを未記録。"
        "依存導入後は新しいPython processへ移し、"
        "source/config/wheel manifestと元の期限を照合する修正を実装。"
        "設定・入力接続・学習条件は同一。対象21テストとcheck-exp・validate-expを通過、package全同梱ファイル照合済み。"
        "Kaggleでの修正確認は未実施、追加pushは承認待ち。"
        " [修復証拠](artifacts/training_process_repair_20261030.json)"
    )
    next_action = (
        "修正版の学習v2を同じ条件で1回再実行する承認待ち。"
        "承認後にGPU quotaと対象versionを再確認し、"
        "新しいPython processでのtokenizer・入力確認、学習step/lossと保存出力を確認する。"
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
        "- 次: " + next_action + " [修復証拠](artifacts/training_process_repair_20261030.json)",
        path.read_text(),
        count=1,
        flags=re.M,
    )
    text = text.replace(
        "学習v1を起動済み。現在の段階は[学習実行証拠](artifacts/training_run_20261030.json)を参照する。",
        "学習v1は初期化中に失敗。修正版の検査とpackage準備を終え、再実行承認待ち。現在の証拠は[修復記録](artifacts/training_process_repair_20261030.json)を参照する。",
    )
    path.write_text(text)
    print(message)
