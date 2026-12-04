---
title: exp005 data v3停止後の環境構築・検証失敗調査
date: '2026-10-20'
types:
- analysis
hypotheses: []
experiments:
- exp005_external_rebench_edit_sft
topics:
- external-data
- environment
status: final
summary: data v3のユーザー停止を確認。準備成功3課題でビルド用依存の保存漏れを確認し、正解パッチの全テスト通過でも修正前の収集エラーで除外される例と、コンパイル済みモジュール欠損を区別した。Gemmaの性能は未評価。
---

# exp005 data v3停止後の環境構築・検証失敗調査

作成日: 2026-10-20

2026-10-20追記: ユーザーの修復依頼により、ビルド用依存の収集とオフライン再導入、パッチごとの独立したインストール、元の準備失敗の引き継ぎ、途中再開・時間切れ処理を修正した。検証結果と現在の次アクションは[実行記録](../../experiments/exp005_external_rebench_edit_sft/SESSION_NOTES.md)を参照する。以下は停止時の診断であり、実課題での修復後のKaggle実行結果ではない。

## 結論

2026-10-20 19:13 JST、version指定APIでdata v3の`CANCEL_ACKNOWLEDGED`を確認した。今回の失敗は学習前の環境構築・検証で発生しており、Gemmaの解答能力を評価した結果ではない。代表3課題では、オンライン準備に成功していても、オフラインでビルドするための依存パッケージが保存されていなかった。

課題別の診断出力を回収できた。現状の全件処理を再実行する前に、依存パッケージの保存範囲と、テストを実行する作業ディレクトリの再現性を修復・検証する必要がある。検証条件の緩和は別の判断であり、この調査では実施していない。

## 調査目的

ユーザーが実行時間上限への懸念から停止したdata v3について、失敗が準備段階、オフライン復元、テスト判定のどこで起きたかを、今回の出力と保存済み入力から切り分ける。

## 対象と証拠範囲

- 対応する上位仮説: なし
- 対象実験: `exp005_external_rebench_edit_sft`
- 入力・生成物: data v3のログ、代表7課題の診断出力、準備時のreceipt、入力manifest、代表3課題のソースアーカイブ内の`pyproject.toml`。
- 照合方法: 最新versionを固定し、取得した診断ファイルのSHAを課題別checkpointと照合。ソースアーカイブも保存済みmanifestのSHAと照合した。1ファイル2MBの上限を設け、大きい教師出力は取得しなかった。
- このレポートからは判断できないこと: 全失敗の原因別件数、全教師例数、Gemmaへの追加学習効果、実験の採否。

## 実験構成・モデル説明

SWE-rebench V2の既存課題と正解パッチから、実行可能な編集操作の教師データを作る工程である。修正前と正解パッチ適用後のテストを実行し、条件を満たす課題で編集操作を再生・検証する。その後にGemmaを追加学習し、追加学習なしとの比較を行う契約だが、学習と比較には到達していない。

## 分析結果

停止前ログで結果を確認できた204課題のうち、環境検証通過は24件、インストール失敗78件、修正前または正解パッチの検証失敗54件、アーカイブ復元拒否21件、アーカイブ欠損22件、ライセンス欠損2件、テスト識別子重複1件、テストの時間超過2件だった。`verified`は環境検証の表示であり、教師生成成功を保証しない。中断中の課題を含めた最終処理総数とは区別する。

### 準備成功後のビルド用依存欠損

| 課題 | ソースが要求するビルド用依存 | 保存済みwheel |
| --- | --- | --- |
| `databricks__dbt-databricks-935` | `hatchling` | 欠損 |
| `tox-dev`のSphinx型ヒント拡張・課題474（完全IDは照合JSON参照） | `hatch-vcs>=0.4`, `hatchling>=1.24` | 両方欠損 |
| `meltano__sdk-1881` | `poetry-core>=1.0.0` | 欠損 |

3課題とも準備時のreceiptは`ready=true`だが、data v3では`pip install -e`のビルド用依存導入で失敗していた。[準備コード](../../experiments/exp005_external_rebench_edit_sft/prepare_external_dependencies.py)はインストール後の`pip freeze`からwheelを集め、editableとローカル参照を除外する。ビルド用の一時環境に導入されたパッケージを明示的に収集していない。一方、[実行環境](../../experiments/exp005_external_rebench_edit_sft/environment.py)はオフラインで保存済みwheelだけを参照する。このため、オンラインで導入できたことだけではオフライン再構築を保証できなかった。この3件の証拠をインストール失敗78件すべてへ一般化しない。

修復では、pipがビルド時に導入した依存の実バージョンを、一時環境を保持して取得する。宣言された依存だけでなくビルド時に追加された依存も対象とし、新しい環境でのオフライン再インストールを確認する。[pipのビルド仕様](https://pip.pypa.io/en/stable/reference/build-system/)と[`--no-clean`の環境保持実装](https://github.com/pypa/pip/blob/25.2/src/pip/_internal/cli/req_command.py)を参照した。

### テスト判定と実行環境を分ける必要がある例

- `wtforms__wtforms-614`: 修正前は`NumberInput`のimport失敗でテスト収集が中断し、正解パッチ適用後は262件すべて通過した。現行コードは指定テストごとの「修正前は失敗、修正後は成功」を要求するため、収集エラーで指定テストの結果が欠けるこの課題を除外する。正解パッチ側の環境不成立とは区別すべきであり、受け入れ条件を変更するかは別途判断が必要。
- `qiskit__qiskit-terra-5662`: 修正前・正解パッチ適用後とも、`qiskit.transpiler.passes.routing.cython.stochastic_swap.utils`が存在せず、テスト収集段階で失敗した。インストール先とは別の新しいソースコピーをテストする実装との関係が疑われるが、必要なコンパイル済みファイルの配置を含む修復検証は未実施。
- 準備失敗のreceiptがある課題にも環境構築を試みる制御があり、元の失敗理由が今回の欠損・インストール失敗へ置き換わっていた。前段で保存された5,219課題は準備記録の件数であり、すべての環境構築成功を意味しない。

### 教師生成が成立した例

`tomwhite__cubed-211`では教師6例を実ファイルで確認し、編集操作の再生後にテスト通過を確認した。`pallets__werkzeug-2583`でも監査記録上は再生後のテストが通過しているが、教師出力が取得上限を超えたため、その実ファイル全体と例数は今回検証していない。全体の教師数は未確定である。

## 解釈

- 確認できたこと: 保存漏れによるオフライン再構築失敗、準備失敗理由の引き継ぎ不足、テスト収集エラーと指定テストの不合格を区別する必要性。
- 根拠がない判断: この結果からGemmaの性能や追加学習の効果を否定すること。
- 未解決: 残る課題の原因内訳、コンパイル済みファイルの再現、収集エラー課題の受け入れ方針、全教師例数と分布、修復後のKaggle実行。

## 関連ファイル

- 実験記録: [result.md](../../experiments/exp005_external_rebench_edit_sft/result.md)、[metrics.json](../../experiments/exp005_external_rebench_edit_sft/metrics.json)、[SESSION_NOTES.md](../../experiments/exp005_external_rebench_edit_sft/SESSION_NOTES.md)。
- 停止と調査の固定記録: [data_v3_stop_investigation_20261020.json](../../experiments/exp005_external_rebench_edit_sft/artifacts/data_v3_stop_investigation_20261020.json)。
- 今回の診断: [7課題の出力照合](../../experiments/exp005_external_rebench_edit_sft/artifacts/data_v3_stopped_diagnostic_review_20261020.json)、[ビルド用依存の照合](../../experiments/exp005_external_rebench_edit_sft/artifacts/data_v3_build_requirement_review_20261020.json)。
- 準備時の失敗: [9課題のreceipt照合](../../experiments/exp005_external_rebench_edit_sft/artifacts/data_v3_failure_receipt_review_20261020.json)。
- 調査コード: [診断取得](../../studies/exp005_implementation/fetch_data_v3_diagnostics.py)、[ビルド用依存照合](../../studies/exp005_implementation/inspect_saved_build_requirements.py)。

## 次のアクション

コード修復後も、既存の保存済みwheelには不足が残る。Kaggle上で修正版による入力補完とオフライン再構築を確認してから教師生成へ戻る必要がある。修正前の収集エラーを受け入れる変更は行っていない。現在はユーザー停止を保持し、追加push・定期監視の再開は行わない。
