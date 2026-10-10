"""Render measured data distributions and a real code-graph adjacency matrix.

PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache MPLCONFIGDIR=/tmp/gemma4-mpl \
uv run --with matplotlib python studies/gemma4_host_data/render_figures.py
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.font_manager import FontProperties, fontManager

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = ROOT / "docs/images/gemma4-host-data"
INK = "#153047"
MUTED = "#536879"
BLUE = "#2469a0"
TEAL = "#148575"
BG = "#f6f8fb"


def save(fig: plt.Figure, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for extension in ("png", "svg"):
        path = OUT / f"{name}.{extension}"
        fig.savefig(path, dpi=170, facecolor=BG)
        if extension == "svg":
            path.write_text(
                "\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n"
            )
    plt.close(fig)


def repo_counts(summary: dict) -> None:
    fig, ax = plt.subplots(figsize=(11, 5.3))
    fig.subplots_adjust(left=0.24, right=0.94, top=0.75, bottom=0.19)
    names = list(summary["repo_counts"])
    counts = list(summary["repo_counts"].values())
    y = np.arange(len(names))
    ax.barh(y, counts, color=[BLUE, TEAL, "#7192b3", "#a8bccc"], height=0.56)
    ax.set_yticks(y, names, fontsize=12)
    ax.invert_yaxis()
    ax.set_xlim(0, 82)
    ax.set_xticks([0, 20, 40, 60, 80])
    ax.set_xlabel("公開課題数", color=MUTED)
    for i, count in enumerate(counts):
        ax.text(count + 1.1, i, f"{count}件  /  {count / 129:.1%}", va="center", fontsize=12)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dce3eb", linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(0.06, 0.9, "公開129課題の約89%が FastAPI と Rich", fontsize=20, weight="bold")
    fig.text(
        0.06,
        0.82,
        "tasks.jsonl の全行を集計  ·  4リポジトリ  ·  課題IDの重複なし",
        color=MUTED,
        fontsize=11,
    )
    fig.text(
        0.06,
        0.055,
        "公開開発データの構成比。非公開テストのリポジトリ構成や難易度を表すものではない。",
        color=MUTED,
        fontsize=10,
    )
    save(fig, "public-task-composition")


def text_lengths(tasks: list[dict], summary: dict) -> None:
    fig, ax = plt.subplots(figsize=(11, 6.4))
    fig.subplots_adjust(left=0.21, right=0.92, top=0.75, bottom=0.22)
    fields = ["problem_statement", "patch", "test_patch"]
    colors = [BLUE, TEAL, "#aa763b"]
    rng = np.random.default_rng(42)
    for i, (field, color) in enumerate(zip(fields, colors, strict=True)):
        values = np.array([len(t[field]) for t in tasks])
        y = i + rng.uniform(-0.17, 0.17, len(values))
        ax.scatter(values, y, s=21, color=color, alpha=0.35, edgecolors="none")
        median = summary["character_counts"][field]["median"]
        ax.scatter([median], [i], s=125, color=color, marker="D", edgecolors="white", zorder=4)
        ax.text(
            median, i - 0.32, f"中央値 {median:,.0f}文字", ha="center", color=color, fontsize=11
        )
    ax.set_yticks(
        range(3),
        ["問題文\nproblem_statement", "参照解\npatch", "検証テスト\ntest_patch"],
        fontsize=12,
    )
    ax.set_ylim(2.5, -0.6)
    ax.set_xscale("log")
    ax.set_xlim(30, 500000)
    ax.set_xticks([100, 1000, 10000, 100000], ["100", "1,000", "10,000", "100,000"])
    ax.set_xlabel(
        "文字数（対数目盛）  ·  小さい点1つが1課題、菱形が中央値", color=MUTED, labelpad=12
    )
    ax.grid(axis="x", which="major", color="#dce3eb")
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(0.06, 0.91, "同じ1課題でも、読む量・直す量は大きく異なる", fontsize=19, weight="bold")
    fig.text(
        0.06,
        0.83,
        "公開129課題の文字列長  ·  トークン数や実行時間の測定ではない",
        fontsize=11,
        color=MUTED,
    )
    fig.text(
        0.06,
        0.09,
        "hints_text は129件すべて空。参照解の最長は308,489文字で、問題文の長さとは別に扱う。",
        fontsize=10.5,
        color=MUTED,
    )
    fig.text(
        0.06,
        0.04,
        "参照解・検証テストの長さはデータ理解用の集計であり、評価対象の推論入力には使用しない。",
        fontsize=10,
        color=MUTED,
    )
    save(fig, "text-lengths")


def graph_example(summary: dict) -> None:
    center = summary["query"]
    selected = [center] + sorted(
        {e["source"] if e["target"] == center else e["target"] for e in summary["adjacent_edges"]}
    )
    labels = [n.rsplit(".", 1)[-1] for n in selected]
    matrix = np.zeros((len(selected), len(selected)), dtype=int)
    for e in summary["induced_edges"]:
        matrix[selected.index(e["source"]), selected.index(e["target"])] += 1
    fig = plt.figure(figsize=(15, 8.3))
    ax = fig.add_axes((0.07, 0.35, 0.35, 0.41))
    ax.imshow(matrix, cmap=ListedColormap(["#e7edf3", TEAL]), vmin=0, vmax=1)
    ax.set_xticks(range(5), list("ABCDE"), fontsize=12)
    ax.set_yticks(range(5), list("ABCDE"), fontsize=12)
    ax.set_xlabel("target（辺の終点）", color=MUTED)
    ax.set_ylabel("source（辺の始点）", color=MUTED)
    ax.set_xticks(np.arange(-0.5, 5), minor=True)
    ax.set_yticks(np.arange(-0.5, 5), minor=True)
    ax.grid(which="minor", color=BG, linewidth=3)
    ax.tick_params(which="minor", bottom=False, left=False)
    for i in range(5):
        for j in range(5):
            ax.text(
                j,
                i,
                str(matrix[i, j]),
                ha="center",
                va="center",
                fontsize=13,
                color="white" if matrix[i, j] else "#8294a3",
            )
    ax.set_title("実グラフの隣接行列  /  5ノード・8辺", fontsize=13, pad=15)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for i, label in enumerate(labels):
        fig.text(0.075, 0.27 - 0.033 * i, f"{'ABCDE'[i]}   {label}", fontsize=10, color=INK)
    ax2 = fig.add_axes((0.83, 0.31, 0.12, 0.45))
    ranked = summary["nearest_8"][:6]
    for i, row in enumerate(ranked):
        score = row["cosine_similarity"]
        ax2.plot([0.996, score], [i, i], color="#cddae7", linewidth=2)
        ax2.scatter([score], [i], s=50, color=BLUE, zorder=3)
        ax2.text(score, i - 0.22, f"{score:.4f}", fontsize=10, ha="center", color=BLUE)
    short = []
    for row in ranked:
        parts = row["node"].split(".")
        short.append("\n".join(parts[-2:]))
    ax2.set_yticks(range(6), short, fontsize=10)
    ax2.set_ylim(5.6, -0.75)
    ax2.set_xlim(0.996, 1.0001)
    ax2.set_xticks([0.996, 0.998, 1.0], ["0.996", "0.998", "1.000"])
    ax2.set_xlabel("cosine similarity\n（表示範囲を拡大）", fontsize=10, color=MUTED)
    ax2.grid(axis="x", color="#dce3eb")
    for spine in ax2.spines.values():
        spine.set_visible(False)
    fig.text(0.51, 0.80, "同じ関数のベクトルに近い6ノード", fontsize=13)
    fig.text(
        0.045,
        0.93,
        "graphs はコードの関係、embeddings はベクトルの近さを表す",
        fontsize=20,
        weight="bold",
    )
    fig.text(
        0.045,
        0.875,
        "実データ: requests_7205  ·  対象関数: requests.utils.get_netrc_auth",
        fontsize=12,
        color=MUTED,
    )
    fig.text(
        0.51,
        0.16,
        "検索元自身は除外。関数・クラスの名前は末尾を表示。\n類似度の高さは修正箇所の正しさを保証しない。",
        fontsize=10.5,
        color=MUTED,
    )
    fig.text(
        0.045,
        0.035,
        "左はJSONに保存された calls の辺をそのまま集計。"
        "双方向に格納されており、実行時の呼び出し方向とは同一視しない。",
        fontsize=10.5,
        color=MUTED,
    )
    save(fig, "graph-and-embeddings")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    candidates = (
        [args.font]
        if args.font
        else [
            Path("/mnt/c/Windows/Fonts/meiryo.ttc"),
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        ]
    )
    font = next((p for p in candidates if p and p.is_file()), None)
    if font is None:
        raise FileNotFoundError("Specify a Japanese font with --font")
    fontManager.addfont(str(font))
    family = FontProperties(fname=str(font)).get_name()
    matplotlib.rcParams.update(
        {
            "font.family": family,
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": MUTED,
            "ytick.color": INK,
            "axes.facecolor": BG,
            "svg.fonttype": "path",
            "svg.hashsalt": "gemma4-host-data",
        }
    )
    summary = json.loads((HERE / "summary.json").read_text())
    tasks = [json.loads(line) for line in (ROOT / "data/raw/tasks.jsonl").read_text().splitlines()]
    repo_counts(summary)
    text_lengths(tasks, summary)
    graph_example(json.loads((HERE / "graph_summary.json").read_text()))
    print(f"Saved 3 figures (PNG and SVG) to {OUT}")


if __name__ == "__main__":
    main()
