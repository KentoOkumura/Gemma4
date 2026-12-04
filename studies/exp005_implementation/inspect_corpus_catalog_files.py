"""Read catalog Dataset file names and sizes only."""
import json
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi

api = KaggleApi(); api.authenticate()
ref = 'kentookumura/exp005-corpus-v4-catalog-20261022'
listing = api.dataset_list_files(ref+'/1',page_size=100)
report = {'files':[{'name':p.name,'bytes':p.total_bytes} for p in listing.dataset_files if p],
          'status':api.dataset_status(ref),'error':listing.error_message}
Path('experiments/exp005_external_rebench_edit_sft/artifacts/corpus_catalog_remote_files_20261022.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
