"""Inspect latest preservation version after an uncertain SaveKernel response."""
import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from run_environment_repair import remote_state

api = KaggleApi()
api.authenticate()
report = remote_state(api, 'kentookumura/exp005-corpus-v4-preserve', 1)
target = Path('experiments/exp005_external_rebench_edit_sft/artifacts/corpus_dispatch_inspection_20261022.json')
target.write_text(json.dumps(report, indent=2)+'\n')
print(json.dumps(report, indent=2))
