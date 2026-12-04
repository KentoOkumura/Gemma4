"""Audit version-pinned small training evidence; never download model/checkpoint weights."""

import argparse
import hashlib
import json
import math
from pathlib import PurePosixPath

import requests
import run_training_20261030 as first
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
from training_retry_control_20261030 import paths

SMALL_FILES = {
    "runtime.json",
    "exp005_contract.json",
    "epoch_complete.json",
    "first_update.json",
    "adapter_manifest.json",
    "adapter_config.json",
    "resume_required.json",
}
PREFIX = "artifacts/training/"
MAX_BYTES = 2 * 1024 * 1024


def inventory(job):
    api = KaggleApi()
    api.authenticate()
    owner, slug = job["kernel"].split("/")
    files, tokens = {}, set()
    token = None
    with api.build_kaggle_client() as client:
        for _ in range(100):
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = owner, slug
            request.version_label = f"v{job['version']}"
            request.page_size = 100
            if token:
                request.page_token = token
            response = first.read_with_deadline(
                lambda request=request: (
                    client.kernels.kernels_api_client.list_kernel_session_output(request)
                ),
                60,
            )
            for item in response.files or []:
                name = item.file_name
                if name in files:
                    raise ValueError("Duplicate output name")
                files[name] = item.url
            token = response.next_page_token
            if not token:
                return files
            if token in tokens:
                raise ValueError("Repeated output page")
            tokens.add(token)
    raise ValueError("Output inventory exceeds bounded page limit")


def small_json(url, name, directory):
    if name not in SMALL_FILES or PurePosixPath(name).name != name:
        raise ValueError("Refusing non-evidence download")
    # Never print or persist signed URLs, including through request exceptions.
    try:
        with requests.get(url, timeout=(15, 60), stream=True) as response:
            if response.status_code != 200:
                raise ValueError(f"Evidence HTTP status {response.status_code}")
            data = bytearray()
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                if len(data) > MAX_BYTES:
                    raise ValueError("Evidence exceeds 2 MiB limit")
    except requests.RequestException as error:
        raise RuntimeError(f"Evidence transport failed: {type(error).__name__}") from None
    value = json.loads(data)
    path = directory / name
    path.write_bytes(data)
    return value


def audit(values, files, plan, directory):
    if "resume_required.json" in values:
        partial = values["resume_required.json"]
        assert partial["epoch_complete"] is False
        return dict(complete=False, resume_required=True, progress=partial)
    expected = SMALL_FILES - {"resume_required.json"}
    assert expected <= values.keys(), f"Missing evidence: {sorted(expected - values.keys())}"
    assert first.sha(first.EXP / "config.yaml") == plan["config_sha256"], "Local config changed"
    configured_training = first.execution.config()["training"]
    runtime, completion, manifest, contract = (
        values[name]
        for name in (
            "runtime.json",
            "epoch_complete.json",
            "adapter_manifest.json",
            "exp005_contract.json",
        )
    )
    examples = plan["training_examples"]
    training = contract["contract"]["training"]
    steps = math.ceil(examples / training["effective_batch"])
    assert runtime["real_examples"] == examples == 2047
    assert runtime["padded_examples"] == steps * training["effective_batch"] - examples
    assert runtime["optimizer_steps"] == completion["optimizer_steps"] == steps == 128
    assert math.isclose(completion["epoch"], training["epochs"]) and training["epochs"] == 1
    assert completion["first_update_verified"] is True
    assert completion["max_backward_length"] == training["max_tokens"] == 8192
    losses = completion["finite_logged_losses"]
    assert losses and all(math.isfinite(loss) for loss in losses)
    update = values["first_update.json"]
    for name in ("gradient_squared_norm", "parameter_squared_delta", "trainable_parameters"):
        assert math.isfinite(update[name]) and update[name] > 0
    rates = update["learning_rates"]
    assert rates and all(math.isfinite(rate) and rate > 0 for rate in rates)
    assert isinstance(update["optimizer_step"], int) and 1 <= update["optimizer_step"] <= steps
    # Operational resume paths are deliberately excluded from the scientific contract.
    # Use the launch-pinned config to distinguish the first run from a continuation.
    if not configured_training.get("resume_from"):
        initial_zero = training["warmup_ratio"] > 0
        assert update["initial_zero_lr_steps"] == ([1] if initial_zero else [])
        assert update["optimizer_step"] == (2 if initial_zero else 1)
    else:
        assert update["initial_zero_lr_steps"] == []
        assert update["optimizer_step"] > 1
    assert manifest["epoch_complete"] is True and manifest["reload_verified"] is True
    assert manifest["training"] == {"epoch_complete": True, **completion}
    assert manifest["contract_sha256"] == first.sha(directory / "exp005_contract.json")
    assert (
        contract["sha256"]
        == hashlib.sha256(json.dumps(contract["contract"], sort_keys=True).encode()).hexdigest()
    )
    assert contract["contract"]["source_sha256"] == plan["source_sha256"]
    assert runtime["model_manifest"] == contract["contract"]["model"]
    assert runtime["wheel_manifest"] == contract["contract"]["wheel_manifest"]
    assert runtime["versions"] == training["versions"]
    profile = training["profiles"][training["profile"]]
    assert len(runtime["gpus"]) == profile["world_size"]
    assert all(
        profile["gpu_name"] in gpu["name"] and gpu["memory_mib"] >= profile["minimum_memory_mib"]
        for gpu in runtime["gpus"]
    )
    adapter = values["adapter_config.json"]
    assert adapter["peft_type"] == "LORA"
    for actual, expected_key in (
        ("r", "rank"),
        ("lora_alpha", "alpha"),
        ("lora_dropout", "dropout"),
        ("target_modules", "target_modules"),
    ):
        assert adapter[actual] == training[expected_key]
    assert set(manifest["files"]) == {"adapter_model.safetensors", "adapter_config.json"}
    for name, digest in manifest["files"].items():
        assert PREFIX + name in files
        assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
    assert manifest["files"]["adapter_config.json"] == first.sha(directory / "adapter_config.json")
    expected_training = dict(configured_training, real_example_count=examples)
    for operational in ("resume_from", "job_deadline_unix"):
        expected_training.pop(operational, None)
    assert training == expected_training, "Published training contract changed"
    return dict(
        complete=True,
        resume_required=False,
        optimizer_steps=steps,
        epochs=completion["epoch"],
        training_examples=examples,
        dev_examples=plan["dev_examples"],
        first_update_verified=True,
        finite_loss_count=len(losses),
        adapter_roundtrip_verified_on_kaggle=True,
        adapter_files=manifest["files"],
        weight_bodies_downloaded=False,
        serving_probability_check=manifest["serving_probability_check"],
    )


def main(version):
    state, plan_path = paths(version)
    job, plan = first.load(state), first.load(plan_path)
    remote = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert remote["matches_latest_version"] and remote["latest_version"] == version
    if remote["version_status"]["status"] != "COMPLETE":
        print(
            json.dumps(
                dict(
                    version=version,
                    at_jst=first.now(),
                    complete=False,
                    remote_status=remote["version_status"]["status"],
                )
            )
        )
        return
    directory = first.ART / f"training_v{version}_completion_evidence_20261030"
    directory.mkdir(exist_ok=True)
    files = inventory(job)
    values = {
        name: small_json(files[PREFIX + name], name, directory)
        for name in sorted(SMALL_FILES)
        if PREFIX + name in files
    }
    after = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert after["matches_latest_version"] and after["version_status"]["status"] == "COMPLETE"
    result = dict(
        at_jst=first.now(),
        kernel=job["kernel"],
        version=version,
        remote=after,
        output_file_names=sorted(files),
        evidence={
            name: dict(path=str(directory / name), sha256=first.sha(directory / name))
            for name in values
        },
        verification=audit(values, files, plan, directory),
    )
    first.execution.save(directory / "verification.json", result)
    print(json.dumps(dict(version=version, at_jst=result["at_jst"], **result["verification"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", type=int, required=True)
    main(parser.parse_args().version)
