"""List fixed model versions and small tokenizer files; never download model weights."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair

config = repair.execution.config()
models = config['runtime']['kaggle']['data_worker_005']['model_sources']
api = KaggleApi(); api.authenticate()
rows = []
for model in models:
    result = api.model_instance_version_files(model, page_size=200)
    data = result.to_dict()
    assert not data.get('nextPageToken'), 'Inspect further metadata pages before selecting files'
    files = data.get('files', [])
    selected = [f for f in files if f['name'] in {'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja',
                'special_tokens_map.json', 'added_tokens.json', 'tokenizer.model', 'config.json'}]
    rows.append({'model': model, 'file_count': len(files), 'total_model_bytes': sum(f['size'] for f in files),
                 'selected_files': selected, 'selected_bytes': sum(f['size'] for f in selected)})
report = {'at_jst': datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(), 'models': rows}
path = repair.execution.ARTIFACTS / 'tokenizer_source_inventory_20261023.json'
repair.execution.save(path, report)
print(json.dumps(report, ensure_ascii=False, indent=2))
