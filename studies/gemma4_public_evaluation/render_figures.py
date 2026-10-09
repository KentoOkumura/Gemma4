"""Render the public-evaluation guide figures from archived source tables.

Run from the repository root:
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache MPLCONFIGDIR=/tmp/gemma4-mpl \
uv run --with matplotlib python studies/gemma4_public_evaluation/render_figures.py

An optional --font argument accepts a local Japanese font. SVG embeds glyph paths.
This reads notebook JSON and discussion text without executing notebook code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = ROOT / "docs/images/gemma4-public-evaluation"
DISCUSSIONS = ROOT / "docs/discussions/gemma-4-developer-agent"
NOTEBOOKS = ROOT / "docs/notebooks/gemma-4-developer-agent"
INK = "#172b44"
MUTED = "#53647a"
BLUE = "#2369aa"
TEAL = "#147c78"
AMBER = "#a26816"
BG = "#f7f9fc"
JP: FontProperties


class Tables(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self.table: list[list[str]] | None = None
        self.row: list[str] = []
        self.cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in {"td", "th"} and self.table is not None:
            self.cell = []

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.table is not None:
            self.table.append(self.row)
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = None


def archive(topic: int) -> Path:
    matches = list(DISCUSSIONS.glob(f"*-{topic}-*.md"))
    if len(matches) != 1:
        raise ValueError(f"Expected one archive for topic {topic}, got {matches}")
    return matches[0]


def parsed(path: Path) -> list[list[list[str]]]:
    parser = Tables()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser.tables


def evidence() -> dict:
    ayush = archive(746250)
    yiyu = archive(747696)
    followup = next(t for t in parsed(ayush) if any(r and r[0] == "E34" for r in t))
    by_run = {r[0]: r for r in followup[1:]}
    repeated = [int(by_run[k][2]) for k in ["E30", "E34"]]
    full = next(t for t in parsed(yiyu) if t[0][0:3] == [
        "Version", "Minutes/Task", "Tool-Call Cap"
    ])
    row = next(r for r in full if r[0] == "v19")
    totals = re.search(r"15m:\s*(\d+)/(\d+),\s*(\d+)/(\d+)", row[4])
    subsets = re.search(r"15m:\s*(\d+)/(\d+),\s*(\d+)/(\d+)", row[5])
    if not totals or not subsets:
        raise ValueError("Cannot identify the two 15-minute v19 runs")
    if int(totals[2]) != 129 or int(totals[4]) != 129:
        raise ValueError("v19 denominator changed")
    if int(subsets[2]) != 31 or int(subsets[4]) != 31:
        raise ValueError("v19 subset denominator changed")
    paths = [
        ayush, archive(747168), yiyu,
        NOTEBOOKS / "ryanholbrook__getting-started-gemma-4-developer-agent"
        / "getting-started-gemma-4-developer-agent.ipynb",
        NOTEBOOKS / "verracodeguacas__gemma-4-agent-budget-fit-single-agent"
        / "gemma-4-agent-budget-fit-single-agent.ipynb",
        NOTEBOOKS / "yiyu0716__g4-v19-complete-harness-source"
        / "g4-v19-complete-harness-source.ipynb",
        ROOT / "docs/03_validation.md",
        ROOT / "docs/official/evaluation.md",
    ]
    return {
        "as_of": "2026-10-09",
        "description": "Published observations; no agent runs were performed for this guide.",
        "sources": [{
            "path": str(p.relative_to(ROOT)),
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        } for p in paths],
        "repeated_runs": [
            {"author": "Ayush Thakur", "topic": 746250,
             "labels": ["E30", "E34（同じ設定）"], "resolved": repeated,
             "denominator": 129, "minutes_per_task": 15},
            {"author": "yiyu0716", "topic": 747696,
             "labels": ["v19 1回目", "v19 2回目"],
             "resolved": [int(totals[1]), int(totals[3])],
             "denominator": 129, "minutes_per_task": 15,
             "subset_resolved": [int(subsets[1]), int(subsets[3])],
             "subset_denominator": 31},
        ],
        "sets": {"public": 129, "official_example": 2,
                 "ruijie_scorable": 124, "ruijie_excluded": 5,
                 "yiyu_first_phase": 31, "yiyu_remaining_phase": 98,
                 "hidden_approximate": 120},
    }


def canvas(height: int, title: str, subtitle: str):
    fig, ax = plt.subplots(figsize=(14, height / 100), dpi=140)
    fig.patch.set_facecolor(BG)
    ax.set_xlim(0, 1400)
    ax.set_ylim(height, 0)
    ax.axis("off")
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    label(ax, 55, 55, title, size=22, weight="bold")
    label(ax, 55, 91, subtitle, size=11, color=MUTED)
    return fig, ax


def label(ax, x, y, value, size=13, color=INK, weight="normal", ha="left"):
    return ax.text(x, y, value, fontproperties=JP, fontsize=size,
                   color=color, weight=weight, ha=ha, va="center", linespacing=1.6)


def box(ax, x, y, w, h, title, body, fill="#ffffff", accent=BLUE):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=14",
                              linewidth=1.2, edgecolor="#d2dce9", facecolor=fill))
    ax.plot([x + 21, x + 21], [y + 22, y + h - 22], color=accent, linewidth=3)
    label(ax, x + 40, y + 38, title, size=14, weight="bold", color=accent)
    ax.text(x + 40, y + 70, body, fontproperties=JP, fontsize=11.5,
            color=INK, va="top", linespacing=1.6)


def arrow(ax, start, end):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=18,
                                linewidth=1.7, color=MUTED))


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ["png", "svg"]:
        fig.savefig(OUT / f"{name}.{ext}", dpi=140,
                    metadata={"Creator": "Gemma 4 public evaluation guide"}
                    if ext == "svg" else None)
        if ext == "svg":
            path = OUT / f"{name}.{ext}"
            path.write_text(
                "\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n",
                encoding="utf-8",
            )
    plt.close(fig)


def flow():
    fig, ax = canvas(820, "パッチを作る処理と、正しさを判定する処理",
                     "ZIP作成、エージェント実行、採点の各段階で確認できることが異なる")
    box(ax, 55, 135, 1290, 130, "1  エージェント設定をZIPへ保存",
        "agent.yaml、プロンプト、生成設定、任意のskillやadapter\n"
        "Budget-Fitとv19全ソースNotebookは、この段階までを実行する。")
    arrow(ax, (700, 270), (700, 307))
    box(ax, 55, 315, 360, 155, "課題の入力",
        "問題文・ヒント\n修正前のリポジトリ\n正解パッチは入力しない", accent=TEAL)
    box(ax, 480, 315, 435, 155, "2  エージェントがパッチを生成",
        "コード探索 → 編集 → 対象を絞った確認\n"
        "指定Gemmaがツールを呼び出す\n公式の2課題例はここも実行する")
    box(ax, 980, 315, 365, 155, "生成された差分",
        "git diffに相当する修正内容\n空パッチや時間切れも\n評価結果へ残す", accent=TEAL)
    arrow(ax, (420, 395), (474, 395))
    arrow(ax, (920, 395), (974, 395))
    arrow(ax, (1160, 477), (1160, 525))
    box(ax, 55, 530, 1290, 150, "3  評価器が採点用テストで判定",
        "別の修正前リポジトリへ生成パッチと採点用test_patchを適用し、テストを実行\n"
        "課題ごとの成功・失敗を記録 → 解決数を評価対象課題数で割る", accent=TEAL)
    label(ax, 55, 728, "環境確認：正解パッチで成功し、空パッチで失敗するかを検証側で調べる。",
          size=12, color=AMBER)
    label(ax, 55, 770, "公式12時間：sandbox準備とパッチ生成を含む。評価器のパッチ検証は含まない。",
          size=11, color=MUTED)
    save(fig, "evaluation-flow")


def sets(data):
    fig, ax = canvas(980, "評価対象の決め方と、分母の読み方",
                     "同じ公開129課題を出発点にしても、実行範囲と集計方法は資料によって異なる")
    box(ax, 55, 130, 1290, 108, "公開の開発課題 129件",
        "FastAPI 67件 / Rich 48件 / Requests 13件 / HTTPX 1件", accent=BLUE)
    box(ax, 55, 268, 630, 132, "公式 Getting Started",
        "先頭2件でモデル・ツール・評価器を動作確認\n129件すべての性能評価ではない。", accent=BLUE)
    box(ax, 715, 268, 630, 132, "Ayush と このリポジトリ",
        "129件を分母に固定\nエラー・時間切れ・未完了も含める。", accent=TEAL)
    box(ax, 55, 432, 1290, 155, "Ruijie：環境を修復できた課題を比較",
        "124件：正解パッチで成功、空パッチで失敗を確認  /  残り5件は対象外\n"
        "一部の報告結果は123件が分母。129件での主集計とは意味が異なる。", accent=AMBER)
    box(ax, 55, 619, 1290, 142, "yiyu0716 v19：ひとつの129件実行の内訳",
        "31件の段階 ＋ 残り98件の段階 ＝ 129件\n"
        "31件の結果を129件とは別の追加評価として数えない。", accent=TEAL)
    box(ax, 55, 801, 1290, 108, "公式採点：別の非公開リポジトリ由来の約120課題",
        "Public / Privateの両方を実行。公開129課題での解決率と直接比較しない。",
        fill="#edf3fb", accent=BLUE)
    label(ax, 55, 950, "集合の関係を示す説明図。124件と31件の相互の重なりは指定していない。",
          size=10.5, color=MUTED)
    save(fig, "evaluation-sets")


def repeats(data):
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.3), dpi=140)
    fig.patch.set_facecolor(BG)
    fig.suptitle("同じ設定でも、解決数は再実行で変わる", fontproperties=JP,
                 fontsize=23, color=INK, x=0.06, ha="left", y=0.95)
    fig.subplots_adjust(left=0.07, right=0.95, bottom=0.22, top=0.74, wspace=0.29)
    for ax, pair, color in zip(axes, data["repeated_runs"], [BLUE, TEAL], strict=True):
        vals = pair["resolved"]
        ax.set_facecolor(BG)
        ax.bar([0, 1], vals, width=0.48, color=[color, "#a9bacb"])
        ax.set_ylim(0, 129)
        ax.set_yticks([0, 30, 60, 90, 129])
        ax.set_xticks([0, 1], pair["labels"], fontproperties=JP, fontsize=12)
        ax.tick_params(axis="both", length=0, labelcolor=MUTED)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#c5d1df")
        ax.grid(axis="y", color="#dce4ee", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_title(f'{pair["author"]}  /  各課題15分', fontproperties=JP,
                     fontsize=14, color=INK, pad=24)
        ax.set_ylabel("解決した課題数", fontproperties=JP, color=MUTED, fontsize=11)
        for i, value in enumerate(vals):
            ax.text(i, value + 4, f"{value} / 129", ha="center", fontproperties=JP,
                    fontsize=18, weight="bold", color=INK)
        change = abs(vals[1] - vals[0])
        ax.text(0.5, 113, f"この2回の差は{change}課題", ha="center",
                fontproperties=JP, fontsize=12, color=color)
    fig.text(0.06, 0.11, "パネル間は環境・構成が異なる。性能順位や信頼区間を示す図ではない。",
             fontproperties=JP, fontsize=11, color=MUTED)
    fig.text(0.06, 0.055,
             "出典：Discussion 746250（E30 / E34）、747696（v19・15分条件）。"
             "2026年10月9日の保存原文。",
             fontproperties=JP, fontsize=10, color=MUTED)
    save(fig, "repeated-runs")


def main():
    global JP
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    candidates = [args.font] if args.font else [
        Path("/mnt/c/Windows/Fonts/meiryo.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ]
    font = next((p for p in candidates if p and p.is_file()), None)
    if font is None:
        raise FileNotFoundError("Provide a Japanese font with --font")
    JP = FontProperties(fname=str(font))
    matplotlib.rcParams.update({"svg.fonttype": "path", "svg.hashsalt": "gemma4-guide"})
    data = evidence()
    (HERE / "evidence.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    flow()
    sets(data)
    repeats(data)
    print("Wrote 3 figures in PNG and SVG; evidence values parsed from archived tables.")


if __name__ == "__main__":
    main()
