from pathlib import Path
import ast
import json
import yaml

root = Path.cwd()
exp = root / 'experiments/exp004_budget_control_local_edit'
cfg_path = exp / 'config.yaml'
cfg = yaml.safe_load(cfg_path.read_text())
for kind in ('control', 'inference'):
    cfg['runtime']['kaggle'][kind]['dataset_sources'] = [
        'kentookumura/exp002-gemma4-wheelhouse-v29' if s.startswith('metric/gemma-4-developer-agent-wheelhouse') else s
        for s in cfg['runtime']['kaggle'][kind]['dataset_sources']
    ]
cfg['runtime']['wheelhouse_dir'] = '/kaggle/input/datasets/kentookumura/exp002-gemma4-wheelhouse-v29'
cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False, width=1000))
source = exp / f'{exp.name}_inference.py'
s = source.read_text()
s = s.replace('# # exp001_budget_fit_baseline: Budget-Fit development evaluation', '# # exp004_budget_control_local_edit: fixed-operation skill comparison')
reference = (root / 'experiments/exp003_v19_reference_reproduction/exp003_v19_reference_reproduction_inference.py').read_text()
defs = {n.name: ast.get_source_segment(reference, n) for n in ast.parse(reference).body if isinstance(n, ast.FunctionDef)}
helper = '\n\n'.join(defs[name] for name in ('resolve_input_directory', 'resolve_runtime_inputs'))
s = s.replace('def session_task_start_deadline(config):', helper + '\n\n\ndef session_task_start_deadline(config):')
s = s.replace('    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())', '    CONFIG = resolve_runtime_inputs(yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text()))')
source.write_text(s)
metrics_path = exp / 'metrics.json'
metrics = json.loads(metrics_path.read_text())
metrics['status'] = 'failed'
runs = metrics.setdefault('evidence', {}).setdefault('execution_runs', {})
for kind, variant, id_no in [('control','budget_fit',138611642), ('inference','budget_control_local_edit',138611789)]:
    output = exp / f'artifacts/kaggle_{kind}_v1'
    error_path = next((output / f'artifacts/{variant}/sessions').glob('*/setup_error.json'))
    runs[f'{kind}_v1'] = {'kernel_id': f'kentookumura/exp004-budget-control-local-edit-{kind}', 'kernel_version': 1, 'kernel_id_no': id_no, 'worker_status': 'ERROR', 'resource': 'NvidiaL4', 'gpus': [{'name':'NVIDIA L4','memory_total_mib':23034}] * 4, 'internet_enabled': False, 'model_generation_started': False, 'tasks_generated': 0, 'error': json.loads(error_path.read_text())['error'], 'setup_error_artifact': str(error_path.relative_to(exp)), 'failure_kind': 'input_deployment', 'counts_as_performance_result': False}
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + '\n')
log = exp / 'SESSION_NOTES.md'
with log.open('a') as out:
    out.write('''\n### 2026-10-14: version 1の起動失敗と接続修復\n\n- 両kernelのversion 1 pushが成功し、pullで同じcanonical idとNvidiaL4・internet無効・コンペ接続を確認した。live logsは一時500、status APIは両方ERROR。終了後の保存ログとoutputを取得した。\n- 両実機はNVIDIA L4×4、各23034 MiB。Python 3.12。`install_offline_wheels`がvLLMの元wheelの欠損/内容不一致で停止し、モデル・課題生成は0件。失敗証拠はmetrics.execution_runsと取得outputを参照。\n- exp001の過去記録にも、dataset_sourcesのversion指定で旧版を固定できなかった記録があった。exp003で使用した `kentookumura/exp002-gemma4-wheelhouse-v29` の接続を当初引き継げていなかったため、同じ保存済みwheel内容を供給するこのdatasetへ変更する。元wheelの全SHA、生成設定、評価条件は保持する。\n- 同じexp003のmount名解決関数を自己完結Notebookへ移し、configured pathが見つからない場合だけmarkerを一意に探す。内容のSHA照合は引き続き必須とする。\n- 新しい解析条件や性能予備実験は追加せず、同じ2条件をversion 2で再実行する。課題を開始する前の失敗なので初回attemptはまだ存在しない。\n''')
contract = exp / 'requirements.md'
with contract.open('a') as out:
    out.write('''\n### version 1後の接続修復\n\n公式datasetのversion指定が実機へ反映されず元vLLM wheelの検査で停止したため、exp003で使った保存済み元wheelhouseへ接続を変更する。wheel内容・モデル・エージェント・生成制限・採点を維持する。mount名は既存のmarker照合で解決し、SHAの不一致・曖昧なmountは拒否する。課題生成0件の環境失敗を性能値に混在させない。\n''')
print('Repaired the original wheelhouse deployment; retained zero-task v1 failures')
