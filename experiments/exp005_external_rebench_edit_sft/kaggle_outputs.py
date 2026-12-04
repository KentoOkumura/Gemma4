"""Stream experiment output artifacts without loading large wheels into RAM."""

import json
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests


class ArtifactsNotReady(RuntimeError):
    pass


def list_output_page(service, request, policy):
    """Throttle read-only pagination and retry the same page after transient errors."""
    if policy is None:
        return service.list_kernel_session_output(request)
    for attempt in range(policy["max_attempts"]):
        time.sleep(policy["min_interval_seconds"])
        try:
            return service.list_kernel_session_output(request)
        except requests.HTTPError as error:
            response = error.response
            status = response.status_code if response is not None else None
            if status not in {429, 500, 502, 503, 504} or attempt + 1 == policy["max_attempts"]:
                raise
            delay = min(policy["retry_base_seconds"] * 2**attempt, policy["retry_max_seconds"])
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    seconds = float(retry_after)
                except ValueError:
                    try:
                        seconds = (
                            parsedate_to_datetime(retry_after) - datetime.now(UTC)
                        ).total_seconds()
                    except (TypeError, ValueError, OverflowError):
                        seconds = 0
                delay = max(delay, seconds)
            print(
                json.dumps(
                    {
                        "stage": "output_listing_retry",
                        "http_status": status,
                        "attempt": attempt + 1,
                        "wait_seconds": delay,
                    }
                ),
                flush=True,
            )
            time.sleep(delay)
    raise ValueError("Output listing max_attempts must be positive")


def download_artifacts(
    kernel,
    destination,
    *,
    required_files=(),
    selected_files=None,
    listing_policy=None,
    version=None,
):
    from kaggle.api.kaggle_api_extended import ApiListKernelSessionOutputRequest, KaggleApi
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    api = KaggleApi()
    api.authenticate()
    owner, slug = kernel.split("/")
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    selected = None if selected_files is None else set(selected_files)
    if selected is not None and (not selected or not set(required_files) <= selected):
        raise ValueError("Selected files must include every required artifact")
    marker = "artifacts_download_complete" if selected is None else "selected_artifacts_complete"
    (destination / marker).unlink(missing_ok=True)
    session = requests.Session()
    session.mount(
        "https://",
        HTTPAdapter(
            max_retries=Retry(total=5, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
        ),
    )
    token, count, received = None, 0, set()
    with api.build_kaggle_client() as client:
        while True:
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = owner, slug
            if version is not None:
                request.version_label = f"v{version}"
            api._set_paging(request, 200, token)
            response = list_output_page(client.kernels.kernels_api_client, request, listing_policy)
            for item in response.files or []:
                if not item.file_name.startswith("artifacts/"):
                    continue
                if selected is not None and item.file_name not in selected:
                    continue
                output = (destination / item.file_name).resolve()
                if not output.is_relative_to(destination):
                    raise ValueError("Kaggle output path escaped the destination")
                output.parent.mkdir(parents=True, exist_ok=True)
                temporary = output.with_name(output.name + ".part")
                try:
                    with session.get(item.url, stream=True, timeout=(30, 120)) as download:
                        download.raise_for_status()
                        with temporary.open("wb") as stream:
                            for chunk in download.iter_content(chunk_size=1024 * 1024):
                                stream.write(chunk)
                except requests.RequestException as error:
                    raise RuntimeError(
                        "Kaggle artifact download failed: " + type(error).__name__
                    ) from None
                temporary.replace(output)
                count += 1
                received.add(item.file_name)
            if selected is not None and selected <= received:
                break
            token = response.next_page_token
            if not token:
                break
    if (
        not count
        or not set(required_files) <= received
        or (selected is not None and not selected <= received)
    ):
        raise ArtifactsNotReady("Kaggle has not published the required artifacts: " + kernel)
    (destination / marker).write_text("complete\n")
