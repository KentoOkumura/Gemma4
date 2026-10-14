"""Compare saved task results and trace timing; never run submitted code."""

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
EXP = ROOT / "experiments/exp003_v19_reference_reproduction"
SOURCES = {
    "exp001": ROOT / "experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts",
    "v19": EXP / "artifacts/kaggle_v4/output/artifacts",
}
PAIR = EXP / "artifacts/rescore_v1/paired_results.csv"
TASKS = ROOT / "data/raw/tasks.jsonl"


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def union_seconds(intervals):
    total, end = 0.0, 0.0
    for start, stop in sorted(intervals):
        assert stop >= start - 0.01
        total += max(0.0, stop - max(start, end))
        end = max(end, stop)
    return total


def trace_stats(path, agent_seconds):
    trace = load(path)
    counts, author_calls = Counter(), Counter()
    intervals, by_name, by_author = [], defaultdict(list), defaultdict(list)
    special = Counter()
    analysis_times = []
    call_times = []
    steps_by_author = Counter()
    gaps_by_author = Counter()
    previous_event_end = 0.0
    observed_events = []
    for step in trace["steps"]:
        step_extra = step.get("extra", {})
        if step.get("source") == "agent" and "elapsed_s" in step_extra:
            event_time = min(agent_seconds, step_extra["elapsed_s"])
            author = step_extra.get("author", "unknown")
            steps_by_author[author] += 1
            gaps_by_author[author] += max(0.0, event_time - previous_event_end)
            observed_events.append((author, event_time))
            previous_event_end = max(previous_event_end, event_time)
        if step_extra.get("author") == "code_analyzer" and "elapsed_s" in step_extra:
            analysis_times.append(step_extra["elapsed_s"])
        calls = step.get("tool_calls", [])
        observation = step.get("observation", {})
        obs_extra = observation.get("extra", {})
        for call in calls:
            name = call["function_name"]
            extra = call.get("extra", {})
            author = extra.get("author", "unknown")
            counts[name] += 1
            author_calls[author] += 1
            args = call.get("arguments", {})
            command = str(args.get("command", ""))
            if name == "run_command":
                special["pytest_or_unittest"] += bool(re.search(r"pytest|unittest", command))
                special["g4edit_trace"] += "g4edit.py" in command and "--trace" in command
                special["g4edit_edit"] += "g4edit.py" in command and "<<<<<<< SEARCH" in command
            if name == "run_skill_script":
                special["editor_install"] += args.get("file_path") == "scripts/install.py"
            obs = str(observation.get("content", ""))
            special["not_applied_observation"] += "NOT_APPLIED" in obs
            special["invalid_arguments_observation"] += "INVALID_ARGUMENTS" in obs
            if "elapsed_s" in extra:
                call_times.append(extra["elapsed_s"])
            if (
                len(calls) == 1
                and "elapsed_s" in extra
                and "elapsed_s" in obs_extra
                and obs_extra.get("tool_name") == name
            ):
                interval = (
                    max(0.0, extra["elapsed_s"]),
                    min(agent_seconds, obs_extra["elapsed_s"]),
                )
                if interval[1] >= interval[0]:
                    intervals.append(interval)
                    by_name[name].append(interval)
                    by_author[author].append(interval)
                    previous_event_end = max(previous_event_end, interval[1])
    tool_seconds = union_seconds(intervals)
    assert tool_seconds <= agent_seconds + 0.01
    return {
        "trace_tool_calls": sum(counts.values()),
        "tools": dict(counts),
        "authors": dict(author_calls),
        "operations": dict(special),
        "observed_tool_seconds": tool_seconds,
        "other_agent_seconds": agent_seconds - tool_seconds,
        "tool_seconds_by_name": {k: union_seconds(v) for k, v in by_name.items()},
        "tool_seconds_by_author": {k: union_seconds(v) for k, v in by_author.items()},
        "analysis_author_observed": bool(analysis_times),
        "analysis_first_event_s": min(analysis_times) if analysis_times else None,
        "analysis_last_event_s": max(analysis_times) if analysis_times else None,
        "trace_final_metrics": trace.get("final_metrics", {}),
        "agent_steps_by_author": dict(steps_by_author),
        "inter_event_wait_seconds_by_next_author": dict(gaps_by_author),
        "unobserved_tail_seconds": max(0.0, agent_seconds - previous_event_end),
        "coder_event_after_analyzer": any(
            author == "swe_coder" and t > min(analysis_times) for author, t in observed_events
        )
        if analysis_times
        else None,
        "matched_timed_tool_calls": len(intervals),
        "trace_path": str(path.relative_to(ROOT)),
        "trace_sha256": sha(path),
    }


def main():
    paired = list(csv.DictReader(PAIR.open()))
    tasks = {r["instance_id"]: r for r in map(json.loads, TASKS.read_text().splitlines())}
    all_results = {
        name: {r["instance_id"]: r for r in load(path / "task_results.json")}
        for name, path in SOURCES.items()
    }
    assert len(paired) == len(tasks) == 129
    assert all(set(rows) == set(tasks) for rows in all_results.values())
    files = [PAIR, TASKS] + [path / "task_results.json" for path in SOURCES.values()]
    details, flat = [], []
    for pair in paired:
        task_id = pair["instance_id"]
        key = hashlib.sha256(task_id.encode()).hexdigest()[:24]
        task = tasks[task_id]
        entry = {
            "instance_id": task_id,
            "repo": task["repo"],
            "title": task["problem_statement"].splitlines()[0],
            "exp001_resolved": pair["budget_fit_resolved"] == "True",
            "v19_resolved": pair["v19_resolved"] == "True",
            "empty_control_passed": pair["empty_control_passed"] == "True",
        }
        entry["group"] = (
            "both"
            if entry["exp001_resolved"] and entry["v19_resolved"]
            else "v19_only"
            if entry["v19_resolved"]
            else "exp001_only"
            if entry["exp001_resolved"]
            else "neither"
        )
        f = dict(entry)
        for name, directory in SOURCES.items():
            row = all_results[name][task_id]
            trace_path = directory / f"tasks/{key}/agent/attempt_001/traces/trace_{task_id}.json"
            trace = trace_stats(trace_path, row["timing"]["agent_seconds"])
            entry[name] = {
                "timing": row["timing"],
                "error": row.get("error_message"),
                "outcome": row["outcome"],
                "tool_calls": row["tool_calls"],
                "llm_calls": row["total_llm_calls"],
                "trace": trace,
                "patch_files": re.findall(r"^diff --git a/(.*?) b/", row["agent_patch"], re.M),
                "patch_empty": not row["agent_patch"].strip(),
            }
            for field in (
                "agent_seconds",
                "sandbox_setup_seconds",
                "generation_pipeline_seconds",
                "verification_seconds",
            ):
                f[f"{name}_{field}"] = row["timing"][field]
            for field in (
                "observed_tool_seconds",
                "other_agent_seconds",
                "trace_tool_calls",
                "analysis_author_observed",
            ):
                f[f"{name}_{field}"] = trace[field]
            f[f"{name}_llm_calls"] = row["total_llm_calls"]
            f[f"{name}_outcome"] = row["outcome"]
        f["agent_seconds_delta"] = f["v19_agent_seconds"] - f["exp001_agent_seconds"]
        details.append(entry)
        flat.append(f)
    summary = {
        "scope": (
            "129 saved public development tasks; same rescoring, unequal generation conditions"
        ),
        "timing_definition": (
            "Tool time: union of matched call/observation elapsed intervals clipped to agent "
            "session. Residual includes model generation, orchestration, waiting, and "
            "unmatched/cancelled work; not pure model time."
        ),
        "inputs": {str(p.relative_to(ROOT)): sha(p) for p in files},
        "counts": dict(Counter(d["group"] for d in details)),
        "runs": {},
        "by_repo": {},
        "by_group": {},
    }
    for name in SOURCES:
        run = {
            "time_sums": {},
            "tool_counts": Counter(),
            "author_calls": Counter(),
            "tool_seconds_by_name": Counter(),
            "operations": Counter(),
            "llm_calls": 0,
            "analysis_tasks": 0,
            "outcomes": Counter(),
            "session_timeout_reported": 0,
        }
        for d in details:
            item = d[name]
            for field in (
                "agent_seconds",
                "sandbox_setup_seconds",
                "generation_pipeline_seconds",
                "verification_seconds",
                "task_total_seconds",
            ):
                run["time_sums"][field] = run["time_sums"].get(field, 0) + item["timing"][field]
            for field in ("observed_tool_seconds", "other_agent_seconds"):
                run["time_sums"][field] = run["time_sums"].get(field, 0) + item["trace"][field]
            run["tool_counts"].update(item["trace"]["tools"])
            run["author_calls"].update(item["trace"]["authors"])
            run["tool_seconds_by_name"].update(item["trace"]["tool_seconds_by_name"])
            run["operations"].update(item["trace"]["operations"])
            run["llm_calls"] += item["llm_calls"]
            run["analysis_tasks"] += item["trace"]["analysis_author_observed"]
            run["outcomes"][item["outcome"]] += 1
            run["session_timeout_reported"] += "session timeout" in (item["error"] or "").lower()
        summary["runs"][name] = run
    for field, dest in [("repo", "by_repo"), ("group", "by_group")]:
        for value in sorted({d[field] for d in details}):
            ds = [d for d in details if d[field] == value]
            summary[dest][value] = {
                "n": len(ds),
                "exp001_resolved": sum(d["exp001_resolved"] for d in ds),
                "v19_resolved": sum(d["v19_resolved"] for d in ds),
                "exp001_agent_seconds": sum(d["exp001"]["timing"]["agent_seconds"] for d in ds),
                "v19_agent_seconds": sum(d["v19"]["timing"]["agent_seconds"] for d in ds),
            }
    summary["v19_analysis_usage"] = {}
    for used in (False, True):
        ds = [d for d in details if d["v19"]["trace"]["analysis_author_observed"] == used]
        summary["v19_analysis_usage"][str(used)] = {
            "tasks": len(ds),
            "resolved": sum(d["v19_resolved"] for d in ds),
            "empty_patch": sum(d["v19"]["patch_empty"] for d in ds),
            "timeout": sum(d["v19"]["outcome"] == "timeout" for d in ds),
            "agent_seconds": sum(d["v19"]["timing"]["agent_seconds"] for d in ds),
            "coder_after_analyzer": sum(
                bool(d["v19"]["trace"]["coder_event_after_analyzer"]) for d in ds
            ),
            "analyzer_exceeds_prompt_10_calls": sum(
                d["v19"]["trace"]["authors"].get("code_analyzer", 0) > 10 for d in ds
            ),
            "max_analyzer_tool_calls": max(
                (d["v19"]["trace"]["authors"].get("code_analyzer", 0) for d in ds), default=0
            ),
        }
    for name in SOURCES:
        gaps = Counter()
        for d in details:
            gaps.update(d[name]["trace"]["inter_event_wait_seconds_by_next_author"])
        summary["runs"][name]["inter_event_wait_seconds_by_next_author"] = gaps
        summary["runs"][name]["unobserved_tail_seconds"] = sum(
            d[name]["trace"]["unobserved_tail_seconds"] for d in details
        )
    for name, value in [("summary.json", summary), ("task_details.json", details)]:
        (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    with (OUT / "paired_timings.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("DISCORDANT CASES")
    for d in details:
        if d["group"] in ("v19_only", "exp001_only"):
            print(
                json.dumps(
                    {k: d[k] for k in ("instance_id", "title", "group")}
                    | {
                        name: {
                            "seconds": round(d[name]["timing"]["agent_seconds"], 1),
                            "llm": d[name]["llm_calls"],
                            "analysis": d[name]["trace"]["analysis_author_observed"],
                            "error": d[name]["error"],
                            "patch_files": d[name]["patch_files"],
                        }
                        for name in SOURCES
                    },
                    ensure_ascii=False,
                )
            )


if __name__ == "__main__":
    main()
