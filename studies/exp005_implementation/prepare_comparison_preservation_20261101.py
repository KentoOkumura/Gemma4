"""Collect v1 output URLs as private local artifacts; no output bodies downloaded."""

import json
import time
import zlib

import run_comparison_20261031 as run
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

DIRECTORY = run.ART / "comparison_preservation_v1_20261101"
KIND = "comparison_saved_v1"
KERNEL = "kentookumura/exp005-comparison-saved-v1"


def main():
    DIRECTORY.mkdir(exist_ok=True)
    assert not (DIRECTORY / "run.json").exists(), "Already dispatched"
    job = run.load(run.STATE)
    before = run.read_with_deadline(lambda: run.inspect(job), 90)
    assert before["matches_latest_version"] and before["version_status"]["status"] == "ERROR"
    evidence = run.ART / "comparison_v1_evidence_20261101"
    expected = run.load(evidence / "comparison_sha256.json")
    expected.update(
        {
            name: run.sha(evidence / name)
            for name in ("comparison_sha256.json", "paired_results.json")
        }
    )
    files, token = {}, None
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        for page in range(100):
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = job["kernel"].split("/")
            request.version_label, request.page_size = "v1", 200
            if token:
                request.page_token = token
            response = run.read_with_deadline(
                lambda request=request: (
                    client.kernels.kernels_api_client.list_kernel_session_output(request)
                ),
                90,
            )
            for item in response.files or []:
                prefix = "artifacts/comparison/"
                if not item.file_name.startswith(prefix):
                    continue
                name = item.file_name.removeprefix(prefix)
                if name in expected or name == "vllm.log":
                    files[name] = dict(url=item.url)
                    if name in expected:
                        files[name]["sha256"] = expected[name]
            print(json.dumps(dict(page=page + 1, files=len(files))), flush=True)
            if set(expected) <= files.keys() and "vllm.log" in files:
                break
            token = response.next_page_token
            if not token:
                break
            time.sleep(2)
    assert set(expected) <= files.keys() and "vllm.log" in files
    after = run.read_with_deadline(lambda: run.inspect(job), 90)
    assert after["matches_latest_version"] and after["version_status"]["status"] == "ERROR"
    plan = dict(
        source_kernel=job["kernel"],
        source_version=1,
        source_sha256=job["package"]["source_sha256"],
        checksum_sha256=run.sha(evidence / "comparison_sha256.json"),
        manifest_sha256=run.sha(evidence / "comparison_manifest.json"),
        files={name: {k: v for k, v in item.items() if k != "url"} for name, item in files.items()},
        sealed_files=2108,
        expected_records={"base/public": 129, "base/external": 18},
        authorization="保存出力をKaggle上で全ファイル検証し、147課題を引き継いで修正版v2で残り187課題を再開",
    )
    run.execution.save(DIRECTORY / "plan.json", plan)
    catalog = DIRECTORY / "catalog.json"
    catalog.write_text(json.dumps({name: item["url"] for name, item in files.items()}))
    catalog.chmod(0o600)
    compressed = zlib.compress(catalog.read_bytes(), 9)
    print(json.dumps(dict(files=len(files), catalog_compressed_bytes=len(compressed))))


if __name__ == "__main__":
    main()
