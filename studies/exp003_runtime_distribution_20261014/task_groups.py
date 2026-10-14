"""Join existing task descriptors and reviewed statement annotations to v19 timings."""

import csv
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties, fontManager

TYPE_LABELS = {
    "bug_fix": "不具合修正",
    "feature": "機能追加",
    "refactor": "リファクタリング",
    "maintenance": "保守",
    "documentation": "ドキュメント",
    "performance": "性能改善",
    "unknown": "判定保留",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_svg(path):
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")


def csv_by_id(path, delimiter=","):
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=delimiter))
    result = {row["instance_id"]: row for row in rows}
    assert len(result) == len(rows) == 129, path
    return result


def boolean(value):
    assert value in {"True", "False"}, value
    return value == "True"


def bucket(value, limits, labels):
    return labels[next((i for i, limit in enumerate(limits) if value <= limit), len(limits))]


def analyze_groups(records, root, output, stats):
    eda = root / "studies/exp001_public_error_analysis"
    paths = {
        "tasks": root / "data/raw/tasks.jsonl",
        "existing_task_features": eda / "task_features.csv",
        "existing_statement_features": eda / "trace_diagnostics.csv",
        "existing_eda_summary": eda / "summary.json",
        "content_annotations": output / "task_type_annotations.tsv",
    }
    previous = json.loads(paths["existing_eda_summary"].read_text())
    assert sha(paths["tasks"]) == previous["source_sha256"]["data/raw/tasks.jsonl"]
    tasks = [json.loads(line) for line in paths["tasks"].read_text().splitlines()]
    raw = {row["instance_id"]: row for row in tasks}
    assert len(raw) == len(tasks) == 129
    features = csv_by_id(paths["existing_task_features"])
    statements = csv_by_id(paths["existing_statement_features"])
    annotations = csv_by_id(paths["content_annotations"], delimiter="\t")
    ids = {row["instance_id"] for row in records}
    assert ids == set(raw) == set(features) == set(statements) == set(annotations)
    patch_labels = ["20行以下", "21〜100行", "101〜500行", "500行超"]
    text_labels = ["200文字以下", "201〜500文字", "501〜1500文字", "1500文字超"]
    for row in records:
        key = row["instance_id"]
        f, s, a, task = features[key], statements[key], annotations[key], raw[key]
        assert row["repo"] == f["repo"] == s["repo"] == task["repo"]
        assert int(f["problem_chars"]) == len(task["problem_statement"])
        assert f["title"] == task["problem_statement"].splitlines()[0]
        assert a["task_type"] in TYPE_LABELS and a["reason"].strip()
        row.update(
            {
                "title": f["title"],
                "problem_chars": int(f["problem_chars"]),
                "gold_changed_lines": int(f["gold_changed_lines"]),
                "gold_source_files": int(f["gold_source_files"]),
                "title_and_references_only": boolean(s["title_and_references_only"]),
                "code_fence_in_problem": boolean(s["code_fence_in_problem"]),
                "task_type": a["task_type"],
                "task_type_label": TYPE_LABELS[a["task_type"]],
                "task_type_ambiguous": boolean(a["ambiguous"]),
                "task_type_reason": a["reason"],
                "problem_statement_sha256": hashlib.sha256(
                    task["problem_statement"].encode()
                ).hexdigest(),
            }
        )
        row["gold_lines_bucket"] = bucket(row["gold_changed_lines"], [20, 100, 500], patch_labels)
        row["source_files_bucket"] = (
            "1ファイル" if row["gold_source_files"] == 1 else "2ファイル以上"
        )
        assert row["gold_source_files"] >= 1
        row["problem_length_bucket"] = bucket(row["problem_chars"], [200, 500, 1500], text_labels)
        row["statement_form"] = (
            "表題・参照先のみ" if row["title_and_references_only"] else "説明本文あり"
        )
        row["code_example"] = (
            "コードブロックあり" if row["code_fence_in_problem"] else "コードブロックなし"
        )
    assert sum(row["title_and_references_only"] for row in records) == 19
    assert sum(row["code_fence_in_problem"] for row in records) == 18
    total = sum(row["agent_seconds"] for row in records)

    def group_summary(axis, label, items):
        count = len(items)
        cap = sum(abs(row["agent_seconds"] - 450) <= 1 for row in items)
        timeout = sum(row["outcome"] == "timeout" for row in items)
        return {
            "axis": axis,
            "group": label,
            "n": count,
            "resolved": sum(row["resolved"] for row in items),
            "at_cap": cap,
            "at_cap_rate": cap / count,
            "timeout_unresolved": timeout,
            "timeout_unresolved_rate": timeout / count,
            "over_6_minutes": sum(row["agent_seconds"] > 360 for row in items),
            "resolved_over_6_minutes": sum(
                row["resolved"] and row["agent_seconds"] > 360 for row in items
            ),
            "ambiguous_annotations": sum(row["task_type_ambiguous"] for row in items),
            "agent_time_share": sum(row["agent_seconds"] for row in items) / total,
            "agent": stats(items, "agent_seconds"),
            "generation_pipeline": stats(items, "generation_pipeline_seconds"),
            "task_total": stats(items, "task_total_seconds"),
            "histogram_counts_1min": np.histogram(
                [row["agent_seconds"] for row in items], bins=np.arange(0, 481, 60)
            )[0].tolist(),
        }

    axes = {
        "task_type_label": list(TYPE_LABELS.values()),
        "repo": ["fastapi/fastapi", "Textualize/rich", "psf/requests", "encode/httpx"],
        "gold_lines_bucket": patch_labels,
        "source_files_bucket": ["1ファイル", "2ファイル以上"],
        "problem_length_bucket": text_labels,
        "statement_form": ["表題・参照先のみ", "説明本文あり"],
        "code_example": ["コードブロックあり", "コードブロックなし"],
    }
    tables = {}
    for axis, labels in axes.items():
        tables[axis] = [
            group_summary(axis, label, [row for row in records if row[axis] == label])
            for label in labels
            if any(row[axis] == label for row in records)
        ]
        assert sum(row["n"] for row in tables[axis]) == 129
        assert sum(row["resolved"] for row in tables[axis]) == 48
        assert sum(row["at_cap"] for row in tables[axis]) == 63
        assert sum(row["timeout_unresolved"] for row in tables[axis]) == 57
        assert np.isclose(
            sum(row["agent"]["sum"] for row in tables[axis]), total, rtol=0, atol=1e-5
        )
        for row in tables[axis]:
            assert sum(row["histogram_counts_1min"]) == row["n"]
    sensitivity = [
        group_summary(
            "task_type_unambiguous",
            label,
            [
                row
                for row in records
                if row["task_type_label"] == label and not row["task_type_ambiguous"]
            ],
        )
        for label in axes["task_type_label"]
        if any(
            row["task_type_label"] == label and not row["task_type_ambiguous"] for row in records
        )
    ]
    cross = []
    for repo in axes["repo"]:
        for kind in axes["task_type_label"]:
            selected = [
                row for row in records if row["repo"] == repo and row["task_type_label"] == kind
            ]
            if selected:
                cross.append({"repo": repo, **group_summary("task_type_by_repo", kind, selected)})
    evidence = {
        "source_sha256": {str(path.relative_to(root)): sha(path) for path in paths.values()},
        "coverage": {"expected": 129, "joined": len(records), "missing": 0, "duplicate_ids": 0},
        "classification_method": (
            "Reviewed task statement titles and bodies; "
            "author labels preferred for mixed feature/fix descriptions; "
            "no runtime/outcome inputs; ambiguous cases flagged; "
            "no external issue content inferred."
        ),
        "classification_labels": TYPE_LABELS,
        "ambiguous_ids": [row["instance_id"] for row in records if row["task_type_ambiguous"]],
        "tables": tables,
        "excluding_ambiguous_content_labels": sensitivity,
        "content_by_repo": cross,
        "posthoc_only_fields": ["gold_changed_lines", "gold_source_files"],
    }
    (output / "group_summary.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n"
    )
    flat = []
    for group_rows in tables.values():
        for row in group_rows:
            item = {key: value for key, value in row.items() if not isinstance(value, (dict, list))}
            for timing in ("agent", "generation_pipeline", "task_total"):
                item.update(
                    {timing + "_" + key: value for key, value in row[timing].items() if key != "n"}
                )
            item.update(
                {
                    f"agent_{i}_{i + 1}_min": count
                    for i, count in enumerate(row["histogram_counts_1min"])
                }
            )
            flat.append(item)
    with (output / "group_summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(flat[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(flat)
    render(records, axes, root, output)
    return evidence


def render(records, dimensions, root, output):
    font = next(
        (
            path
            for path in (
                Path("/mnt/c/Windows/Fonts/meiryo.ttc"),
                Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
            )
            if path.exists()
        ),
        None,
    )
    if font is None:
        raise RuntimeError("Japanese font not found")
    fontManager.addfont(str(font))
    plt.rcParams.update(
        {
            "font.family": FontProperties(fname=str(font)).get_name(),
            "font.size": 10,
            "svg.fonttype": "path",
            "svg.hashsalt": "exp003-runtime-groups",
        }
    )

    def panel(ax, dimension, title):
        labels = dimensions[dimension]
        groups = [[row for row in records if row[dimension] == label] for label in labels]
        labels = [label for label, group in zip(labels, groups, strict=True) if group]
        groups = [group for group in groups if group]
        values = [[row["agent_seconds"] / 60 for row in group] for group in groups]
        labels = [f"{label}  (n={len(group)})" for label, group in zip(labels, groups, strict=True)]
        ax.boxplot(
            values,
            orientation="horizontal",
            tick_labels=labels,
            whis=(0, 100),
            widths=0.5,
            showfliers=False,
            patch_artist=True,
            boxprops={"facecolor": "#d8e5ee", "edgecolor": "#6c8498"},
            medianprops={"color": "#17344c", "linewidth": 2},
        )
        for i, group in enumerate(groups, 1):
            jitter = (
                np.array(
                    [
                        int(hashlib.sha256(row["instance_id"].encode()).hexdigest()[:8], 16)
                        / (16**8 - 1)
                        - 0.5
                        for row in group
                    ]
                )
                * 0.36
            )
            ax.scatter(
                [row["agent_seconds"] / 60 for row in group],
                i + jitter,
                s=13,
                color="#237f87",
                alpha=0.6,
                zorder=3,
                linewidth=0,
            )
        ax.axvline(7.5, color="#c36a46", linestyle="--", linewidth=1)
        ax.set_xlim(0, 8)
        ax.set_xticks(range(9))
        ax.set_xlabel("agent実行時間（分）")
        ax.set_title(title, loc="left", pad=12, weight="bold")
        ax.invert_yaxis()
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", alpha=0.16)
        ax.set_axisbelow(True)

    dest = root / "docs/images"
    fig, ax = plt.subplots(figsize=(11, 5.5), layout="constrained")
    panel(ax, "task_type_label", "内容別の実行時間：exp003 v19・公開129課題")
    fig.supxlabel(
        "点＝各課題、箱＝25〜75%点、線＝中央値、ひげ＝最小〜最大。破線＝7.5分。\n内容分類は問題文に基づく分析用注釈。少数の種類と曖昧な分類は本文を参照。",
        fontsize=9,
    )
    fig.savefig(dest / "exp003_runtime_by_task_type_20261014.png", dpi=170, facecolor="white")
    fig.savefig(output / "runtime_by_task_type.svg", metadata={"Date": None})
    clean_svg(output / "runtime_by_task_type.svg")
    plt.close(fig)
    fig, panels = plt.subplots(3, 2, figsize=(15, 13), layout="constrained")
    titles = [
        ("repo", "リポジトリ別"),
        ("gold_lines_bucket", "参照修正の追加・削除行数別（事後分析）"),
        ("source_files_bucket", "参照修正の本体ファイル数別（事後分析）"),
        ("problem_length_bucket", "問題文の文字数別"),
        ("statement_form", "問題文の記述形式別"),
        ("code_example", "問題文のコードブロック有無別"),
    ]
    for ax, (dimension, title) in zip(panels.flat, titles, strict=True):
        panel(ax, dimension, title)
    fig.suptitle("既存EDAの分類別の実行時間：exp003 v19・公開129課題", fontsize=18)
    fig.supxlabel(
        "点＝各課題、箱＝25〜75%点、線＝中央値、ひげ＝最小〜最大。破線＝7.5分。\n各パネルは同じ129課題の別集計。参照修正の情報は推論入力に使用しない。",
        fontsize=10,
    )
    fig.savefig(dest / "exp003_runtime_by_eda_groups_20261014.png", dpi=160, facecolor="white")
    fig.savefig(output / "runtime_by_eda_groups.svg", metadata={"Date": None})
    clean_svg(output / "runtime_by_eda_groups.svg")
    plt.close(fig)
