"""Verify the small saved comparison results and summarize identical task pairs."""

import argparse
import gzip
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts/adapter_partitions_20261107"


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(record=False):
    state, plan = load(ART / "execution.json"), load(ART / "prepared.json")
    bundle = json.loads(gzip.decompress((EXP / "assets/comparison_base_v2.json.gz").read_bytes()))
    base = {json.loads(raw)["instance_id"]: json.loads(raw) for raw in bundle["results"].values()}
    all_rows, groups, jobs = [], {}, []
    for job in state["jobs"]:
        part = next(p for p in plan["partitions"] if p["kind"] == job["kind"])
        detail = dict(
            kind=job["kind"], version=job["version"], phase=job["phase"], tasks=job["tasks"]
        )
        if not job.get("assessment"):
            jobs.append(detail)
            continue
        directory = ART / "outputs" / job["kind"]
        assessment = load(directory / "assessment.json")
        assert sha(directory / "comparison_manifest.json") == assessment["manifest_sha256"]
        assert sha(directory / "comparison_sha256.json") == assessment["checksum_sha256"]
        checksums = load(directory / "comparison_sha256.json")
        for name in (
            "paired_results.json",
            "baseline_reuse.json",
            "adapter_probability_check.json",
        ):
            assert sha(directory / name) == checksums[name]
        receipt = load(directory / "baseline_reuse.json")
        assert receipt["partition"] == {k: part[k] for k in ("index", "public_ids", "confirm_ids")}
        for name, digest in receipt["inherited_result_sha256"].items():
            assert hashlib.sha256(bundle["results"][name].encode()).hexdigest() == digest
        current = []
        for group, key in (("public", "public_ids"), ("external", "confirm_ids")):
            for row in assessment["records"][group]:
                issue = row["instance_id"]
                path = (
                    "repeat_01/adapter/tasks/"
                    + hashlib.sha256(issue.encode()).hexdigest()[:24]
                    + ("/agent/" if group == "public" else "/external/")
                    + "attempt_001/result.json"
                )
                assert sha(directory / path) == checksums[path]
                assert load(directory / path) == row
                assert issue in part[key] and issue not in groups
                groups[issue] = group
                current.append(row)
            assert {r["instance_id"] for r in assessment["records"][group]} == set(part[key])
        detail.update(
            results=len(current),
            adapter_resolved=sum(bool(r["resolved"]) for r in current),
            base_resolved_same_tasks=sum(bool(base[r["instance_id"]]["resolved"]) for r in current),
            outcomes=dict(Counter(r.get("outcome") for r in current)),
            adapter_probability_verified=load(directory / "adapter_probability_check.json")[
                "verified"
            ],
            verification="Consumed result JSONs and small evidence; large traces not fetched",
        )
        all_rows.extend(current)
        jobs.append(detail)
    counts = {}
    for group in ("public", "external"):
        rows = [r for r in all_rows if groups[r["instance_id"]] == group]
        counts[group] = dict(
            tasks=len(rows),
            adapter_resolved=sum(bool(r["resolved"]) for r in rows),
            base_resolved_same_tasks=sum(bool(base[r["instance_id"]]["resolved"]) for r in rows),
        )
    report = dict(
        checked_at_jst=datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
        jobs=jobs,
        saved_adapter_results=len(all_rows),
        total_tasks=167,
        paired_saved_results=counts,
        outcome_counts=dict(Counter(r.get("outcome") for r in all_rows)),
        error_messages=dict(Counter(r.get("error_message", "") for r in all_rows)),
        zero_tool_calls=sum(r.get("tool_calls") == 0 for r in all_rows),
        zero_tokens=sum(r.get("total_tokens") == 0 for r in all_rows),
        empty_patch=sum("agent_patch" in r and not r["agent_patch"] for r in all_rows),
        llm_call_counts=dict(Counter(str(r.get("total_llm_calls")) for r in all_rows)),
        experiment_judgment="pending",
        all_output_file_contents_reverified=False,
    )
    observation = ART / "observation.json"
    if observation.exists():
        value = load(observation)
        if value["observed_at_jst"].startswith("2026-11-08"):
            report["observation"] = {
                **value,
                "jobs": [
                    {k: v for k, v in item.items() if k != "events"} for item in value["jobs"]
                ],
            }
    target = ART / "progress_20261108.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if record:
        sys.path.insert(0, str(EXP))
        import run_execution

        run_execution.record({"execution.adapter_partitions_20261107.progress_20261108": report})
        base_total = sum(item["base_resolved_same_tasks"] for item in counts.values())
        adapter_total = sum(item["adapter_resolved"] for item in counts.values())
        public_timeouts = sum(
            groups[r["instance_id"]] == "public" and r.get("outcome") == "timeout" for r in all_rows
        )
        current_job = report.get("observation", {}).get("jobs", [{}])[-1]
        current_status = (
            current_job.get("remote", {}).get("version_status", {}).get("status", "未確認")
        )
        current_progress = current_job.get("adapter_task_completions", "未確認")
        action = (
            "005の保存結果を確認し、全体を集計する。解決数の低下と生成応答のtimeoutを切り分ける。"
        )
        link = "[分割評価の途中確認](artifacts/adapter_partitions_20261107/progress_20261108.json)"
        message = (
            f"{report['checked_at_jst']} 保存済み{len(all_rows)}/167課題の結果SHAと対照を照合。"
            f"同じ課題でbase={base_total}件、v13 adapter={adapter_total}件解決。"
            f"公開{counts['public']['tasks']}件中{public_timeouts}件で課題別8分timeout。"
            f"005={current_status}、ログ上{current_progress}/32件終了。"
            f"全体未完了、原因・採否は未確定。{link}"
        )
        for name, heading, history in (
            ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
            ("result.md", "次", "実行証拠"),
        ):
            path = EXP / name
            text = path.read_text()
            if name == "SESSION_NOTES.md":
                text = re.sub(
                    r"(## 現在の作業\n).*?(?=\n## )",
                    lambda m: m[1] + "\n- " + message + "\n",
                    text,
                    count=1,
                    flags=re.S,
                )
            text = re.sub(
                rf"(## {heading}\n).*?(?=\n## |\Z)",
                lambda m: m[1] + "\n" + action + " " + link + "\n",
                text,
                count=1,
                flags=re.S,
            )
            text = text.replace(f"## {history}\n", f"## {history}\n\n- {message}\n", 1)
            path.write_text(text)
        path = EXP / "README.md"
        path.write_text(
            re.sub(
                r"^- 次:.*$", "- 次: " + action + " " + link, path.read_text(), count=1, flags=re.M
            )
        )
        path.write_text(
            re.sub(
                r"^- リスク:.*$",
                "- リスク: adapterの適用は確認したが、途中の解決数は対照を大幅に下回る。"
                "全体集計とtimeoutの原因切り分けは未了。",
                path.read_text(),
                count=1,
                flags=re.M,
            )
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    main(parser.parse_args().record)
