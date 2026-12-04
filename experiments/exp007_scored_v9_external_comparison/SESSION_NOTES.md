# exp007_scored_v9_external_comparison セッションノート

## 目的

公開 V9 の固定版と学習なし対照を、同じ非重複課題で比較する。[実験契約](requirements.md)

## 現在の作業

公式提出の3回目（ref `59201526`）の最終状態を確認し、提出別の結果を記録した。[公式提出の結果](result.md#公式提出の結果)・[提出履歴](../../SUBMISSIONS.md)

## コマンドログ

- 2026-11-28 JST　実験化の承認に基づいて `make new-exp` を実行し、候補を移行。新規学習0、対照の再生成0、採点済み V9 の初回推論1構成。
- 2026-11-28 JST　V9 の公開 Output、学習 Notebook V2、固定データセット版の出典を取得。対照は exp005 inference V2 の保存結果167件の SHA-256 を検証し、外部38件を取り出した。
- 2026-11-28 JST　CPU 監査の最初の push と pull で接続断および名前解決エラーが発生。同じ ID の V1 で起動を確認。V1 では一部の例で問題文の形式が異なったため、元のユーザーメッセージを保存するよう修正した。
- 2026-11-28 JST　CPU V2 は訓練件数の照合で停止。学習 Notebook のセル2に記録された bf16 読み込み時の入力上限 8,192 を反映した。V3 で52訓練例、8損失確認例、総訓練331,220トークン、教師6,790トークン、元ログのスキップ数が一致した。
- 2026-11-28 JST　`pr_sources.py` で訓練・損失確認と評価の全74 PR のマージコミットを取得。`audit.py --finalize` で38件すべてを非重複と判定。V9 の結果を読む前に ID と SHA-256 を固定した。
- 2026-11-28 12時台 JST　採点済み ZIP のバイト列のみを非公開の Kaggle dataset V1 に配置。`make validate-exp check-exp test-exp` を通し、`make push-kaggle-infer` で推論 V1 を送信。pull で入力設定を照合。最初の SSE ログ取得は HTTP 500、状態照会では QUEUED を確認した。

- 2026-11-28 13:01 JST　状態照会で推論 V1 の QUEUED を観測。13:20 JST に RUNNING を確認し、実行ログを取得した。16:00 JST に状態照会が一時失敗し、16:01 JST に同じ V1 の RUNNING を再確認した。
- 2026-11-28 16:53 JST　同じ V1 の COMPLETE を観測。版を指定して38件の初回パッチ・生成記録・採点結果・テスト報告を取得した。
- 2026-11-28 JST　`readout.py` で38件を対照に結合し、同一テスト項目の報告と採点の一致を検算した。環境を含む191ファイルのハッシュを保存。比較の推奨と限界を[結果](result.md)へ記録した。

- 2026-11-28 JST　ユーザーが V9 を次の評価候補に残し、exp007 を完了と判断した。[判断の記録](result.md#ユーザー判断)

- 2026-11-28 17:26 JST　ユーザーが公開 V9 の評価済み ZIP の公式提出を1回承認。事前のチーム提出一覧に exp007 はなく、ZIP の SHA-256 は設定と一致し、`make submit-check` に合格した。提出用 Notebook は非公開、CPU、GPU/TPU/internet 無効、接続先は本コンペと参照用データセットだけであることを配備前に確認。入力と出力を同じ SHA-256 で照合する。
- 2026-11-28 17:27 JST　[提出用 Notebook V1](https://www.kaggle.com/code/kentookumura/exp007-scored-v9-submission) の完了とルート出力名を確認。Kaggle 出力を取得し、`cmp` で外部38課題に使った ZIP と全42,542,592バイトの一致を確認した。
- 2026-11-28 17:28:00.110 JST　`make submit-code COMPETITION=gemma-4-developer-agent KERNEL=kentookumura/exp007-scored-v9-submission KERNEL_VERSION=1 OUTPUT_FILE=submission.zip MESSAGE="exp007 Ayush Barai public V9 unchanged 76fa9c00e6d6 CPU v1"` を1回実行。提出前後の一覧で新規 ref `59043745` を特定。同分の ref 指定照会でも `pending`、Public・Private ともスコア未発表だった。

- 2026-11-30 10:00:27 JST　Kaggle API を提出 ref `59043745` に固定して照会し、`complete`、Public 0.17、Private は空欄、エラー本文なしを確認した。11月28日17:28:30 JST の初回監視開始から今回の完了確認まで2,431.95分。照会は連続しておらず、この値は観測間隔の上限である。採点完了の正確な時刻と実時間は未取得。

- 2026-11-30 10:07:45.260 JST　ユーザーが同一 ZIP の再提出を1回依頼した。公開 V9 の ZIP、前回の提出用 Notebook V1 の出力、今回の対象の SHA-256 が一致し、`make submit-check` に合格。前回と同じ `kentookumura/exp007-scored-v9-submission` の V1 と `submission.zip` を指定し、`make submit-code` を1回実行した。前後の一覧の差分と提出メッセージで、新規 ref `59131659` を特定した。
- 2026-11-30 10:08:18 JST　ref `59131659` を指定して監視を開始。10:08:19 JST に `pending`、Public・Private とも未発表を確認した。

- 2026-12-01 19:03:08 JST　ref `59131659` の採点完了と Public 0.17 を確認。Private スコアは未公表。同日05:09:33 JST の照会ではまだ `pending` だった。初回監視開始から完了を確認するまでの 1,974.83 分は観測上の上限で、正確な完了時刻は未取得。

- 2026-12-01 19:38:12.747 JST　ユーザーの再提出依頼を受け、評価済み ZIP と提出用 Notebook V1 の出力のバイト一致、SHA-256、提出形式を確認。前の2回と同じ `kentookumura/exp007-scored-v9-submission` の V1 と `submission.zip` を指定し、`make submit-code` で1回提出した。提出前後の差分とメッセージで新規 ref `59201526` を照合した。
- 2026-12-01 19:38:45 JST　ref `59201526` の監視を開始。19:38:46 JST の状態は `pending` で、Public・Private とも未発表だった。

- 2026-12-02 22:16:33 JST　ref `59201526` の採点結果を確認。状態は `complete`、Public 0.17。初回監視開始から確定状態の観測まで 1597.80 分（観測上の上限）。

## 次のアクション

公式提出3回の比較と今後の照合には[提出別記録](metrics.json)を使う。
