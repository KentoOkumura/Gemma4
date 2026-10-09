# 評価指標

確認日: 2026-10-09。設定名は[`project.yml`](../project.yml)の `defaults.metric`、一次情報は[公式評価メモ](official/evaluation.md)を正とする。

## 公式メトリック要約

Resolution Rateは、評価対象の全課題数に対する解決課題数の比率。値域は0〜1で、最大化する。各課題はPASS/FAILで判定され、パッチの文字列一致や文章の類似度は採点指標ではない。

公式Harness説明書では、修正を元のリポジトリへ適用した後、別の検証コンテナでテストする。テスト終了コード0だけでは足りず、JUnit XMLの有効性と必須テストの成功も確認する。[公式Harness説明書 §8](https://www.kaggle.com/competitions/gemma-4-developer-agent/data?select=HARNESS_README.md)

## ローカル実装

- 評価コード・Notebookは未作成。公式評価器との照合も未実施。
- 実験では課題ごとのID、パッチ、解決可否、失敗理由、所要時間を保存し、同じ課題集合で比較する。
- 開発評価は解決数 / 129を主指標とする。失敗・未完了も分母に残す。環境確認を理由に限定した補助集計はIDと除外理由を併記する。[検証方針](03_validation.md)
- 実測前のCV（交差検証）・LB（リーダーボード）値は記入しない。

## エッジケースと解釈

- パッチ適用失敗は不成功。空パッチ、`NO_PATCH`、時間切れなどの集計は公式実装に合わせ、独自に評価対象から除外しない。
- ID欠損・重複、提出全体のエラー処理は実際の評価コードで確認する。ZIP提出の検査にCSV checkerを流用しない。
- Public LBはテストデータの約50%、最終順位は残り約50%による。小さなスコア差を解釈する際は課題数と再実行の変動を確認する。[公式Leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)
- 公開課題で反復調整した値は開発時の値として区別し、未使用データへの汎化性能とみなさない。
