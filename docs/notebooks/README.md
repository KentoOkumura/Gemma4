# 公開Notebook

`kaggle-notebook-fetch`で取得した公開Notebookとmetadataを、コンペslugごとのサブディレクトリに保存します。

## 2026-11-28取得

最新実行順100件とスコア順20件から10件を保存。31B の学習済み LoRA を含む採点済み V9、同一 ZIP の11回の採点、主催者の小型モデル順位表を確認した。[11月28日の分析](../surveys/gemma4-final-week-public-evidence_20261128.md)・[Notebook の版と保存先](../../studies/gemma4_public_updates_20261128/notebook_versions.json)

## 2026-10-30取得

[exp006後の再調査・10月30日更新](../surveys/gemma4-next-step-after-exp006_20261026.md)で、最新実行順371件等の一覧から12 Notebookを取得・静的確認した。[取得一覧・日時・SHA](../../studies/gemma4_public_updates_20261030/notebook_manifest.json)。新しい上位Notebookにも既存Budget-Fitの再包装があり、公開31課題比較の原データはBudget-Fit/Budget-Awareとも9件だった。学習や改善図には模擬数値の分岐もあるため、実測との区別をレポートへ記録した。既存資料の最新版は`snapshots/20261030/`へ保存した。

## 2026-10-26取得

[exp006後の再調査](../surveys/gemma4-next-step-after-exp006_20261026.md)で21 Notebookを取得・静的抽出し、主要な比較を精読。最新実行順334件等の一覧から選定した。既存資料の新しい版は`snapshots/20261026/`に保存。[全取得一覧・日時・SHA](../../studies/gemma4_public_updates_20261026/notebook_manifest.json)を正とする。今回、最新採点版の公開ページAPIは404で独立確認できず、タイトルのLBを実績とは扱わない。

- [同じ提出ファイルの反復スコア分析](gemma-4-developer-agent/dariushafshar__gemma-4-most-run-public-config-averages-10-58/gemma-4-most-run-public-config-averages-10-58.ipynb)
- [GemmaLoc: 検索順位と最終修正成功を分けた比較](gemma-4-developer-agent/giuseppecastelluccio__gemmaloc-edit-site-labels-and-a-gemma-4-rerank/gemmaloc-edit-site-labels-and-a-gemma-4-rerank.ipynb)
- [Public Agent Ideas and Evidence更新版](gemma-4-developer-agent/dmitriigluzdov__gemma-4-public-agent-ideas-and-evidence/snapshots/20261026/gemma-4-public-agent-ideas-and-evidence.ipynb)
- [DavisのAgent Baseline](gemma-4-developer-agent/davis0178__gemma-4-agent-baseline/gemma-4-agent-baseline.ipynb)
- [Same Check Before and After](gemma-4-developer-agent/denpugovkin__gemma-4-same-check-before-and-after/gemma-4-same-check-before-and-after.ipynb)
- [State-Filtered Deliberation](gemma-4-developer-agent/karandeepsinghsodhi__sfd-state-filtered-deliberation-agent-gemma-4/sfd-state-filtered-deliberation-agent-gemma-4.ipynb)

## 2026-10-17取得

[最新動向の分析](../surveys/gemma4-public-updates_20261017.md)で18件を取得し、関連する説明・コードを確認。高LBの追加調査でSuperAgent Reproductionを1件保存し、V1の0.20とBudget-Aware V10の0.22を公開ページ用APIの採点版に照合した。31課題の4構成比較とQLoRA学習は公開outputも照合。全体一覧217件の全コード監査ではない。既存の公式starterは以前の保存を残し、`snapshots/20261017/`へ取得した。

- [dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence](gemma-4-developer-agent/dmitriigluzdov__gemma-4-public-agent-ideas-and-evidence/gemma-4-public-agent-ideas-and-evidence.ipynb)
- [dmitriigluzdov/gemma-4-task-soundness-serving-and-evaluation](gemma-4-developer-agent/dmitriigluzdov__gemma-4-task-soundness-serving-and-evaluation/gemma-4-task-soundness-serving-and-evaluation.ipynb)
- [flexonafft/gemma-4-budget-aware-coding-agent-v2](gemma-4-developer-agent/flexonafft__gemma-4-budget-aware-coding-agent-v2/gemma-4-budget-aware-coding-agent-v2.ipynb)
- [jvnhonglei/gemma-4-superagent-reproduction](gemma-4-developer-agent/jvnhonglei__gemma-4-superagent-reproduction/gemma-4-superagent-reproduction.ipynb)
- [zhukovoleksiy/gemma-4-walkthrough-findings-submission](gemma-4-developer-agent/zhukovoleksiy__gemma-4-walkthrough-findings-submission/gemma-4-walkthrough-findings-submission.ipynb)
- [denpugovkin/gemma-4-offline-qlora-train-verify-submit](gemma-4-developer-agent/denpugovkin__gemma-4-offline-qlora-train-verify-submit/gemma-4-offline-qlora-train-verify-submit.ipynb)
- [hitarthjain0/gemma-4-agent-what-took-lb-0-12-0-24](gemma-4-developer-agent/hitarthjain0__gemma-4-agent-what-took-lb-0-12-0-24/gemma-4-agent-what-took-lb-0-12-0-24.ipynb)
- [honghanhhh/gemma-4-baseline-lb-0-24](gemma-4-developer-agent/honghanhhh__gemma-4-baseline-lb-0-24/gemma-4-baseline-lb-0-24.ipynb)
- [leoprovorov/single-agent-anytime-patch](gemma-4-developer-agent/leoprovorov__single-agent-anytime-patch/single-agent-anytime-patch.ipynb)
- [lynnsakurai/gemma-4-budget-fit-agent-w-bounded-rescue](gemma-4-developer-agent/lynnsakurai__gemma-4-budget-fit-agent-w-bounded-rescue/gemma-4-budget-fit-agent-w-bounded-rescue.ipynb)
- [lambdaderta/single-agent-tuning](gemma-4-developer-agent/lambdaderta__single-agent-tuning/single-agent-tuning.ipynb)
- [ianaldenjones/gemma-agent-localization-repro](gemma-4-developer-agent/ianaldenjones__gemma-agent-localization-repro/gemma-agent-localization-repro.ipynb)
- [monishmagesh/bm25-retrieval-audit-gemma4](gemma-4-developer-agent/monishmagesh__bm25-retrieval-audit-gemma4/bm25-retrieval-audit-gemma4.ipynb)
- [muhammedidris28/where-to-edit-reproduce-every-number](gemma-4-developer-agent/muhammedidris28__where-to-edit-reproduce-every-number/where-to-edit-reproduce-every-number.ipynb)
- [fatayomichael/gemma4-code-graph-audit-and-localization-benchmark](gemma-4-developer-agent/fatayomichael__gemma4-code-graph-audit-and-localization-benchmark/gemma4-code-graph-audit-and-localization-benchmark.ipynb)
- [nihilisticneuralnet/gemma-4-developer-agent-direct-code-verifier](gemma-4-developer-agent/nihilisticneuralnet__gemma-4-developer-agent-direct-code-verifier/gemma-4-developer-agent-direct-code-verifier.ipynb)
- [prvsiyan/gemma-and-the-shape-of-doubt](gemma-4-developer-agent/prvsiyan__gemma-and-the-shape-of-doubt/gemma-and-the-shape-of-doubt.ipynb)
- [ryanholbrook/getting-started-gemma-4-developer-agent](gemma-4-developer-agent/ryanholbrook__getting-started-gemma-4-developer-agent/snapshots/20261017/getting-started-gemma-4-developer-agent.ipynb)
- [sauravbellam/tpu-t2-more-lora-training-data-b2-on-the-56-res](gemma-4-developer-agent/sauravbellam__tpu-t2-more-lora-training-data-b2-on-the-56-res/tpu-t2-more-lora-training-data-b2-on-the-56-res.ipynb)

## 強化学習の公開情報 — 2026-10-14取得

[強化学習調査](../surveys/gemma4-public-reinforcement-learning_20261014.md)でRL関連検索の7件を取得し、コードを確認。文献紹介、報酬の例示、問題の定式化はあるが、取得ソースにRLの重み更新処理は確認できなかった。検索範囲・ソースSHAは調査レポートから参照できる。

- [leoprovorov__gemma-4-the-complete-guide-expanded-full](gemma-4-developer-agent/leoprovorov__gemma-4-the-complete-guide-expanded-full/)
- [salvapiol__gemmaforge-agent](gemma-4-developer-agent/salvapiol__gemmaforge-agent/)
- [avikdas567__dual-space-spectral-graph-swe-agent-for-gemma-4](gemma-4-developer-agent/avikdas567__dual-space-spectral-graph-swe-agent-for-gemma-4/)
- [nursrijan__gemma-4-devagent-graph-reasoning-and-swe-engine](gemma-4-developer-agent/nursrijan__gemma-4-devagent-graph-reasoning-and-swe-engine/)
- [abelmatas__the-gemma-4-developer-agent-complete-eda](gemma-4-developer-agent/abelmatas__the-gemma-4-developer-agent-complete-eda/)
- [chaitanyajamble__google-the-gemma-4-developer-11](gemma-4-developer-agent/chaitanyajamble__google-the-gemma-4-developer-11/)
- [murtadhaabdabbas__hidden-interfaces-audit-and-execution](gemma-4-developer-agent/murtadhaabdabbas__hidden-interfaces-audit-and-execution/)

## 学習GPU比較 — 2026-10-14取得

[GPU選定の調査](../surveys/gemma4-external-edit-sft-training-design_20261014.md)で参照した資料。Unslothは別のGemma 4企画のNotebookだが、本コンペの学習GPU比較に用いたため同じ調査資料フォルダへ保存。`retrieval.json`に出典・取得時刻・SHAを記録し、取得できた公開実行ログも併記した。

- [danielhanchen__gemma4-31b-unsloth](gemma-4-developer-agent/danielhanchen__gemma4-31b-unsloth/)
- [denpugovkin__can-gemma-4-fix-an-unseen-repo-31b-qlora-study](gemma-4-developer-agent/denpugovkin__can-gemma-4-fix-an-unseen-repo-31b-qlora-study/)
- [keykavus__gemma-4-31b-qat-lora-sft-trainer](gemma-4-developer-agent/keykavus__gemma-4-31b-qat-lora-sft-trainer/)

## Gemma 4 — 2026-10-09取得

[調査結果](../surveys/gemma4-validation-submission_20261009.md)に用途と解釈を記録。原文は下記に保存。

各資料の構成と評価方法は[公開NotebookとDiscussionの解説](../surveys/gemma4-public-evaluation-guide_20261009.md)を参照。元の採点版に対応するv19全ソースNotebookも同日の取得資料として追加した。

- [lucifer19__black-cat-swe-agent-pack-instinct](gemma-4-developer-agent/lucifer19__black-cat-swe-agent-pack-instinct/)
- [matterhorn3838__gemma-4-superagent](gemma-4-developer-agent/matterhorn3838__gemma-4-superagent/)
- [romanrozen__gemma-eda-baseline-for-a-start-lb-top-1](gemma-4-developer-agent/romanrozen__gemma-eda-baseline-for-a-start-lb-top-1/)
- [ryanholbrook__getting-started-gemma-4-developer-agent](gemma-4-developer-agent/ryanholbrook__getting-started-gemma-4-developer-agent/)
- [verracodeguacas__gemma-4-agent-budget-fit-single-agent](gemma-4-developer-agent/verracodeguacas__gemma-4-agent-budget-fit-single-agent/)
- [zhukovoleksiy__gemma-4-walkthrough-first-submission](gemma-4-developer-agent/zhukovoleksiy__gemma-4-walkthrough-first-submission/)
- [yiyu0716__g4-v19-complete-harness-source](gemma-4-developer-agent/yiyu0716__g4-v19-complete-harness-source/)
