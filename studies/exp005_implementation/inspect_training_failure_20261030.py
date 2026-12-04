"""Inspect terminal version-pinned training logs and small diagnostic JSON only."""

import argparse
import json

import requests
import run_training_20261030 as first
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
from training_retry_control_20261030 import paths
from verify_training_completion_20261030 import PREFIX, SMALL_FILES, inventory, small_json


def main(version):
    job = first.load(paths(version)[0])
    observed = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert observed["matches_latest_version"]
    assert observed["version_status"]["status"] in {"ERROR", "CANCEL_ACKNOWLEDGED"}
    out = first.ART / f"training_v{version}_failure_20261030"
    out.mkdir(exist_ok=True)
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        request = ApiListKernelSessionOutputRequest()
        request.user_name, request.kernel_slug = job["kernel"].split("/")
        request.version_label = f"v{version}"
        request.page_size = 20
        response = first.read_with_deadline(
            lambda: client.kernels.kernels_api_client.list_kernel_session_output(request), 60
        )
    raw = response.log
    assert len(raw.encode()) < 8 * 1024 * 1024, "Unexpectedly large saved log"
    (out / "saved.log").write_text(raw)
    try:
        rows = json.loads(raw)
        text = "".join(
            str(row.get("data", row.get("message", ""))) for row in rows if isinstance(row, dict)
        )
    except (json.JSONDecodeError, TypeError):
        text = raw
    (out / "saved.txt").write_text(text)
    files = inventory(job)
    small = {}
    for name in SMALL_FILES:
        if PREFIX + name in files:
            small[name] = small_json(files[PREFIX + name], name, out)
    if PREFIX + "debug.log" in files:
        try:
            with requests.get(files[PREFIX + "debug.log"], timeout=(15, 60), stream=True) as result:
                assert result.status_code == 200
                data = bytearray()
                for chunk in result.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 4 * 1024 * 1024:
                        raise ValueError("Diagnostic log exceeds 4 MiB limit")
        except requests.RequestException as error:
            raise RuntimeError(f"Diagnostic transport: {type(error).__name__}") from None
        (out / "debug.log").write_bytes(data)
    proof = dict(
        at_jst=first.now(),
        version=version,
        observation=observed,
        files=sorted(files),
        downloaded={
            path.name: dict(bytes=path.stat().st_size, sha256=first.sha(path))
            for path in out.iterdir()
            if path.is_file()
        },
        small_evidence=sorted(small),
    )
    first.execution.save(out / "inspection.json", proof)
    print(
        json.dumps(
            dict(
                at_jst=proof["at_jst"],
                version=version,
                status=observed["version_status"],
                file_count=len(files),
                small_evidence=sorted(small),
                path=str(out),
            )
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", type=int, required=True)
    main(parser.parse_args().version)
