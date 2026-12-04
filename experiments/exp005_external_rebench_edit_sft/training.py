"""Offline Axolotl configuration and execution guards for one fixed LoRA run."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path


def validate_rows(rows, max_tokens):
    if not rows:
        raise ValueError("empty_training_split")
    for row in rows:
        ids, labels, mask = (row[key] for key in ("input_ids", "labels", "attention_mask"))
        if not (len(ids) == len(labels) == len(mask) <= max_tokens):
            raise ValueError("invalid_token_columns")
        if not any(label != -100 for label in labels[1:]):
            raise ValueError("no_supervised_tokens")
        if any(label not in (-100, token) for label, token in zip(labels, ids, strict=True)):
            raise ValueError("labels_do_not_match_tokens")


def pad_epoch(rows, batch, pad_id, seed):
    import random

    rows = [{key: row[key] for key in ("input_ids", "attention_mask", "labels")} for row in rows]
    random.Random(seed).shuffle(rows)
    real_count = len(rows)
    # Explicit masked dummies avoid Accelerate's repeated, loss-bearing padding samples.
    for _ in range((-len(rows)) % batch):
        rows.append(
            {"input_ids": [pad_id, pad_id], "attention_mask": [1, 1], "labels": [-100, -100]}
        )
    return rows, real_count


def check_training_hardware(profile):
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
        check=True,
        capture_output=True,
        text=True,
    )
    devices = []
    for line in result.stdout.splitlines():
        name, memory = line.rsplit(",", 1)
        devices.append({"name": name.strip(), "memory_mib": int(memory.strip())})
    if len(devices) != profile["world_size"] or any(
        profile["gpu_name"] not in device["name"]
        or device["memory_mib"] < profile["minimum_memory_mib"]
        for device in devices
    ):
        raise RuntimeError(f"Training hardware does not match fixed profile: {devices}")
    return devices


def verify_input_manifest(root, expected_revision=None, verification=None):
    root = Path(root)
    manifest = json.loads((root / "input_manifest.json").read_text())
    if expected_revision and manifest["revision"] != expected_revision:
        raise ValueError("input_revision_mismatch")
    for name, expected in manifest["files"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("manifest_path_traversal")
        if verification is not None:
            actual = verification.sha(path)
        else:
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"input_content_mismatch: {name}")
    return manifest


def resolve_training_corpus(config):
    """Resolve the pinned complete corpus under either Kaggle Notebook mount layout."""
    policy = config["training"].get("corpus_input")
    if policy is None:
        return Path(config["training"]["corpus_dir"])
    roots = {
        Path(p).resolve()
        for p in policy["input_dirs"]
        if (Path(p) / "input_manifest.json").is_file()
    }
    matched = []
    for root in roots:
        path = root / "input_manifest.json"
        if hashlib.sha256(path.read_bytes()).hexdigest() != policy["manifest_sha256"]:
            continue
        manifest = json.loads(path.read_text())
        if (
            manifest.get("execution_finished") is not True
            or manifest["processed_issues"] != policy["expected_issues"]
            or manifest["expected_issues"] != policy["expected_issues"]
            or manifest["revision"] != config["external_data"]["revision"]
        ):
            raise ValueError("training_corpus_incomplete_or_wrong_revision")
        matched.append(root)
    if len(matched) != 1:
        raise ValueError("training_corpus_manifest_missing_or_ambiguous")
    return matched[0]


def verify_tokenizers(training_dir, inference_dir):
    from transformers import AutoTokenizer

    trained, serving = [
        AutoTokenizer.from_pretrained(
            str(path), local_files_only=True, use_fast=True, trust_remote_code=False
        )
        for path in (training_dir, inference_dir)
    ]
    if (
        trained.get_vocab() != serving.get_vocab()
        or trained.all_special_ids != serving.all_special_ids
    ):
        raise ValueError("training_serving_tokenizer_mismatch")
    if not serving.chat_template:
        raise ValueError("missing_parent_chat_template")
    return serving


def axolotl_config(config, profile_name, model_dir, tokenizer_dir, data_dir, output_dir):
    train = config["training"]
    profile = train["profiles"][profile_name]
    result = {
        "base_model": str(model_dir),
        "tokenizer_config": str(tokenizer_dir),
        "trust_remote_code": False,
        "strict": True,
        "plugins": [
            "axolotl.integrations.cut_cross_entropy.CutCrossEntropyPlugin",
            "exp005_training_plugin.EditSFTPlugin",
        ],
        "cut_cross_entropy": True,
        "gemma4_hybrid_attn_impl": True,
        "attn_implementation": "flash_attention_2",
        "bf16": True,
        "tf32": False,
        "load_in_4bit": False,
        "load_in_8bit": False,
        "adapter": "lora",
        "lora_r": train["rank"],
        "lora_alpha": train["alpha"],
        "lora_dropout": train["dropout"],
        "lora_bias": "none",
        "lora_target_modules": train["target_modules"],
        "datasets": [{"path": str(data_dir), "type": None, "split": "train"}],
        "dataset_prepared_path": str(Path(output_dir) / "prepared_cache"),
        "val_set_size": 0,
        "sequence_len": train["max_tokens"],
        "sample_packing": False,
        "pad_to_sequence_len": False,
        "micro_batch_size": 1,
        "gradient_accumulation_steps": profile["accumulation"],
        "num_epochs": train["epochs"],
        "optimizer": "adamw_torch",
        "adam_beta1": train["betas"][0],
        "adam_beta2": train["betas"][1],
        "adam_epsilon": train["epsilon"],
        "learning_rate": train["learning_rate"],
        "weight_decay": train["weight_decay"],
        "lr_scheduler": "cosine",
        "warmup_ratio": train["warmup_ratio"],
        "max_grad_norm": train["max_grad_norm"],
        "gradient_checkpointing": True,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
        "activation_offloading": True,
        "seed": train["seed"],
        "dataloader_drop_last": False,
        "dataloader_num_workers": 0,
        "save_steps": train["save_steps"],
        "save_only_model": False,
        "save_safetensors": True,
        "save_strategy": "steps",
        "logging_steps": 1,
        "eval_strategy": "no",
        "output_dir": str(output_dir),
        "auto_resume_from_checkpoints": False,
        "accelerator_config": {"gradient_accumulation_kwargs": {"sync_each_batch": True}},
    }
    if profile["fsdp2"]:
        result.update(
            fsdp_version=2,
            fsdp_config={
                "offload_params": True,
                "cpu_ram_efficient_loading": True,
                "sync_module_states": True,
                "auto_wrap_policy": "TRANSFORMER_BASED_WRAP",
                "transformer_layer_cls_to_wrap": "Gemma4TextDecoderLayer",
                "state_dict_type": "SHARDED_STATE_DICT",
                "final_state_dict_type": "FULL_STATE_DICT",
                "reshard_after_forward": True,
            },
        )
    return result


def install_training_wheels(config):
    root = Path(config["training"]["wheelhouse_dir"])
    expected_sha = config["training"].get("wheel_manifest_sha256")
    if (
        expected_sha
        and hashlib.sha256((root / "input_manifest.json").read_bytes()).hexdigest() != expected_sha
    ):
        raise ValueError("training_wheel_manifest_mismatch")
    manifest = verify_input_manifest(root)
    if manifest["git_revisions"] != config["training"]["git_revisions"]:
        raise ValueError("training_build_provenance_mismatch")
    wheels = [str(root / name) for name in manifest["files"] if name.endswith(".whl")]
    if not wheels:
        raise FileNotFoundError("No training wheels in verified bundle")
    supplement = verify_training_dependency_supplement(config, verify_installed=False)
    extra_wheels = [
        str(training_supplement_wheel_path(entry))
        for entry in supplement.get("wheels", {}).values()
    ]
    if {Path(name).name for name in extra_wheels} & set(manifest["files"]):
        raise ValueError("training_supplement_overrides_fixed_wheel")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--force-reinstall",
            *wheels,
            *extra_wheels,
        ],
        check=True,
    )
    importlib.invalidate_caches()
    verify_training_dependency_supplement(config)
    apply_training_dependency_repairs(config)
    return manifest


def training_supplement_wheel_path(entry):
    """Resolve exactly one pinned wheel across the explicit Kaggle mount layouts."""
    relative = Path(entry["file"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("training_supplement_path_escape")
    roots = [
        Path(p).resolve() for p in entry.get("input_dirs", [entry.get("input_dir", Path.cwd())])
    ]
    candidates = set()
    for root in roots:
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            raise ValueError("training_supplement_path_escape")
        if path.is_file():
            candidates.add(path)
    if len(candidates) > 1:
        raise ValueError("training_supplement_input_ambiguous")
    if not candidates:
        available = {
            str(root): sorted(p.name for p in root.iterdir())[:20]
            for root in roots
            if root.is_dir()
        }
        raise FileNotFoundError(
            f"training_supplement_input_missing: {relative}; roots={roots}; files={available}"
        )
    return candidates.pop()


def verify_training_dependency_supplement(config, verify_installed=True):
    """Verify the small offline additions and their installed dependency constraints."""
    import zipfile
    from email.parser import BytesParser

    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    policy = config["training"].get("dependency_supplement", {})
    if not policy:
        return {}
    wheels = policy["wheels"]
    required = policy["required_versions"]
    if not wheels or not set(wheels).issubset(required):
        raise ValueError("invalid_training_supplement_policy")
    constraints = []
    for name, entry in wheels.items():
        path = training_supplement_wheel_path(entry)
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError("training_supplement_wheel_mismatch")
        with zipfile.ZipFile(path) as archive:
            members = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
            if len(members) != 1:
                raise ValueError("training_supplement_metadata_mismatch")
            metadata = BytesParser().parsebytes(archive.read(members[0]))
        if (
            canonicalize_name(metadata["Name"]) != canonicalize_name(name)
            or metadata["Version"] != required[name]
            or entry["version"] != required[name]
        ):
            raise ValueError("training_supplement_version_mismatch")
        constraints.extend(metadata.get_all("Requires-Dist", []))
    observed = {}
    if verify_installed:
        for name, version in required.items():
            observed[name] = importlib.metadata.version(name)
            if observed[name] != version:
                raise ValueError("training_supplement_installed_version_mismatch: " + name)
        for constraint in constraints:
            req = Requirement(constraint)
            if (not req.marker or req.marker.evaluate({"extra": ""})) and (
                importlib.metadata.version(req.name) not in req.specifier
            ):
                raise ValueError("training_supplement_dependency_mismatch: " + str(req))
    return {"wheels": wheels, "versions": observed}


def verify_training_supplement_imports(config):
    """Load pinned modules, including their explicitly pinned CUDA build suffixes."""
    proof = verify_training_dependency_supplement(config)
    imported_versions = (
        config["training"].get("dependency_supplement", {}).get("import_versions", {})
    )
    for name, version in proof.get("versions", {}).items():
        module = importlib.import_module(name)
        if getattr(module, "__version__", None) != imported_versions.get(name, version):
            raise ValueError("training_supplement_import_version_mismatch: " + name)
    return proof


def verify_training_vision_runtime(config):
    """Exercise real CPU/CUDA NMS and the image decoder before model loading."""
    import io

    import torch
    import torchvision
    from PIL import Image

    expected_cuda = config["training"]["vision_runtime"]["cuda_version"]
    if torch.version.cuda != expected_cuda:
        raise ValueError("training_vision_cuda_version_mismatch")
    if not torchvision.extension._has_ops():
        raise RuntimeError("training_vision_native_ops_missing")
    if not torch.cuda.is_available():
        raise RuntimeError("training_vision_cuda_unavailable")
    results = {}
    for device in ("cpu", "cuda:0"):
        boxes = torch.tensor(
            [[0, 0, 1, 1], [0, 0, 1, 1], [2, 2, 3, 3]], dtype=torch.float32, device=device
        )
        scores = torch.tensor([0.9, 0.8, 0.7], device=device)
        kept = torchvision.ops.nms(boxes, scores, 0.5).cpu().tolist()
        if kept != [0, 2]:
            raise RuntimeError("training_vision_nms_result_mismatch")
        results[device] = kept
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1), (11, 22, 33)).save(buffer, format="PNG")
    decoded = torchvision.io.decode_image(
        torch.frombuffer(bytearray(buffer.getvalue()), dtype=torch.uint8)
    )
    if decoded.flatten().tolist() != [11, 22, 33] or tuple(decoded.shape) != (3, 1, 1):
        raise RuntimeError("training_vision_decode_result_mismatch")
    return {
        "torch": torch.__version__,
        "torchvision": torchvision.__version__,
        "cuda": torch.version.cuda,
        "nms": results,
        "png_decoder": True,
    }


def verify_training_gemma_imports():
    """Import the actual configuration/model classes without allocating model weights."""
    from transformers import Gemma4Config, Gemma4ForConditionalGeneration

    return {"config": Gemma4Config.__name__, "model": Gemma4ForConditionalGeneration.__name__}


def repair_accelerate_bnb_imports(source):
    """Delay only the two big_modeling imports; preserve all function bodies."""
    old = "from ..big_modeling import dispatch_model, init_empty_weights\n"
    quantize = "    load_in_4bit = bnb_quantization_config.load_in_4bit\n"
    keys = "    # Create a copy of the model\n"
    if any(source.count(anchor) != 1 for anchor in (old, quantize, keys)):
        raise ValueError("accelerate_bnb_repair_source_mismatch")
    result = source.replace(old, "").replace(quantize, "    " + old + "\n" + quantize)
    result = result.replace(keys, "    from ..big_modeling import init_empty_weights\n\n" + keys)
    compile(result, "accelerate/utils/bnb.py", "exec")
    return result


def apply_training_dependency_repairs(config, verify_only=False):
    """Apply SHA-pinned dependency repairs before fresh training/worker imports."""
    policy = config["training"].get("dependency_repairs", {})
    if set(policy) - {"accelerate_bnb_import", "axolotl_fsdp2_buffers", "axolotl_gradient_scalar"}:
        raise ValueError("unknown_training_dependency_repair")
    proof = {}
    if "accelerate_bnb_import" in policy:
        proof.update(apply_accelerate_bnb_repair(config, verify_only))
    if "axolotl_fsdp2_buffers" in policy:
        proof.update(apply_axolotl_fsdp2_buffer_repair(config, verify_only))
    if "axolotl_gradient_scalar" in policy:
        proof.update(apply_axolotl_gradient_scalar_repair(config, verify_only))
    return proof


def apply_accelerate_bnb_repair(config, verify_only=False):
    policy = config["training"]["dependency_repairs"]
    rule = policy["accelerate_bnb_import"]
    distribution = importlib.metadata.distribution("accelerate")
    if (
        distribution.version != rule["version"]
        or rule["version"] != config["training"]["versions"]["accelerate"]
    ):
        raise ValueError("accelerate_bnb_repair_version_mismatch")
    path = Path(distribution.locate_file("accelerate/utils/bnb.py"))
    raw = path.read_bytes()
    before = hashlib.sha256(raw).hexdigest()
    if before == rule["source_sha256"] and not verify_only:
        repaired = repair_accelerate_bnb_imports(raw.decode("utf-8")).encode("utf-8")
        if hashlib.sha256(repaired).hexdigest() != rule["repaired_sha256"]:
            raise ValueError("accelerate_bnb_repair_result_mismatch")
        temporary = path.with_name(f".bnb.py.exp005-{os.getpid()}")
        temporary.write_bytes(repaired)
        temporary.replace(path)
        # Remove a timestamp-based cache even if a subsequent write restores its mtime.
        Path(importlib.util.cache_from_source(str(path))).unlink(missing_ok=True)
        importlib.invalidate_caches()
    elif before != rule["repaired_sha256"]:
        raise ValueError("accelerate_bnb_repair_content_mismatch")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != rule["repaired_sha256"]:
        raise ValueError("accelerate_bnb_repair_verification_failed")
    return {"accelerate_bnb_import": {**rule, "installed_sha256": actual}}


def repair_axolotl_fsdp2_buffer_offload(source):
    """Keep broadcast persistent buffers on the compute device; offload parameters only."""
    old = (
        "        if offload_to_cpu:\n"
        "            sharded_param = sharded_param.cpu()\n\n"
        "        sharded_sd[param_name] = _state_dict_entry(\n"
    )
    if source.count(old) != 1:
        raise ValueError("axolotl_fsdp2_repair_source_mismatch")
    result = source.replace(
        old,
        old.replace("if offload_to_cpu:", "if offload_to_cpu and param_name not in buffer_names:"),
    )
    compile(result, "axolotl/monkeypatch/accelerate/fsdp2.py", "exec")
    return result


def apply_axolotl_fsdp2_buffer_repair(config, verify_only=False):
    rule = config["training"]["dependency_repairs"]["axolotl_fsdp2_buffers"]
    distribution = importlib.metadata.distribution("axolotl")
    if distribution.version != rule["version"]:
        raise ValueError("axolotl_fsdp2_repair_version_mismatch")
    path = Path(distribution.locate_file("axolotl/monkeypatch/accelerate/fsdp2.py"))
    raw = path.read_bytes()
    before = hashlib.sha256(raw).hexdigest()
    if before == rule["source_sha256"] and not verify_only:
        repaired = repair_axolotl_fsdp2_buffer_offload(raw.decode("utf-8")).encode("utf-8")
        if hashlib.sha256(repaired).hexdigest() != rule["repaired_sha256"]:
            raise ValueError("axolotl_fsdp2_repair_result_mismatch")
        temporary = path.with_name(f".fsdp2.py.exp005-{os.getpid()}")
        temporary.write_bytes(repaired)
        temporary.replace(path)
        Path(importlib.util.cache_from_source(str(path))).unlink(missing_ok=True)
        importlib.invalidate_caches()
    elif before != rule["repaired_sha256"]:
        raise ValueError("axolotl_fsdp2_repair_content_mismatch")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != rule["repaired_sha256"]:
        raise ValueError("axolotl_fsdp2_repair_verification_failed")
    return {"axolotl_fsdp2_buffers": {**rule, "installed_sha256": actual}}


def repair_axolotl_gradient_scalar(source):
    """Select scalar transport from actual device backends, preserving norm arithmetic."""
    old = (
        '    if dist.get_backend(group) != "nccl" or value.device.type != "cpu":\n'
        "        dist.all_reduce(value, op=op, group=group)\n"
        "        return value\n"
        '    staged = value.to(torch.device("cuda", torch.cuda.current_device()))\n'
    )
    new = (
        "    backends = dict(\n"
        '        pair.split(":", 1) for pair in dist.get_backend_config(group).split(",")\n'
        "    )\n"
        '    if value.device.type != "cpu" or "cpu" in backends:\n'
        "        dist.all_reduce(value, op=op, group=group)\n"
        "        return value\n"
        '    if "cuda" not in backends:\n'
        '        raise RuntimeError("No CPU or CUDA backend for gradient scalar collective")\n'
        '    staged = value.to(torch.device("cuda", torch.cuda.current_device()))\n'
    )
    if source.count(old) != 1:
        raise ValueError("axolotl_gradient_scalar_source_mismatch")
    result = source.replace(old, new)
    compile(result, "axolotl/utils/gradient_clipping.py", "exec")
    return result


def apply_axolotl_gradient_scalar_repair(config, verify_only=False):
    rule = config["training"]["dependency_repairs"]["axolotl_gradient_scalar"]
    distribution = importlib.metadata.distribution("axolotl")
    if distribution.version != rule["version"]:
        raise ValueError("axolotl_gradient_scalar_version_mismatch")
    path = Path(distribution.locate_file("axolotl/utils/gradient_clipping.py"))
    raw = path.read_bytes()
    before = hashlib.sha256(raw).hexdigest()
    if before == rule["source_sha256"] and not verify_only:
        repaired = repair_axolotl_gradient_scalar(raw.decode("utf-8")).encode("utf-8")
        if hashlib.sha256(repaired).hexdigest() != rule["repaired_sha256"]:
            raise ValueError("axolotl_gradient_scalar_result_mismatch")
        temporary = path.with_name(f".gradient_clipping.py.exp005-{os.getpid()}")
        temporary.write_bytes(repaired)
        temporary.replace(path)
        Path(importlib.util.cache_from_source(str(path))).unlink(missing_ok=True)
        importlib.invalidate_caches()
    elif before != rule["repaired_sha256"]:
        raise ValueError("axolotl_gradient_scalar_content_mismatch")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != rule["repaired_sha256"]:
        raise ValueError("axolotl_gradient_scalar_verification_failed")
    return {"axolotl_gradient_scalar": {**rule, "installed_sha256": actual}}


def verify_accelerate_imports():
    """Exercise the public training API after repairing its import cycle."""
    from accelerate import Accelerator, dispatch_model, init_empty_weights
    from accelerate.hooks import AlignDevicesHook, add_hook_to_module

    if not all(
        callable(value)
        for value in (
            Accelerator,
            dispatch_model,
            init_empty_weights,
            AlignDevicesHook,
            add_hook_to_module,
        )
    ):
        raise RuntimeError("accelerate_training_api_unavailable")
    return importlib.metadata.version("accelerate")


def verify_training_stack(config):
    observed = {}
    for name, version in config["training"]["versions"].items():
        actual = importlib.metadata.version(name)
        if actual != version:
            raise RuntimeError(f"Offline training wheel mismatch: {name} {actual} != {version}")
        observed[name] = actual
    return observed


def training_process_config_sha(config):
    value = json.loads(json.dumps(config))
    value["training"].pop("job_deadline_unix", None)
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def launch_fresh_training(config, source, wheel_manifest):
    """Leave preloaded Notebook extensions behind after installing pinned wheels."""
    source = Path(source).resolve()
    manifest_path = Path(config["training"]["wheelhouse_dir"]) / "input_manifest.json"
    raw = manifest_path.read_bytes()
    if json.loads(raw) != wheel_manifest:
        raise ValueError("training_wheel_receipt_mismatch")
    receipt = {
        "installer_pid": os.getpid(),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "config_sha256": training_process_config_sha(config),
        "wheel_manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "dependency_repairs": apply_training_dependency_repairs(config, verify_only=True),
        "dependency_supplement": verify_training_dependency_supplement(config),
        "job_deadline_unix": config["training"]["job_deadline_unix"],
        "preloaded_versions": {
            name: getattr(sys.modules[name], "__version__", None)
            for name in ("numpy", "scipy", "torch", "transformers")
            if name in sys.modules
        },
    }
    path = source.parent / "artifacts/training_process_receipt.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"stage": "training_fresh_process_start", **receipt}), flush=True)
    subprocess.run(
        [sys.executable, "-u", str(source)],
        cwd=source.parent,
        env=dict(os.environ, EXP005_TRAINING_PROCESS_RECEIPT=str(path)),
        check=True,
    )


def load_training_process_receipt(config, source, receipt_path):
    """Accept only the verified install from this job, preserving its original deadline."""
    receipt = json.loads(Path(receipt_path).read_text())
    if receipt["installer_pid"] == os.getpid():
        raise ValueError("training_requires_fresh_process")
    if receipt["source_sha256"] != hashlib.sha256(Path(source).read_bytes()).hexdigest():
        raise ValueError("training_process_source_mismatch")
    if receipt["config_sha256"] != training_process_config_sha(config):
        raise ValueError("training_process_config_mismatch")
    raw = (Path(config["training"]["wheelhouse_dir"]) / "input_manifest.json").read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != receipt["wheel_manifest_sha256"] or actual != config["training"].get(
        "wheel_manifest_sha256", actual
    ):
        raise ValueError("training_process_wheel_manifest_mismatch")
    manifest = json.loads(raw)
    if manifest["git_revisions"] != config["training"]["git_revisions"]:
        raise ValueError("training_build_provenance_mismatch")
    repairs = apply_training_dependency_repairs(config, verify_only=True)
    if repairs != receipt.get("dependency_repairs", {}):
        raise ValueError("training_process_dependency_repair_mismatch")
    if verify_training_dependency_supplement(config) != receipt.get("dependency_supplement", {}):
        raise ValueError("training_process_dependency_supplement_mismatch")
    deadline = receipt["job_deadline_unix"]
    if not isinstance(deadline, (int, float)) or not math.isfinite(deadline) or deadline <= 0:
        raise ValueError("invalid_training_process_deadline")
    config["training"]["job_deadline_unix"] = deadline
    return manifest


def checkpoint_contract(config, corpus_manifest, model_manifest):
    train = dict(config["training"])
    for operational in ("resume_from", "job_deadline_unix"):
        train.pop(operational, None)
    return {"training": train, "corpus": corpus_manifest, "model": model_manifest}


def launch_training(config, train_config, plugin_source, contract, output_dir):
    import yaml

    apply_training_dependency_repairs(config, verify_only=True)
    verify_training_dependency_supplement(config)
    directory = Path(output_dir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    expected = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
    resume = config["training"]["resume_from"]
    if resume:
        checkpoint = Path(resume)
        state = json.loads((checkpoint / "exp005_contract.json").read_text())
        if state["sha256"] != expected:
            raise ValueError("resume_contract_mismatch")
        for required in ("trainer_state.json", "scheduler.pt"):
            if not (checkpoint / required).is_file():
                raise ValueError(f"Incomplete resume checkpoint: {required}")
        train_config["resume_from_checkpoint"] = str(checkpoint)
    (directory / "exp005_training_plugin.py").write_text(plugin_source)
    (directory / "axolotl.yaml").write_text(yaml.safe_dump(train_config, sort_keys=False))
    (directory / "exp005_contract.json").write_text(
        json.dumps({"sha256": expected, "contract": contract})
    )
    environment = dict(
        os.environ,
        HF_HUB_OFFLINE="1",
        HF_DATASETS_OFFLINE="1",
        TOKENIZERS_PARALLELISM="false",
        WANDB_DISABLED="true",
        AXOLOTL_DO_NOT_TRACK="1",
        EXP005_CONTRACT=str(directory / "exp005_contract.json"),
        EXP005_SETTINGS=json.dumps(config["training"]),
        PYTHONPATH=str(directory) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    )
    profile = config["training"]["profiles"][config["training"]["profile"]]
    command = [
        sys.executable,
        "-m",
        "accelerate.commands.launch",
        "--num_processes",
        str(profile["world_size"]),
    ]
    if profile["world_size"] > 1:
        command += ["--multi_gpu"]
    command += ["-m", "axolotl.cli.train", str(directory / "axolotl.yaml")]
    with (directory / "training.log").open("a") as log:
        process = subprocess.Popen(
            command,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        for line in process.stdout:
            log.write(line)
            log.flush()
            print(line, end="", flush=True)
        returncode = process.wait()
    completion = directory / "epoch_complete.json"
    if not completion.exists():
        checkpoints = sorted(
            (
                path
                for path in directory.glob("checkpoint-*")
                if path.name.rsplit("-", 1)[1].isdigit()
                and all(
                    (path / name).is_file()
                    for name in (
                        "exp005_contract.json",
                        "exp005_progress.json",
                        "trainer_state.json",
                        "scheduler.pt",
                    )
                )
            ),
            key=lambda path: int(path.name.rsplit("-", 1)[1]),
        )
        if not checkpoints:
            raise RuntimeError(
                f"Training stopped without a resumable checkpoint; exit={returncode}"
            )
        checkpoint = checkpoints[-1]
        saved = json.loads((checkpoint / "exp005_contract.json").read_text())
        if saved["sha256"] != expected:
            raise ValueError("saved_checkpoint_contract_mismatch")
        # Finish the notebook normally so Kaggle preserves downloadable checkpoints.
        return {
            "epoch_complete": False,
            "worker_exit_code": returncode,
            "resume_checkpoint": str(checkpoint.relative_to(directory)),
            "progress": json.loads((checkpoint / "exp005_progress.json").read_text()),
        }
    if returncode:
        raise RuntimeError(f"Training worker failed after epoch end: exit={returncode}")
    return {"epoch_complete": True, **json.loads(completion.read_text())}


def training_steps(count, batch):
    return math.ceil(count / batch)
