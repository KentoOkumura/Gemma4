# 説明用画像

`docs/`の文書から参照する軽量な説明用画像を保存します。調査途中の図は`studies/`、実験生成物は`experiments/<exp>/artifacts/`へ置きます。

## Gemma 4 公開資料の評価方法

[解説資料](../surveys/gemma4-public-evaluation-guide_20261009.md)に、評価の流れ、評価対象の関係、同一設定の反復結果を掲載。PNGとSVGを[gemma4-public-evaluation](gemma4-public-evaluation/)に保存し、[生成スクリプト](../../studies/gemma4_public_evaluation/render_figures.py)と[数値・出典](../../studies/gemma4_public_evaluation/evidence.json)から再生成できる。

## Gemma 4 ホスト提供データ

[解説資料](../surveys/gemma4-host-data-guide_20261010.md)に、公開課題のリポジトリ別構成、文字数分布、実グラフの隣接行列と埋め込みの類似度を掲載。PNGとSVGを[gemma4-host-data](gemma4-host-data/)に保存し、[生成スクリプト](../../studies/gemma4_host_data/render_figures.py)、[課題集計](../../studies/gemma4_host_data/summary.json)、[グラフ集計](../../studies/gemma4_host_data/graph_summary.json)から再生成できる。
