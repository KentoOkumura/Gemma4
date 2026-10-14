"""Describe saved public-task timings without regenerating or rescoring patches."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from task_groups import analyze_groups, clean_svg

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp003_v19_reference_reproduction"
SOURCE = EXP / "artifacts/kaggle_v4/output/artifacts/task_results.json"
OUT = Path(__file__).resolve().parent
rows = json.loads(SOURCE.read_text())
assert len(rows) == len({row["instance_id"] for row in rows}) == 129
fields = [
    "agent_seconds",
    "sandbox_setup_seconds",
    "generation_pipeline_seconds",
    "verification_seconds",
    "task_total_seconds",
]
records = []
for row in rows:
    item = {key: row[key] for key in ("instance_id", "repo", "resolved", "outcome")}
    item.update({key: float(row["timing"][key]) for key in fields})
    assert all(np.isfinite(item[key]) and item[key] >= 0 for key in fields)
    item["session_timeout_reported"] = "session timeout" in (row.get("error_message") or "").lower()
    item["error_message"] = row.get("error_message") or ""
    records.append(item)


def stats(items, field):
    values = np.array([row[field] for row in items])
    quantiles = np.quantile(values, [0, 0.25, 0.5, 0.75, 0.9, 0.95, 1], method="linear")
    return {
        "n": len(values),
        "sum": float(values.sum()),
        "mean": float(values.mean()),
        **dict(
            zip(
                ["min", "p25", "median", "p75", "p90", "p95", "max"],
                map(float, quantiles),
                strict=True,
            )
        ),
    }


groups = {
    "all": records,
    "resolved": [row for row in records if row["resolved"]],
    "timeout_unresolved": [row for row in records if row["outcome"] == "timeout"],
    "other_unresolved": [
        row for row in records if not row["resolved"] and row["outcome"] != "timeout"
    ],
}
assert sum(len(group) for name, group in groups.items() if name != "all") == 129
bins_seconds = [0, 60, 120, 180, 240, 300, 360, 420, 480, float("inf")]
labels = [
    "0–1 min",
    "1–2 min",
    "2–3 min",
    "3–4 min",
    "4–5 min",
    "5–6 min",
    "6–7 min",
    "7–8 min",
    "8+ min",
]
counts = {
    name: np.histogram([r["agent_seconds"] for r in group], bins=bins_seconds)[0].tolist()
    for name, group in groups.items()
}
summary = {
    "source": str(SOURCE.relative_to(ROOT)),
    "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
    "scope": (
        "129 saved public development tasks; inference v1 plus v4 continuation; no new execution"
    ),
    "unit": "seconds",
    "quantile_method": "linear",
    "timings": {field: stats(records, field) for field in fields},
    "by_outcome": {name: stats(group, "agent_seconds") for name, group in groups.items()},
    "by_repo": {
        repo: stats([r for r in records if r["repo"] == repo], "agent_seconds")
        for repo in sorted({r["repo"] for r in records})
    },
    "outcomes": dict(Counter(row["outcome"] for row in records)),
    "session_timeout_reported": sum(row["session_timeout_reported"] for row in records),
    "resolved_with_session_timeout": [
        row["instance_id"] for row in records if row["resolved"] and row["session_timeout_reported"]
    ],
    "agent_at_cap_450s_within_one_second": sum(
        abs(row["agent_seconds"] - 450) <= 1 for row in records
    ),
    "histogram": {"labels": labels, "counts": counts},
    "cutoffs": [
        {
            "minutes": minute,
            "tasks_over": sum(row["agent_seconds"] > minute * 60 for row in records),
            "resolved_over": sum(
                row["resolved"] and row["agent_seconds"] > minute * 60 for row in records
            ),
        }
        for minute in (3, 4, 5, 6, 7)
    ],
}
metrics = json.loads((EXP / "metrics.json").read_text())
expected = metrics["evidence"]["common_rescoring"]["generation_timing_sums"]["v19"]
for key, value in expected.items():
    assert np.isclose(summary["timings"][key]["sum"], value, rtol=0, atol=1e-5), key
assert summary["outcomes"] == metrics["evidence"]["development_evaluation"]["summary"]["outcomes"]
summary["by_task_characteristics"] = analyze_groups(records, ROOT, OUT, stats)
with (OUT / "per_task_timings.csv").open("w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(sorted(records, key=lambda row: row["agent_seconds"], reverse=True))
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(summary, ensure_ascii=False, indent=2))

matplotlib.use("Agg")

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)
fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.7), layout="constrained")
colors = {"resolved": "#278479", "timeout_unresolved": "#d36a3f", "other_unresolved": "#9da8b5"}
names = {
    "resolved": "Resolved (48)",
    "timeout_unresolved": "Unresolved, timed out (57)",
    "other_unresolved": "Other unresolved (24)",
}
display_bins = [0, 60, 120, 180, 240, 300, 360, 420, 480]
x = np.arange(8)
bottom = np.zeros(8)
for name, color in colors.items():
    values = np.histogram([row["agent_seconds"] for row in groups[name]], bins=display_bins)[0]
    axes[0].bar(x, values, bottom=bottom, width=0.76, color=color, label=names[name])
    bottom += values
for xpos, count in zip(x, bottom, strict=True):
    axes[0].text(xpos, count + 1, str(int(count)), ha="center", fontsize=10)
assert int(bottom.sum()) == len(records), "Plot bounds must contain every task"
axes[0].set_xticks(x, ["0–1", "1–2", "2–3", "3–4", "4–5", "5–6", "6–7", "7–8*"], rotation=35)
axes[0].set_xlabel("Agent session duration (minutes)")
axes[0].set_ylabel("Number of tasks")
axes[0].set_ylim(0, max(bottom) * 1.2)
axes[0].set_title("Agent duration by outcome", loc="left", fontsize=12)
axes[0].legend(frameon=False, loc="upper left", fontsize=9)
axes[0].grid(axis="y", alpha=0.15)
axes[0].set_axisbelow(True)
for name in ("all", "resolved"):
    values = np.sort([row["agent_seconds"] / 60 for row in groups[name]])
    axes[1].step(
        np.r_[0, values],
        np.r_[0, np.arange(1, len(values) + 1) / len(values) * 100],
        where="post",
        color="#243b53" if name == "all" else colors[name],
        label="All tasks (129)" if name == "all" else "Resolved tasks (48)",
    )
axes[1].axvline(6, color="#777777", linestyle="--", linewidth=1)
axes[1].axvline(7.5, color="#d36a3f", linestyle=":", linewidth=1)
axes[1].set(
    xlabel="Agent session duration (minutes)",
    ylabel="Tasks finished (%)",
    xlim=(0, 8),
    ylim=(0, 105),
)
axes[1].set_title("Cumulative distribution", loc="left", fontsize=12)
axes[1].legend(frameon=False, loc="upper left", fontsize=9)
axes[1].grid(alpha=0.15)
fig.suptitle("exp003 v19 · 129 public tasks · saved first attempts", fontsize=16, x=0.02, ha="left")
fig.supxlabel(
    "* All 63 tasks in the 7–8 min bin ended at 450 ±1 seconds. "
    "Outcomes use generation-time verification.",
    fontsize=9,
)
image_dir = ROOT / "docs/images"
image_dir.mkdir(exist_ok=True)
fig.savefig(
    image_dir / "exp003_public_runtime_distribution_20261014.png", dpi=180, facecolor="white"
)
fig.savefig(OUT / "runtime_distribution.svg", facecolor="white")
clean_svg(OUT / "runtime_distribution.svg")
plt.close(fig)

metrics["evidence"]["public_task_runtime_distribution"] = {
    **summary,
    "analysis_script": str(Path(__file__).resolve().relative_to(ROOT)),
    "per_task_csv": str((OUT / "per_task_timings.csv").relative_to(ROOT)),
    "figure": "docs/images/exp003_public_runtime_distribution_20261014.png",
    "report": "docs/surveys/gemma4-public-eda-exp001-errors_20261010.md",
}
(EXP / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
