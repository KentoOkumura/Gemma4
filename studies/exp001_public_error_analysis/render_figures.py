"""Render descriptive rates with denominators; no inferential performance claims."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties, fontManager

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "docs/images/exp001-public-error-analysis"
summary = json.loads((HERE / "summary.json").read_text())
cases = json.loads((HERE / "cases.json").read_text())
font = next(
    path
    for path in (
        Path("/mnt/c/Windows/Fonts/meiryo.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    )
    if path.exists()
)
fontManager.addfont(str(font))
plt.rcParams.update(
    {
        "font.family": FontProperties(fname=str(font)).get_name(),
        "font.size": 11,
        "svg.fonttype": "path",
        "svg.hashsalt": "exp001-public-eda",
    }
)
fig, axes = plt.subplots(2, 2, figsize=(14, 10))
fig.subplots_adjust(left=0.09, right=0.95, top=0.85, bottom=0.15, wspace=0.35, hspace=0.50)
blue, green, gray = "#2563a6", "#199580", "#d9e0e7"
ax = axes[0, 0]
names = ["fastapi/fastapi", "Textualize/rich", "psf/requests", "encode/httpx"]
y = np.arange(len(names))
old = [sum(c["resolved_original"] for c in cases if c["repo"] == n) for n in names]
gain = [
    sum(c["resolved"] and not c["resolved_original"] for c in cases if c["repo"] == n)
    for n in names
]
fail = [sum(not c["resolved"] for c in cases if c["repo"] == n) for n in names]
ax.barh(y, old, color=blue, label="元の環境で合格")
ax.barh(y, gain, left=old, color=green, label="環境修正後に合格")
ax.barh(y, fail, left=np.array(old) + gain, color=gray, label="再採点でも不合格")
ax.set_yticks(y, [n.split("/")[-1] for n in names])
for i, (a, b, c) in enumerate(zip(old, gain, fail, strict=True)):
    ax.text(a + b + c + 1, i, f"{a + b}/{a + b + c}", va="center", fontsize=10)
ax.set_xlim(0, 80)
ax.invert_yaxis()
ax.set_title("リポジトリ別の合格数", loc="left", pad=14, weight="bold")
ax.set_xlabel("課題数")
ax.legend(loc="lower right", fontsize=9, frameon=False)


def rates(ax, key, order, labels, title):
    rows = {r["group"]: r for r in summary[key]}
    values = [rows[name] for name in order]
    ax.barh(
        np.arange(len(values)),
        [v["resolution_rate"] * 100 for v in values],
        color=blue,
        height=0.62,
    )
    ax.set_yticks(np.arange(len(values)), labels)
    for i, value in enumerate(values):
        ax.text(
            value["resolution_rate"] * 100 + 1.5,
            i,
            f"{value['resolved']}/{value['n']}  ({value['resolution_rate']:.1%})",
            va="center",
            fontsize=10,
        )
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.invert_yaxis()
    ax.set_xlabel("合格率 (%)")
    ax.set_title(title, loc="left", pad=14, weight="bold")


rates(
    axes[0, 1],
    "by_gold_lines",
    ["<=20", "21-100", "101-500", ">500"],
    ["20行以下", "21–100行", "101–500行", "500行超"],
    "参照修正の追加・削除行数",
)
rates(
    axes[1, 0],
    "by_problem_length",
    ["<=200", "201-500", "501-1500", ">1500"],
    ["200文字以下", "201–500文字", "501–1500文字", "1500文字超"],
    "問題文の文字数",
)
ax = axes[1, 1]
categories = [
    "空パッチ",
    "参照修正の対象ファイルを\nいずれも変更せず",
    "対象ファイルの一部を変更",
    "対象ファイルをすべて変更",
]
counts = [9, 18, 23, 25]
observed = {r["group"]: r["failed"] for r in summary["by_overlap"]}
assert counts == [observed[k] for k in ("empty", "zero", "partial", "all")]
ax.barh(np.arange(4), counts, color="#bc6244", height=0.62)
ax.set_yticks(np.arange(4), categories, fontsize=9)
ax.invert_yaxis()
ax.set_xlim(0, 35)
ax.set_xlabel("不合格75件の内訳")
for i, count in enumerate(counts):
    ax.text(count + 0.6, i, f"{count}件", va="center")
ax.set_title(
    "失敗は修正箇所の特定だけでは解消しない", loc="left", pad=14, weight="bold", fontsize=11
)
for ax in axes.flat:
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x", alpha=0.16)
    ax.set_axisbelow(True)
fig.text(0.07, 0.94, "exp001 公開129課題の成功と失敗", fontsize=23, weight="bold", color="#17344c")
fig.text(
    0.07,
    0.892,
    "同じ生成パッチを修正済み環境で再採点：54件合格 / 75件不合格",
    fontsize=14,
    color="#52667a",
)
fig.text(
    0.07,
    0.075,
    "空パッチでも通る2件を除くと52/127件。101行以上の唯一の合格は、その空パッチ合格課題。",
    fontsize=10,
)
fig.text(
    0.07,
    0.043,
    "公開開発評価でありLBではない。参照修正は分析時だけ使用。ファイル一致は正しさの必要条件ではない。",
    fontsize=10,
)
OUT.mkdir(parents=True, exist_ok=True)
for extension in ("png", "svg"):
    path = OUT / f"success-failure-overview.{extension}"
    fig.savefig(path, dpi=170, metadata={"Date": None} if extension == "svg" else None)
    if extension == "svg":
        path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
plt.close(fig)
print(OUT)
