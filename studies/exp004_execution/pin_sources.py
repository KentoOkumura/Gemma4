from pathlib import Path
import yaml

exp = Path.cwd() / 'experiments/exp004_budget_control_local_edit'
p = exp / 'config.yaml'
c = yaml.safe_load(p.read_text())
versions = {'kentookumura/gemma4-exp001-evaluation-wheels': '5', 'kentookumura/gemma4-exp001-environment-audit': '1'}
for kind in ('control', 'inference'):
    c['runtime']['kaggle'][kind]['dataset_sources'] = [f'{s}/{versions[s]}' if s in versions else s for s in c['runtime']['kaggle'][kind]['dataset_sources']]
p.write_text(yaml.safe_dump(c, allow_unicode=True, sort_keys=False, width=1000))
print('Pinned all preflight-verified dataset versions')
