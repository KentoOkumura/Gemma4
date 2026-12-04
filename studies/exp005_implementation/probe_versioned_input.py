"""Check versioned Notebook input references with an isolated private Quick Save.

Requests Quick Save only; never targets production jobs or downloads output bodies.
Quick Save is still subject to server-side session limits.
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
    ApiSaveKernelRequest,
)
from kagglesdk.kernels.types.kernels_enums import KernelExecutionType


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version-suffix", choices=("8", "v8", "none"), required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    artifacts = root / "experiments/exp005_external_rebench_edit_sft/artifacts"
    destination = artifacts / "versioned_input_probe"
    destination.mkdir(exist_ok=True)
    source = "kentookumura/exp005-external-rebench-edit-sft-deps-worker-001"
    if args.version_suffix != "none":
        source += "/" + args.version_suffix
    owner = "kentookumura"
    slug = "exp005-versioned-input-probe"
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}
        },
        "cells": [
            {
                "cell_type": "code",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": "print('Input-reference validation only; no experiment code.')",
            }
        ],
    }
    request = ApiSaveKernelRequest()
    request.slug = f"{owner}/{slug}"
    request.new_title = "exp005 versioned input probe"
    request.text = json.dumps(notebook)
    request.language = "python"
    request.kernel_type = "notebook"
    request.is_private = True
    request.enable_gpu = False
    request.enable_tpu = False
    request.enable_internet = False
    request.kernel_execution_type = KernelExecutionType.QUICK_SAVE
    request.kernel_data_sources = [source]
    report = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "probe_kernel": request.slug,
        "operation": "QuickSave",
        "requested_source": source,
        "executed": False,
    }
    (destination / "probe.ipynb").write_text(json.dumps(notebook, indent=2) + "\n")
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        service = client.kernels.kernels_api_client
        report["save_response"] = service.save_kernel(request).to_dict()
        if not report["save_response"].get("error"):
            get = ApiGetKernelRequest()
            get.user_name, get.kernel_slug = owner, slug
            try:
                response = service.get_kernel(get)
                report["returned_metadata"] = response.metadata.to_dict()
                blob = json.loads(response.blob.source)
                report["returned_notebook_metadata"] = blob.get("metadata", {})
            except requests.RequestException as error:
                report["readback_error"] = error_summary(error)
            status = ApiGetKernelSessionStatusRequest()
            status.user_name, status.kernel_slug = owner, slug
            try:
                report["status"] = service.get_kernel_session_status(status).to_dict()
            except requests.RequestException as error:
                report["status_error"] = error_summary(error)
    output = destination / f"source_{args.version_suffix}.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


def error_summary(error):
    response = getattr(error, "response", None)
    return {
        "error_type": type(error).__name__,
        "http_status": response.status_code if response is not None else None,
    }


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as error:
        print(json.dumps(error_summary(error)))
        raise SystemExit(1) from None
