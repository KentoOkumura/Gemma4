# exp003_v19_reference_reproduction 結果

## 仮説

公開v19一式の処理を保持して公式評価器で動かし、Budget-Fitの初回パッチとの共通採点で構成全体の得失を確認できるか。[契約](requirements.md)を参照。

## 実行証拠

[metrics.json](metrics.json)のinference_runsにKaggle実行と出力監査を保存した。version 1は時間上限前の課題境界で正常終了し、残りをversion 4で実行した。version 4は全課題の初回生成と参照解・空パッチ確認を完了した。[出力監査](artifacts/kaggle_v4/result_audit.json)で元の121件の結果・パッチと全checkpointの不変、残り8件の追加、全生成物のSHA、原ZIP・source・生成設定・課題一覧・最終集計を照合した。推論時の解決率はmetricsのdevelopment_evaluationを正とし、共通再採点やLBとは区別する。

version 2/3はcheckpointの指定先が存在せず、残り課題の生成前に停止した。CPUで読めるnamespaced pathとGPUでのslug直下の配置が異なり、checkpointだけが配置差を解決していなかった。元推論本文を保持したresume Notebookへ入力探索・保存SHA照合を追加し、version 4の[起動前検証](artifacts/kaggle_v4/resume_input_check_from_log.json)で実際のGPU配置と全checkpoint一致を確認した。元manifest照合・復元と残り課題の実行まで成立した。詳細な時系列は[作業記録](SESSION_NOTES.md)を参照。

比較入力は両構成の初回パッチだけを[prepare_comparison_inputs.py](prepare_comparison_inputs.py)で固定した。入力のSHA・provenance・private Dataset保存はmetricsのcomparison_preparation、実行結果はcommon_rescoring / common_rescore_runsへ記録した。モデルを再実行せず、共通300秒条件で独立した参照解・空パッチ確認と両構成の全件再採点を完了した。[再採点の出力監査](artifacts/rescore_v1/result_audit.json)で初回パッチの不変、全課題の記録、固定source/configと集計を照合した。

## 共通再採点の結果

保存済みの初回パッチを、同じ公式評価器・依存環境・課題・300秒のコマンド上限で採点した。以下はmetricsのcommon_rescoringから作成した結果であり、LBや代表CV欄の生成時評価とは区別する。

| 構成 | 解決数 | 解決率 |
|---|---:|---:|
| Budget-Fit | 54/129 | 41.86% |
| 公開v19 | 49/129 | 37.98% |

v19だけが解決した課題よりBudget-Fitだけが解決した課題が多く、今回の一式置換による改善は支持されなかった。[課題別比較](artifacts/rescore_v1/paired_results.csv)とmetricsに得失のIDを保存した。FastAPIでは解決数が減った一方、RichとRequestsではそれぞれ増えており、成功する課題の違いは残る。課題ごとの正解に基づいて選択する手法や、両者を組み合わせたagentの性能を検証したものではない。

## 解釈

2026-10-14に[exp001とv19の処理時間・得失の分析](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md#exp001とv19の処理時間と得失の比較)を追加した。独自成功・退行の全課題でパッチと失敗テストを確認し、調査の長期化・未編集終了と、局所修正の利点を区別した。時間短縮だけでなく、調査から編集へ進める制御を改善する組み合わせ案を提案した。組み合わせの性能は未検証で、原ZIP・設定・実験statusは変更していない。

- 参照解は全課題で成功した。空パッチでもfastapi_14851とfastapi_14077が通るため、この事実を明示し、契約どおり全課題を分母に保持する。依存準備時のwrapt欠損やensurepip警告は保存されているが、最終的な全参照解の採点成立を確認できた。
- 生成時から再採点で増えた1件はfastapi_14851。生成時の時間切れで保存された空パッチが通ったもので、モデルが新たに修正した結果ではない。生成時の解決率は代表CV欄とdevelopment_evaluationに保持する。
- 公式compileと一部課題での解析担当・共有analysis_plan・専用skillの実行を確認した。全課題で中核処理が使われたわけではなく、時間切れやsubmit_patch未呼出しも残った。その集約エラー名だけで採点環境の不成立とは判断しない。
- 各課題の生成処理に要した実測時間の合計はv19の方が長かった。値と定義はmetricsのcommon_rescoring.generation_timing_sumsを参照する。これをNotebook全体の実行時間や将来の所要時間予測とは扱わない。[既存EDAの時間分析](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md#exp003の公開課題の実行時間)に、全体・課題内容別・修正規模別・問題文別の分布を統合した。
- 生成予算と生成時の依存環境には差があり、単回生成で反復変動は未測定。共通採点は今回保存されたパッチの比較として成立するが、解析担当・専用editorそれぞれの因果効果や一般的な劣位、非公開課題での優劣は確定しない。上位仮説全体の棄却には広げない。

## 参照元のPublic LBとの関係

作者が公開している[元の提出Version 1](https://www.kaggle.com/code/yiyu0716/g4-pack-yiyu-v19-fixed-trace-t7p5?scriptVersionId=356344238)のPublic LBは0.17。[全ソースNotebook](https://www.kaggle.com/code/yiyu0716/g4-v19-complete-harness-source)の本文をAPIで再取得し、その対応関係を確認した。元提出のスコア表示そのものは今回のWeb取得では読めず、作者の明記を根拠とする。全ソースNotebook自体は別に採点された提出ではない。

Budget-Fitの当方の実測Public LBは[親metrics](../exp001_budget_fit_baseline/metrics.json)の提出別記録で確認でき、作者のv19より低い。一方、今回の共通公開課題評価ではBudget-Fitの解決数が多い。公開129課題は開発用であり、[公式データ説明](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent/input)では提出時に非公開の別課題へ置き換わる。したがって両者は矛盾しないが、公開課題での順位をLBへ外挿する根拠にはならない。作者と当方では実行時期が異なり、採点環境や確率的生成による変動も独立に確認できていない。LBの小差だけでv19の優位も確定しない。

今回のexp003自身のLBは未取得。参照元の0.17をexp003のpublic_lbへ転記しない。作者の公開129課題の結果は15分条件で44件と49件、8分条件で44件であり、今回の48件（生成時）/49件（共通再採点）と明確に矛盾する観測ではない。ただし時間・環境条件が異なるため同条件の再現成功とは扱わない。[作者Discussion保存版](../../docs/discussions/gemma-4-developer-agent/gemma-4-developer-agent-747696-time-budget-and-thinking-gemma-4-coding-agent-experiments.md)を参照。

## 今回の公式提出

ユーザーの明示承認に基づき、[CPU submission Notebook version 1](https://www.kaggle.com/code/kentookumura/exp003-v19-reference-reproduction-submission?version=1)のsubmission.zipを公式提出した。今回のrefは57107835で、2026-10-14に公式採点の許容実行時間超過を確認した。Public/Private LBは未取得。取得したZIPは公開参照元と全byte・11ファイルのSHAが一致した。[提出出力の監査](artifacts/submission_v1/result_audit.json)を参照。

提出別CVは保存パッチの共通300秒再採点、実験の代表CVは生成時評価という区別を維持する。今回の提出はスコア取得に至らなかったため、作者のLBを再現したとも、親より改善したとも判断しない。

## 公式採点の失敗原因と確認範囲

[API詳細](artifacts/submission_v1/terminal_api_20261014.json)で時間超過のエラー本文を確認した。CPUのZIP作成Notebookは正常終了しており、失敗は公式submission側で起きた。APIはエラー付きでもCOMPLETEを返すため、成功を表すとは限らない。旧監視がCLI一覧で省略されたエラー本文を見落とし、スコアなしCOMPLETEを成功扱いした不備も修正した。

[公式Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)では全課題のパッチ生成に合計12時間、sandbox準備を含みパッチ検証を除く。保存済み公開129課題の生成pipeline合計は約11時間55分だったが、これを非公開課題での実行時間や残り予算として扱うことはできない。公式hidden実行の詳細ログや停止した課題は未取得であり、具体的な超過箇所は特定できていない。監視開始から終了観測までの経過を12時間の実行予算と混同しない。

2026-10-14の[参照元との比較調査](../../docs/surveys/v19-submission-timeout-comparison_20261014.md)で、公開再配布ZIPとの完全一致を再確認した。作者の採点済みVersion 1自体は取得できず、成功した実行との環境・処理時間の差は未特定である。同じ申告上限で以前は成功し後日時間超過した別参加者の報告もあり、設定だけを原因とは断定できない。先の「再提出には時間予算の見直しが必要」という推奨は撤回する。時間制限の短縮は契約変更を伴う追試の選択肢であり、必要な修正と確定したわけではない。

次は元の採点済み実行と今回の非公開実行の詳細を確認し、確認不能な点を残したうえで追試の方針を判断する。元の公開課題の評価結果は有効であり、今回のタイムアウトを解決率0や構成の一般的な不採用と解釈しない。

## ユーザー判断

採用・不採用・実験完了は未判断。承認された生成・共通採点・証拠監査は終えている。先の「v19一式への置換採用は見送る」という推奨は、公開課題の単回比較からLBでの価値まで判断するものとしては強すぎたため撤回する。現時点の結論は「公開129課題の共通採点では改善なし、非公開課題での採否は保留」とする。

LBでの価値を確認するため、2026-10-12の「提出に進んでください」で今回の固定ZIPの公式提出を承認された。提出準備・実行・採点の時系列は[SESSION_NOTES.md](SESSION_NOTES.md)、提出別の実測値は[metrics.json](metrics.json)へ記録する。実験完了・採否は[AGENTS.md](../../AGENTS.md#運用ルール)に従いユーザーが判断する。
