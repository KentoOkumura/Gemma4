"""Register one private, byte-verified tokenizer-only input; never retry uncertain creation."""
import hashlib
import json
import shutil
import time
import requests

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest
import run_corpus_parallel_20261023 as chain
from dataset_registration import create_private_dataset

ART = chain.ART
SOURCE = ART / 'tokenizer_input_20261023'
DIRECTORY = ART / 'teacher_tokenizer_dataset_20261023'
REPORT = ART / 'teacher_tokenizer_dataset_registration_20261023.json'
IDENTIFIER = 'kentookumura/exp005-teacher-tokenizers-v2'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest = json.loads((SOURCE / 'tokenizer_manifest.json').read_text())
    assert manifest['total_bytes'] == 64401927
    DIRECTORY.mkdir(exist_ok=True)
    for relative, entry in manifest['files'].items():
        source = SOURCE / relative
        assert source.stat().st_size == entry['bytes'] and sha(source) == entry['sha256']
        shutil.copyfile(source, DIRECTORY / relative.replace('/', '__'))
    shutil.copyfile(SOURCE / 'tokenizer_manifest.json', DIRECTORY / 'tokenizer_manifest.json')
    (DIRECTORY / 'README.txt').write_text(
        'Private tokenizer-only input for exp005 teacher generation. No model weights.\n'
        'Files copied byte-for-byte from the pinned Kaggle model versions in tokenizer_manifest.json.\n'
        'Original Gemma terms apply: https://ai.google.dev/gemma/terms\n'
        'This transport does not change the source license. Training and serving tokenizer checks remain enabled.\n'
    )
    chain.repair.execution.save(DIRECTORY / 'dataset-metadata.json', {
        'id': IDENTIFIER, 'title': 'Exp005 teacher tokenizers from pinned model v2',
        'licenses': [{'name': 'other'}],
    })
    report = json.loads(REPORT.read_text()) if REPORT.exists() else {
        'dataset': IDENTIFIER, 'create_calls': 0,
        'authorization': '2026-10-23 user requested repair of model input connection for worker005; keep other four unchanged.',
        'source_manifest_sha256': sha(SOURCE / 'tokenizer_manifest.json'),
        'source_models': manifest['models'], 'total_tokenizer_bytes': manifest['total_bytes'],
    }
    api = KaggleApi(); api.authenticate()
    rows = api.dataset_list(mine=True, search=IDENTIFIER.split('/')[1])
    exists = any(row and row.ref == IDENTIFIER for row in rows)
    if not exists and not report.get('accepted'):
        assert report['create_calls'] == 0, 'Uncertain earlier creation; inspect remote state, do not recreate'
        report.update(create_calls=1, started_at_jst=chain.now())
        chain.repair.execution.save(REPORT, report)
        result = create_private_dataset(api, DIRECTORY)
        report.update(accepted=result['status'].lower() == 'ok')
        chain.repair.execution.save(REPORT, report)
    status = 'pending'
    for _ in range(4):
        try:
            status = api.dataset_status(IDENTIFIER)
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code not in {403, 404, 429, 500, 502, 503, 504}:
                raise
            report['last_status_http'] = error.response.status_code
            chain.repair.execution.save(REPORT, report)
            time.sleep(10)
            continue
        if status == 'ready':
            break
        assert status not in ('error', 'failed')
        time.sleep(10)
    assert status == 'ready', 'Dataset still processing; inspect, do not recreate'
    row = next(row for row in api.dataset_list(mine=True, search=IDENTIFIER.split('/')[1]) if row and row.ref == IDENTIFIER)
    assert row.is_private and row.current_version_number == 1
    expected = {path.name: path for path in DIRECTORY.iterdir() if path.name != 'dataset-metadata.json'}
    listing = api.dataset_list_files(IDENTIFIER + '/1', page_size=100)
    assert not listing.error_message and not listing.next_page_token
    assert {p.name: p.total_bytes for p in listing.dataset_files if p} == {name: p.stat().st_size for name, p in expected.items()}
    checked = {}
    with api.build_kaggle_client() as client:
        for name, path in expected.items():
            request = ApiDownloadDatasetRequest()
            request.owner_slug, request.dataset_slug = IDENTIFIER.split('/')
            request.dataset_version_number, request.file_name = 1, name
            response = client.datasets.dataset_api_client.download_dataset(request)
            digest = hashlib.sha256(); size = 0
            try:
                response.raise_for_status()
                for chunk in response.iter_content(65536):
                    size += len(chunk)
                    assert size <= path.stat().st_size, 'Unexpected download size'
                    digest.update(chunk)
            finally:
                response.close()
            assert size == path.stat().st_size and digest.hexdigest() == sha(path)
            checked[name] = {'bytes': size, 'sha256': digest.hexdigest()}
            print(json.dumps({'verified_file': name, 'bytes': size}), flush=True)
    report.update(ready=True, private=True, version=1, files=checked, verified_at_jst=chain.now())
    chain.repair.execution.save(REPORT, report)
    print(json.dumps({'dataset': IDENTIFIER, 'ready': True, 'private': True, 'files_verified': len(checked)}), flush=True)


if __name__ == '__main__':
    main()
