from pathlib import Path
import yaml

root = Path.cwd()
exp = root / 'experiments/exp004_budget_control_local_edit'
config_path = exp / 'config.yaml'
config = yaml.safe_load(config_path.read_text())
config['runtime']['session_budget_seconds'] = 15498
# Version 29 is the immutable input whose wheels are already fixed by SHA.
for kind in ('control', 'inference'):
    sources = config['runtime']['kaggle'][kind]['dataset_sources']
    config['runtime']['kaggle'][kind]['dataset_sources'] = [
        'metric/gemma-4-developer-agent-wheelhouse/29' if s.startswith('metric/gemma-4-developer-agent-wheelhouse') else s for s in sources
    ]
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
contract = exp / 'requirements.md'
s = contract.read_text()
s += '''\n## 2026-10-14: 実行承認とquotaに応じた保存単位\n\n- ユーザーの「実行してください」により、対照・新構成の2条件、各129課題のKaggle生成と共通採点を承認。公式submission、採用・完了判断は含まない。\n- 観測したGPU残量17.22時間、公式L4消費倍率2倍、GPU最大同時session数2を用い、今回の各sessionの資源上限を17.22×3600÷2÷2=15498秒とする。これはquotaからの上限であり、完走時間の予測ではない。既存の1800秒の保存余裕を差し引き、それ以降に新しい課題を開始しない。途中まででも正常終了し、残りの課題は保存済みmanifestと初回attemptを照合して再開する。\n- `runtime.session_budget_seconds`はセッションの資源上限だけを変え、モデル・生成設定・課題ごとの28回/8分・採点300秒を変えない。再開時に変えられるためconfig fingerprintから除く。実験sourceはこの制御を含む版に固定する。\n- 公式wheelhouseは保存済みSHAに対応するversion 29へ接続を固定する。両条件で同一inputを用いる。\n'''
contract.write_text(s)
log = exp / 'SESSION_NOTES.md'
s = log.read_text()
s += '''\n### 2026-10-14 13:54 JST: 実行依頼とpush前確認\n\n- 依頼原文: 「実行してください」。対照と新構成の実行承認として扱う。2構成・各129課題・各1巡、追加学習なし。\n- `uv run kaggle quota --format json`: GPU used 27.78h、remaining 17.22h、total 45h。refreshAtはAPI表示 `2026-10-17T00:00:00`（返却値のtimezoneは未確認）。\n- 公式overviewのUpgraded Acceleratorsをweb検索で再取得し、L4×4、internet無効、quota消費2倍を確認。公式Notebooks Technical SpecificationsでGPU/CPUの12時間上限を確認。\n- 各sessionへ15498秒のquota由来の上限を設定し、1800秒の余裕を残して新規課題開始を止める。全129課題と初回attemptを保持し、停止した残りは再開する。所要時間の予測から対象課題や8分制限を縮小しない。\n- 既存canonical kernelのpullは両方403。quota APIは成功しており、未作成kernelに対する応答として記録する。pushの応答と、その後の同じidのpullで存在を確定する。\n- 旧ページ取得helperはAPI token専用で、CLIのOAuthを利用できず停止した。credentialの実値は表示せず、一次資料のweb取得で利用条件を確認した。\n- wheelhouseは保存済みSHAに対応するimmutable version 29を両Notebookへ指定する。\n'''
s = s.replace('Kaggleフル実行と公式submissionは今回の実装作業では行っていない。', 'Kaggleフル実行が承認済み。pushと初期実行の成立確認を進める。公式submissionは未承認。')
log.write_text(s)
print('Prepared the authorized execution and quota-bound sessions')
