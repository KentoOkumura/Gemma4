"""Record the implementation handoff; never marks the experiment adopted/completed."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = "exp005_external_rebench_edit_sft"
DIRECTORY = ROOT / "experiments" / EXP


def record():
    (DIRECTORY / "README.md").write_text(f'''# {EXP}

## 概要

SWE-rebench V2のPython課題から実行可能な編集操作を作り、Gemma 4 31Bへ追加学習する。親の探索・編集・検証手順を保ち、adapterの有無で課題の解決数を比較する。

- 差分: 外部データの編集操作だけを予測するLoRAを追加する。
- リスク: 外部環境の復元、8,192 tokenでのBF16学習、量子化した推論モデルでのadapter適用は実行時に確認する。
- 次: [次のアクション](SESSION_NOTES.md#次のアクション)。実装検証とモデル性能の証拠を区別する。

## 正の記録

- 要件と引き継いだ判断履歴: [requirements.md](requirements.md)
- 設定と系譜: [config.yaml](config.yaml)
- 数値・実験status・構造化された証拠: [metrics.json](metrics.json)
- 証拠の解釈とユーザー判断: [result.md](result.md)
- 実行記録: [SESSION_NOTES.md](SESSION_NOTES.md)

## 実行入口

- データ取得: [prepare_external_inputs.py](prepare_external_inputs.py)
- 外部課題のPython・依存wheelの準備: [prepare_external_dependencies.py](prepare_external_dependencies.py)
- 学習wheelの構築: [prepare_training_wheels.py](prepare_training_wheels.py)
- データ分割・環境確認・教師生成: [{EXP}_data.ipynb]({EXP}_data.ipynb)
- 学習・checkpoint保存と再開: [{EXP}_train.ipynb]({EXP}_train.ipynb)
- adapterの適用確認と全件比較: [{EXP}_inference.ipynb]({EXP}_inference.ipynb)
- NotebookのPython sourceは同名の`.py`。入力のmanifestとSHAを確認してから実行する。
''')
    (DIRECTORY / "result.md").write_text(f'''# {EXP} 結果

## 仮説

外部の実課題の編集操作を学習すると、親の推論条件を固定したまま、学習に使わないリポジトリの課題を解ける数が増えるか。

## 実行証拠

- 比較対象は親exp001と同じ未追加学習モデル。対照の予測も同じ環境で新たに生成する契約。
- 実装検証は[metrics.json](metrics.json)の`evidence.implementation_validation`、実行コマンドは[SESSION_NOTES.md](SESSION_NOTES.md)を参照。
- データ準備、学習、課題全体の比較は未実行。`artifacts/corpus`、`artifacts/training`、`artifacts/comparison`がそれぞれの生成先。
- 外部データとfork metadata、依存wheel・必要なPython、指定重み、teacher corpus、adapterが実行の先行入力。未生成のものを取得済みの証拠として扱わない。

## 解釈

分割・重複除外、編集操作への変換、loss mask、課題単位の再開と集計の契約をローカルで検証した。親の修復済み評価関数と抽出した関数の一致も検査した。

学習損失、解決数、メモリ、指定GPUでのbackward、実際のadapter reloadと出力確率差は未測定。静的検査と小規模な入力によるテストだけで、学習の成立や仮説の支持・反証は判断できない。実行時のログと生成物から改めて確認する。

## ユーザー判断

- 判断: 未判断。
- 実験化と実装は2026-10-14の依頼により承認された。
- 採否・実験完了・公式submissionの判断はまだない。
- 今後の比較基準は親exp001を据え置く。実装だけでは更新しない。

## 次

[次のアクション](SESSION_NOTES.md#次のアクション)の入力準備から進め、同じ課題集合の新規生成結果を得る。
''')
    (DIRECTORY / "SESSION_NOTES.md").write_text(f'''# {EXP} セッションノート

## 目的

[requirements.md](requirements.md)の契約どおり、外部の編集操作による追加学習とadapter有無の比較を実装する。

## 現在の作業

- 実装と対象範囲のローカル検証を実施した。検証結果は[metrics.json](metrics.json)の`evidence.implementation_validation`を正とする。
- データ生成・GPU学習・全課題評価の先行入力は未準備。モデル性能は未測定。
- 次: [次のアクション](#次のアクション)。契約・方式の未決事項はなし。

## コマンドログ

### 2026-10-14 実装

- ユーザーの「external_rebench_edit_sftを実装してください」を受領。候補と直接の根拠、親の契約・設定を確認した。
- `task`がないため`make new-exp EXP={EXP}`で作成。既存のexp004とその作業は変更しない。
- データ取得、ライセンス・fork・重複除外とgroup分割、公式ツールでの編集再実行、現在の呼び出しだけのloss maskを実装。
- Axolotl公式sourceから版とcommitを固定し、FSDP2・CPU/activation offload・hybrid attention・CCE・FP32 AdamW・完全step単位の保存を実装。モデルの成立確認は実機へ残す。
- 初回テストで近似パッチの境界に関するfixtureが閾値未満だったため、指定したJaccard閾値を満たす入力へ修正。実装の閾値は維持した。
- 親にcompact self-contained版は存在しなかったため、正規のpercent sourceを参照。親の評価関数を必要なものだけAST抽出し、差分のないことをテストした。新NotebookはImports、config、input checks、処理helper、実行、生成物保存をセルごとに追える。
- 自己完結Notebookの再生成: `PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/exp005_implementation/build_experiment.py`
- `make check-exp EXP={EXP}`、`make test-exp EXP={EXP}`を実行。最終の検証結果はmetricsへ記録する。
- 最初のshell読み取りはsandboxのbubblewrap欠損で起動できなかったため、以後の必要なコマンドを自動承認されたsandbox外実行へ切り替えた。

### 実行時に使う入口（以下は未実行）

データ取得はリポジトリルートから次を実行する。大きな生成物はGitへ追加しない。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/{EXP}/prepare_external_inputs.py --config experiments/{EXP}/config.yaml --output experiments/{EXP}/artifacts/external_inputs
```

学習wheelはPython 3.12かつ対象CUDAの環境で構築し、固定revisionのビルド記録と全wheel SHAをinput_manifestへ保存する。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/{EXP}/prepare_training_wheels.py --config experiments/{EXP}/config.yaml --output experiments/{EXP}/artifacts/training_wheels
```

外部環境用のwheelとPythonは、接続されたLinux環境で次の処理により課題のinstall_configに合わせて準備する。各課題の準備結果と追加ファイルのSHAをexternal_inputs/input_manifest.jsonへ反映する。元データのinstallコマンド、test_cmd、Python版を変えて復元したと見なさない。復元できない課題は理由を記録し、Kaggleでの環境確認後に比較前の適格性を確定する。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/{EXP}/prepare_external_dependencies.py --config experiments/{EXP}/config.yaml --inputs experiments/{EXP}/artifacts/external_inputs
```

Kaggleへ各入力を添付したら、configの入力pathとruntime.kaggleのdataset_sourcesを実在する入力へ設定する。kaggle-platformのquota・Active Sessions確認を行ってから、data、train、inferenceの順にpackage準備と実行へ進む。dataはCPU、trainは1条件・4process、inferenceは対照とadapter条件、各全課題の比較。対照の再学習はない。Colab Proを指定された場合はcolab-notebook-runnerでDrive保存を含む実行入口を整える。

## 次のアクション

1. 固定revisionの外部入力、元ライセンスとfork、課題ごとの依存wheel・Python、学習wheel、指定model inputsを準備する。
2. Kaggleのdata Notebookで環境復元・空パッチ/参照解・教師を確認し、分割とcorpusを保存する。
3. 同じ契約のtrain Notebookで1 epochを学習し、backward・勾配・parameter更新・メモリ・保存再開を確認する。
4. inference Notebookで指定servingへのadapter適用を確認し、公開と外部確認用の両条件を全件比較する。[result.md](result.md)へ解釈を記録し、ユーザーに採否・完了を判断してもらう。
''')
    metrics_path = DIRECTORY / "metrics.json"
    metrics = json.loads(metrics_path.read_text())
    metrics["notes"] = "Implementation validated locally; corpus, GPU training and task-level comparison are pending."
    metrics["evidence"]["implementation_validation"] = {"pytest_passed": 33,
        "ruff_check": True, "ruff_format": True, "full_training_executed": False,
        "strict_experiment_validation": True, "strategy_docs": True,
        "jupytext_roundtrip": True, "markdown_local_links": True,
        "markdown_local_math": {"files": 4, "formulas": 0},
        "task_comparison_executed": False, "adapter_serving_verified": False,
        "maximum_length_backward_verified": False}
    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n")


def migrate():
    requirements = (DIRECTORY / "requirements.md").read_text()
    candidate = ROOT / "backlog/external_rebench_edit_sft.md"
    if candidate.exists():
        original = candidate.read_text()
        # Headings, every non-link line, and decision history were transferred.
        for line in original.splitlines():
            if "](" not in line and line not in requirements:
                raise ValueError("Incomplete candidate transfer: " + line)
    index = ROOT / "backlog/KAGGLE_DIRECTION.md"
    lines = index.read_text().splitlines()
    for i, line in enumerate(lines):
        if line.startswith("外部データによる追加学習は"):
            lines[i] = (f"外部データによる追加学習は、ユーザーの実装依頼により[`{EXP}`](../experiments/{EXP}/)へ移行した。"
                        "教師・学習・推論比較の契約は同実験のrequirements.md、入力準備と実行の案内はSESSION_NOTES.mdを参照する。"
                        "未決事項はなく、Kaggleでのデータ生成・学習・全課題比較と採否・完了判断は未実施。")
        elif line.startswith("| `HYP-20261014-01` |"):
            lines[i] = line.replace("[`external_rebench_edit_sft`](external_rebench_edit_sft.md) | -",
                                    f"- | [`{EXP}`](../experiments/{EXP}/)")
    lines = [line for line in lines if not (line.startswith("| P") and "external_rebench_edit_sft.md" in line)]
    index.write_text("\n".join(lines) + "\n")
    survey = ROOT / "docs/surveys/gemma4-external-edit-sft-training-design_20261014.md"
    text = survey.read_text().replace("../../backlog/external_rebench_edit_sft.md",
                                     f"../../experiments/{EXP}/requirements.md")
    text = text.replace("[候補詳細]", "[実験契約]")
    text = text.replace("実装の依頼を受けたら、候補の確定した設計を実験契約へ移す。",
        f"2026-10-14の実装依頼により、確定した設計を[{EXP}](../../experiments/{EXP}/)へ移した。以後の入力準備と実行の案内は同実験のSESSION_NOTES.mdを参照する。")
    survey.write_text(text)
    if candidate.exists():
        candidate.unlink()


if __name__ == "__main__":
    record()
    migrate()
