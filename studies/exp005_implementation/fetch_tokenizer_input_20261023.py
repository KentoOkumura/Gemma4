"""Fetch only four tokenizer metadata files per fixed model version, bounded at 70 MB total."""
import hashlib
import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.models.types.model_api_service import ApiDownloadModelInstanceVersionRequest, ModelFramework
import run_environment_repair as repair

ART = repair.execution.ARTIFACTS
DIRECTORY = ART / 'tokenizer_input_20261023'
ALLOWED = {'chat_template.jinja', 'config.json', 'tokenizer.json', 'tokenizer_config.json'}
inventory = json.loads((ART / 'tokenizer_source_inventory_20261023.json').read_text())
assert sum(row['selected_bytes'] for row in inventory['models']) < 70_000_000
api = KaggleApi(); api.authenticate()
manifest = {'schema_version': 1, 'models': {}, 'files': {}}
for role, model in zip(('training', 'serving'), inventory['models'], strict=True):
    owner, slug, framework, variant, version = model['model'].split('/')
    assert version == '2' and {row['name'] for row in model['selected_files']} == ALLOWED
    manifest['models'][role] = model['model']
    for row in model['selected_files']:
        path = DIRECTORY / role / row['name']
        path.parent.mkdir(parents=True, exist_ok=True)
        request = ApiDownloadModelInstanceVersionRequest()
        request.owner_slug, request.model_slug = owner, slug
        request.framework = api.lookup_enum(ModelFramework, ModelFramework.MODEL_FRAMEWORK_API, framework)
        request.instance_slug, request.version_number, request.path = variant, int(version), row['name']
        temporary = path.with_suffix(path.suffix + '.partial')
        digest = hashlib.sha256(); size = 0
        with api.build_kaggle_client() as client:
            response = client.models.model_api_client.download_model_instance_version(request)
            try:
                response.raise_for_status()
                with temporary.open('wb') as stream:
                    for chunk in response.iter_content(65536):
                        size += len(chunk)
                        if size > row['size']:
                            raise ValueError('Model single-file response exceeds exact inventoried size')
                        digest.update(chunk); stream.write(chunk)
            finally:
                response.close()
        assert size == row['size']
        temporary.replace(path)
        manifest['files'][f'{role}/{row["name"]}'] = {'bytes': size, 'sha256': digest.hexdigest()}
        print(json.dumps({'stage':'tokenizer_file_verified','role':role,'name':row['name'],'bytes':size,'sha256':digest.hexdigest()}), flush=True)
assert manifest['files']['training/tokenizer.json']['sha256'] == manifest['files']['serving/tokenizer.json']['sha256']
assert manifest['files']['training/chat_template.jinja']['sha256'] == manifest['files']['serving/chat_template.jinja']['sha256']
left = json.loads((DIRECTORY / 'training/tokenizer_config.json').read_text())
right = json.loads((DIRECTORY / 'serving/tokenizer_config.json').read_text())
manifest['tokenizer_config_differences'] = {key: {'training': left.get(key), 'serving': right.get(key)}
    for key in sorted(set(left) | set(right)) if left.get(key) != right.get(key)}
manifest['total_bytes'] = sum(row['bytes'] for row in manifest['files'].values())
repair.execution.save(DIRECTORY / 'tokenizer_manifest.json', manifest)
print(json.dumps({'manifest':str(DIRECTORY/'tokenizer_manifest.json'), 'total_bytes':manifest['total_bytes'],
                  'tokenizer_config_differences':manifest['tokenizer_config_differences']}, ensure_ascii=False))
