"""Probe one small v4 checkpoint's read URL; never print or persist signed URLs."""
import json
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import requests
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
api = KaggleApi(); api.authenticate()
with api.build_kaggle_client() as client:
    request = ApiListKernelSessionOutputRequest()
    request.user_name = 'kentookumura'; request.kernel_slug = 'exp005-external-rebench-edit-sft-data'
    request.version_label = 'v4'; request.page_size = 100
    response = client.kernels.kernels_api_client.list_kernel_session_output(request)
    item = next(i for i in response.files if i.file_name.endswith('/issue_checkpoint.json'))
    parsed = urlsplit(item.url)
    report = {'file':item.file_name, 'url_host':parsed.hostname, 'https':parsed.scheme == 'https', 'query_keys':sorted(parse_qs(parsed.query))}
    with requests.get(item.url, stream=True, timeout=(15,30)) as download:
        report['http_status'] = download.status_code
        content = bytearray()
        if download.status_code == 200:
            for block in download.iter_content(4096):
                content.extend(block)
                if len(content)>100_000: raise ValueError('Checkpoint exceeded bound')
            checkpoint = json.loads(content)
            report.update(checkpoint_bytes=len(content), contract=checkpoint['contract'], declared_files=len(checkpoint['files']))
    Path('experiments/exp005_external_rebench_edit_sft/artifacts/corpus_transport_probe_20261022.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
