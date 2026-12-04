"""Read output publication counts without exposing artifact URLs."""

import json

from kaggle.api.kaggle_api_extended import ApiListKernelSessionOutputRequest, KaggleApi

api = KaggleApi()
api.authenticate()
with api.build_kaggle_client() as client:
    for slug in ("exp005-external-rebench-edit-sft-build", "exp005-external-rebench-edit-sft-metadata-001", "exp005-external-rebench-edit-sft-files-audit"):
        token, count, pages, sample = None, 0, 0, []
        while True:
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = "kentookumura", slug
            api._set_paging(request, 200, token)
            response = client.kernels.kernels_api_client.list_kernel_session_output(request)
            items = response.files or []
            count += len(items)
            pages += 1
            if len(sample) < 4:
                sample.extend(item.file_name for item in items[:4])
            token = response.next_page_token
            if not token:
                break
        print(json.dumps({"kernel": slug, "files": count, "pages": pages, "sample": sample[:4]}), flush=True)
