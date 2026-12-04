"""Record verified consolidation and the first teacher Notebook launch, after controller exit."""

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution
from consolidate_dependencies import verify_group


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    state = json.loads((execution.ARTIFACTS / "teacher_preparation_state.json").read_text())
    assert state["phase"] == "teacher_notebook_started"
    value = execution.config()
    plan = value["external_data"]["dependency_consolidation"]
    groups = []
    for group in plan["groups"]:
        job = state["jobs"][group["kind"]]
        assert job["phase"] == "verified"
        output = Path(job["output"]) / "artifacts/checkpoint"
        sha = verify_group(plan, group, output)
        proof = json.loads((output / "verification.json").read_text())
        assert sha == job["manifest_sha256"]
        groups.append({"kind": group["kind"], "version": job["version"],
                       "manifest_sha256": sha, "verification": proof})
    data = state["data"]
    metadata = data["metadata"]
    count = sum(len(metadata.get(key, [])) for key in (
        "kernel_sources", "dataset_sources", "model_sources", "competition_sources"))
    assert count <= value["runtime"]["kaggle_max_data_sources"]
    assert len(groups) == 31 and len(plan["source_parts"]) == 128
    assert plan["processed_issues"] == 5219
    metrics = json.loads((EXP / "metrics.json").read_text())
    execution_metrics = metrics["evidence"]["execution"]
    repair_path = execution.ARTIFACTS / "consolidation_cell_repair/evidence.json"
    repair = json.loads(repair_path.read_text())
    repaired = [row for row in groups if row["kind"] in {"deps_merge_001", "deps_merge_002"}]
    assert len(repaired) == 2 and all(row["version"] == 2 for row in repaired)
    repair.update(retry_pushed=True, repaired_versions_verified=repaired)
    execution.save(repair_path, repair)
    log = execution.ARTIFACTS / f"kaggle_data_v{data['version']}.log"
    log_text = log.read_text(errors="replace") if log.exists() else ""
    processed = re.findall(r"\[(\d+)/(\d+)\]", log_text)
    evidence = {
        "at": datetime.now(UTC).isoformat(),
        "plan_sha256": plan["plan_sha256"],
        "groups": groups,
        "original_parts": len(plan["source_parts"]),
        "dependency_receipts": plan["processed_issues"],
        "data": data,
        "data_started_at": execution_metrics["jobs"]["data"][str(data["version"])]["at"],
        "data_input_count": count,
        "data_log": str(log),
        "data_log_last_processed_counter": processed[-1] if processed else None,
        "teacher_examples_confirmed": False,
        "recurring_monitor": "PAUSED",
        "validation": execution_metrics["teacher_preparation"]["validation"],
    }
    output = execution.ARTIFACTS / "teacher_generation_start_20261020.json"
    execution.save(output, evidence)
    execution.record({
        "execution.consolidation_cell_repair": repair,
        "execution.teacher_generation_start_20261020": {
            "evidence": str(output), "at": evidence["at"],
            "data_started_at": evidence["data_started_at"],
            "data_version": data["version"], "data_kernel": metadata["id"],
            "verified_consolidation_groups": len(groups), "original_parts": 128,
            "dependency_receipts": 5219, "data_input_count": count,
            "recurring_monitor": "PAUSED",
        },
    }, status="running")
    note = (
        "- 依存環境の統合出力は全件の保存検証を終え、教師データ生成Notebookを起動した。"
        "現在のversion・入力数・実行証拠はmetricsのexecution.teacher_generation_start_20261020と"
        "[起動記録](artifacts/teacher_generation_start_20261020.json)を参照する。"
        "定期監視はPAUSED。次は課題別の環境検証、教師例の件数と保存manifestを確認する。"
    )
    notes_path = EXP / "SESSION_NOTES.md"
    text = notes_path.read_text()
    text = re.sub(r"(## 現在の作業\n\n).*?(?=\n## )", r"\g<1>" + note + "\n", text,
                  count=1, flags=re.S)
    entry = (
        "### 2026-10-20 統合保存の検証と教師生成の起動\n\n"
        "- 承認された001・002の修正版v2を各1回実行し、コピー件数、全ファイル検証、"
        "公開manifest SHAの一致を確認した。残り29本は初回v1で実行した。\n"
        "- 全31本の出力について元128本のファイル名・SHAが欠落なく保持されていることを再照合し、"
        "data・inferenceの入力接続先を切り替えた。依存環境の5,219課題は教師例数とは区別する。\n"
        "- 既存手順でdata Notebookを1回起動し、remote metadataを照合した。"
        "学習は起動しておらず、定期監視もPAUSEDを維持している。\n"
        "- 構造化された時刻・version・SHA・検査結果は"
        "[起動記録](artifacts/teacher_generation_start_20261020.json)とmetricsを正とする。\n\n"
    )
    if "### 2026-10-20 統合保存の検証と教師生成の起動" not in text:
        text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes_path.write_text(text)
    readme_path = EXP / "README.md"
    readme = readme_path.read_text()
    readme = re.sub(r"^- 次:.*$", "- 次: 教師データ生成Notebookの課題別検証と生成件数を確認する。"
                    "定期監視はPAUSED。[実行記録](SESSION_NOTES.md)を参照する。",
                    readme, count=1, flags=re.M)
    readme_path.write_text(readme)
    print(json.dumps({"evidence": str(output), "kernel": metadata["id"],
                      "version": data["version"], "input_count": count}, indent=2))
