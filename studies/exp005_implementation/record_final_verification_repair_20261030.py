"""Verify a prepared repair package and record pending retry approval; never push."""

# ruff: noqa: I001
import ast
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import jupytext
import yaml

import repair_final_verification_20261030 as repair
from data_pipeline import digest, file_sha

EXP, ART, KIND, execution = repair.EXP, repair.ART, repair.KIND, repair.execution


def function(source, name):
    return ast.dump(next(n for n in ast.parse(source).body if getattr(n, "name", "") == name))


def main():
    evidence = json.loads(repair.REPAIR.read_text())
    assert not evidence["retry_authorized"]
    logs = {}
    for name, marker in (
        ("check-exp", "files already formatted"),
        ("test-exp", "502 passed"),
        ("validate-exp", "experiment validation passed (strict)"),
        ("study-check", "All checks passed!"),
    ):
        path = ART / f"final_audit_repair_{name}_20261030.log"
        text = path.read_text()
        assert marker in text and "FAILED" not in text, name
        logs[name] = {"path": str(path), "sha256": file_sha(path), "passed": True}
    source = EXP / f"{EXP.name}_{KIND}.py"
    asset = EXP / "assets/corpus_verify_round7_config_20261030.yaml"
    package = EXP / "kaggle" / KIND
    metadata_path = package / "kernel-metadata.json"
    metadata = json.loads(metadata_path.read_text())
    v1 = json.loads(
        (
            Path(evidence["v1_snapshot_directory"]) / "corpus_verify_round7_run_20261030.json"
        ).read_text()
    )
    assert metadata == v1["metadata"]
    assert not metadata["enable_gpu"] and not metadata["enable_internet"]
    assert metadata["is_private"] and not metadata["model_sources"]
    body_path = package / metadata["code_file"]
    body = json.loads(body_path.read_text())
    original = json.loads(source.with_suffix(".ipynb").read_text())
    assert body["cells"][1:] == original["cells"]
    paired = jupytext.read(source)
    assert [c.source for c in paired.cells] == ["".join(c["source"]) for c in original["cells"]]
    assert function(source.read_text(), "checked_generation") == function(
        (EXP / "corpus_merge.py").read_text(), "checked_generation"
    )
    bootstrap = ast.parse("".join(body["cells"][0]["source"]))
    literals = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in bootstrap.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(literals["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        support = literals["_KAGGLE_SUPPORT_MANIFEST"]
        assert set(z.namelist()) == set(support)
        for name, item in support.items():
            data = z.read(name)
            assert len(data) == item["bytes"]
            assert hashlib.sha256(data).hexdigest() == item["sha256"]
        assert z.read("config.yaml") == asset.read_bytes()
    frozen = yaml.safe_load(asset.read_text())
    plan = json.loads(repair.build.PLAN.read_text())
    assert frozen["output_verification"] == {"plan": plan, "plan_sha256": digest(plan)}
    assert digest(plan) == evidence["corrected_plan_sha256"]
    preparation = json.loads((ART / "final_preparation_20261030.json").read_text())
    assert all(file_sha(Path(p)) == sha for p, sha in preparation["protected_files"].items())
    state = json.loads((ART / "corpus_verify_round7_run_20261030.json").read_text())
    assert state["version"] == 1 and state["observation"]["version_status"]["status"] == "ERROR"
    evidence.update(
        phase="fixed_validated_prepared_pending_retry_approval",
        prepared_at_jst=repair.runner.chain.now(),
        tests=logs,
        prepared_package={
            "path": str(body_path),
            "sha256": file_sha(body_path),
            "source_sha256": file_sha(source),
            "config_sha256": file_sha(asset),
            "metadata_sha256": file_sha(metadata_path),
            "metadata_unchanged": True,
            "bootstrap_files_verified": len(support),
            "notebook_matches_source": True,
            "checked_generation_matches_tested_helper": True,
        },
    )
    execution.save(repair.REPAIR, evidence)
    execution.record(
        {
            "execution.corpus_parallel.final_verification_repair_20261030": str(repair.REPAIR),
            "execution.corpus_parallel.phase": "round7_verification_failed_pending_retry_approval",
            "execution.corpus_parallel.final_verification_tests_20261030": {
                "test_count": 502,
                "check_exp": True,
                "validate_exp_strict": True,
            },
        },
        status="running",
    )
    link = "[保存検証v1の失敗と修正](artifacts/corpus_verify_round7_repair_20261030.json)"
    summary = (
        evidence["prepared_at_jst"]
        + " 新4本の全ファイル検証corpus_verify_round7 v1は07:21 JSTにERRORを確認。"
        "途中保存用の検証条件が全件完了のmanifestを誤って拒否し、"
        "merge_generation_identity_mismatchとなった。元出力の破損を検出した結果ではない。"
        "完了状態と件数を明示照合する修正と502件のtest-exp、check-exp、strict validate-expが通過。"
        "同一Notebookの修正版v2用パッケージと埋め込み設定を検証済み、追加pushは未実施。"
        "新698課題・274例の全ファイル再検証は未完了。"
        "Hydrus590/591/593の教師生成は承認済みで、保存検証成功後に開始予定。"
        "元4本のsource・manifest・versionを保持し、定期監視はPAUSED。 " + link
    )
    next_action = (
        "同じ保存検証Notebookへの追加retry pushの承認待ち。修正版v2を1回実行し、"
        "全ファイル検証成功後、承認済みのHydrus3課題の教師生成へ進む。 " + link
    )
    for filename, current, next_heading, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / filename
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + summary + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {next_heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        heading = f"## {history}\n\n"
        assert heading in text
        path.write_text(text.replace(heading, heading + "- " + summary + "\n\n", 1))
    readme = EXP / "README.md"
    text = re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
    text = text.replace(
        "へ`corpus_verify_round6`、Hydrus診断", "へ`corpus_verify_round7`、Hydrus診断"
    )
    readme.write_text(text)
    print(
        json.dumps(
            {"phase": evidence["phase"], "tests": 502, "package": evidence["prepared_package"]}
        )
    )


if __name__ == "__main__":
    main()
