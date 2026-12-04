"""Register and verify the explicitly authorized small private read-URL catalog."""
import hashlib
import gzip
import json
import time
import requests
from datetime import datetime
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest
import run_environment_repair as repair
from dataset_registration import create_private_dataset
from run_corpus_recovery_20261022 import ART, KIND, STATE, sha

with repair.execution.execution_lock(ART/'execution.lock'):
    state = json.loads(STATE.read_text())
    assert state['jobs'][KIND]['phase'] == 'dispatching'
    config = repair.execution.config()
    entry = config['external_data']['corpus_recovery']['transport']
    identifier = entry['dataset']
    assert identifier == 'kentookumura/exp005-corpus-v4-catalog-20261022'
    directory = ART/'private_transport/catalog_dataset'
    report_path = ART/'corpus_catalog_dataset_20261022.json'
    report = json.loads(report_path.read_text()) if report_path.exists() else {
        'dataset':identifier,'create_calls':0,
        'authorization':'2026-10-22 user explicitly approved: 非公開Datasetへの登録と続行を承認する; 3.7MB v4 read URLs to this exact private Dataset, preservation v2 once and verified data v5.'}
    compressed = directory/'corpus_v4_output_urls.json.gz'
    expanded = gzip.decompress(compressed.read_bytes())
    assert hashlib.sha256(expanded).hexdigest() == entry['catalog_sha256']
    api = KaggleApi(); api.authenticate()
    rows = api.dataset_list(mine=True,search=identifier.split('/')[1])
    exists = any(r and r.ref == identifier for r in rows)
    if not exists and not report.get('accepted'):
        assert report['create_calls'] == 0, 'Do not repeat an uncertain creation'
        report.update(create_calls=1,started_at_jst=datetime.now(ZoneInfo('Asia/Tokyo')).isoformat())
        repair.execution.save(report_path,report)
        result = create_private_dataset(api,directory)
        report['accepted'] = result['status'].lower() == 'ok'
        repair.execution.save(report_path,report)
    status = 'pending'
    for _ in range(12):
        try:
            status = api.dataset_status(identifier)
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code not in {403,404,429,500,502,503,504}:
                raise
            report['last_status_http'] = error.response.status_code
            repair.execution.save(report_path,report)
            time.sleep(10)
            continue
        if status == 'ready':
            break
        if status in ('error','failed'):
            raise RuntimeError('Catalog Dataset registration failed')
        time.sleep(10)
    assert status == 'ready', 'Dataset still processing; inspect, do not recreate'
    row = next(r for r in api.dataset_list(mine=True,search=identifier.split('/')[1]) if r and r.ref == identifier)
    assert row.is_private and row.current_version_number == 1
    listing = api.dataset_list_files(identifier+'/1',page_size=100)
    assert not listing.error_message and not listing.next_page_token
    expected = {entry['catalog_filename']:expanded,'input_manifest.json':(directory/'input_manifest.json').read_bytes()}
    local = {name:len(body) for name,body in expected.items()}
    assert {p.name:p.total_bytes for p in listing.dataset_files if p} == local
    checked = {}
    with api.build_kaggle_client() as client:
        for name,limit in local.items():
            request = ApiDownloadDatasetRequest()
            request.owner_slug,request.dataset_slug = identifier.split('/')
            request.dataset_version_number = 1; request.file_name = name
            response = client.datasets.dataset_api_client.download_dataset(request)
            h = hashlib.sha256(); size = 0
            try:
                for chunk in response.iter_content(65536):
                    size += len(chunk)
                    assert size <= limit, 'Unexpected Dataset download size'
                    h.update(chunk)
            finally:
                response.close()
            assert size == limit and h.hexdigest() == hashlib.sha256(expected[name]).hexdigest()
            checked[name] = {'bytes':size,'sha256':h.hexdigest()}
    report.update(ready=True,private=True,version=1,files=checked,verified_at_jst=datetime.now(ZoneInfo('Asia/Tokyo')).isoformat())
    repair.execution.save(report_path,report)
    print(json.dumps(report,ensure_ascii=False))
