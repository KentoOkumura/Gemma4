# %% [markdown]
# # exp005_external_rebench_edit_sft: one-epoch BF16 edit LoRA
# Fixed QAT checkpoint, q/o/down projections, masked tool-call labels. No control retraining.


# %% [markdown]
# ## Contents
# 1. Imports
# 2. Runtime and configuration helpers
# 3. Token and model checks
# 4. Distributed training and checkpoint helpers
# 5. Setup and input contract
# 6. Prepare the fixed epoch
# 7. Train and resume
# 8. Adapter export and evidence


# %% [markdown]
# ## 1. Imports


# %%
from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml

# %% [markdown]
# ## 2. Runtime and configuration helpers


# %%


def call_message(name, arguments, index):
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": f"call_{index}",
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    }


def render_current_edit(tokenizer, messages, tools):
    """Locate a single final edit structurally, even within a continued model turn."""
    if not messages:
        raise ValueError("missing_current_edit_message")
    target = messages[-1]
    calls = target.get("tool_calls", [])
    if (
        target.get("role") != "assistant"
        or len(calls) != 1
        or any(
            target.get(k) for k in ("content", "reasoning", "reasoning_content", "tool_responses")
        )
    ):
        raise ValueError("expected_one_current_edit_without_text_or_reasoning")
    function = calls[0].get("function", {})
    if function.get("name") not in {"edit_file", "write_file"} or not isinstance(
        function.get("arguments"), dict
    ):
        raise ValueError("expected_current_edit_function")
    options = dict(tools=tools, tokenize=False, add_generation_prompt=False, enable_thinking=True)
    rendered = tokenizer.apply_chat_template(messages, **options)
    # An empty final assistant has the same context/header as the target, followed
    # by a turn terminator. Unlike rfind(model), this works for tool continuations.
    empty = tokenizer.apply_chat_template(
        [*messages[:-1], {"role": "assistant", "content": ""}], **options
    )
    terminator, suffix = "<turn|>\n", "<|tool_response>"
    if not empty.endswith(terminator) or not rendered.endswith(suffix):
        raise ValueError("unexpected_edit_template_suffix")
    prefix = empty[: -len(terminator)]
    if not rendered.startswith(prefix):
        raise ValueError("edit_template_context_mismatch")
    tool = rendered[len(prefix) : -len(suffix)]
    if not tool.startswith("<|tool_call>call:" + function["name"] + "{") or not tool.endswith(
        "}<tool_call|>"
    ):
        raise ValueError("unexpected_current_edit_rendering")
    # Only the current edit is conditioned on an empty thought. Never move this
    # marker to the first read call, or reuse a marker found in source-code text.
    prefix += "<|channel>thought\n<channel|>"
    return prefix + tool + suffix, len(prefix), len(prefix) + len(tool)


def validate_edit_supervision(rows, tokenizer):
    """Fail closed on legacy labels; independently render each declared edit."""
    if not rows:
        raise ValueError("empty_edit_supervision_rows")
    template_sha = hashlib.sha256(tokenizer.chat_template.encode()).hexdigest()
    total = 0
    for row in rows:
        proof = row.get("edit_supervision", {})
        if proof.get("version") != 2 or proof.get("template_sha256") != template_sha:
            raise ValueError("missing_or_wrong_edit_supervision_contract")
        span = proof.get("token_span", [])
        ids, labels, attention = (row[k] for k in ("input_ids", "labels", "attention_mask"))
        if (
            len(span) != 2
            or any(type(i) is not int for i in span)
            or not (0 < span[0] < span[1] < len(ids))
            or not len(ids) == len(labels) == len(attention)
            or any(type(i) is not int or i < 0 for i in ids)
            or any(type(i) is not int for i in labels)
            or any(type(i) is not int or i != 1 for i in attention)
        ):
            raise ValueError("invalid_edit_supervision_span_or_columns")
        start, stop = span
        if labels != [-100] * start + ids[start:stop] + [-100] * (len(ids) - stop):
            raise ValueError("labels_outside_current_edit_or_incomplete")
        if row.get("supervised_tokens") != stop - start:
            raise ValueError("edit_supervision_count_mismatch")
        target = proof.get("target", {})
        rendered, begin, end = render_current_edit(
            tokenizer, [call_message(target.get("name"), target.get("arguments"), 0)], []
        )
        decode_options = dict(skip_special_tokens=False, clean_up_tokenization_spaces=False)
        if tokenizer.decode(ids[start:stop], **decode_options) != rendered[begin:end]:
            raise ValueError("current_edit_tokens_do_not_match_target")
        if tokenizer.decode(ids[stop:], **decode_options) != "<|tool_response>":
            raise ValueError("supervised_edit_is_not_final")
        if not tokenizer.decode(ids[:start], **decode_options).endswith(
            "<|channel>thought\n<channel|>"
        ):
            raise ValueError("missing_current_empty_thought")
        total += stop - start
    return {
        "version": 2,
        "rows": len(rows),
        "supervised_tokens": total,
        "template_sha256": template_sha,
        "only_current_edit_supervised": True,
    }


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


# %%


def file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


# %% [markdown]
# ## 3. Token and model checks
# Hash every base-model file; do not copy frozen weights into checkpoints.


# %% [markdown]
# ## 4. Distributed training and checkpoint helpers
# The source below is emitted for worker processes.
# No sibling module import is required.


# %%
TRAINING_PLUGIN_SOURCE = (
    '"""Axolotl worker plugin, emitted into the execution directory by the notebook."""\n'  # noqa: E501
    "\n"  # noqa: E501
    "from __future__ import annotations\n"  # noqa: E501
    "\n"  # noqa: E501
    "import json\n"  # noqa: E501
    "import math\n"  # noqa: E501
    "import os\n"  # noqa: E501
    "import re\n"  # noqa: E501
    "import resource\n"  # noqa: E501
    "import shutil\n"  # noqa: E501
    "import time\n"  # noqa: E501
    "from pathlib import Path\n"  # noqa: E501
    "\n"  # noqa: E501
    "import torch\n"  # noqa: E501
    "from axolotl.core.trainers.base import AxolotlTrainer\n"  # noqa: E501
    "from axolotl.integrations.base import BasePlugin\n"  # noqa: E501
    "from torch.utils.data import SequentialSampler\n"  # noqa: E501
    "from transformers import TrainerCallback\n"  # noqa: E501
    "\n"  # noqa: E501
    "\n"  # noqa: E501
    "def verify_gradient_scalar_collectives(model):\n"  # noqa: E501
    '    """Check CPU scalar reductions on the same shard groups used by gradient clipping."""\n'  # noqa: E501
    "    from axolotl.utils.gradient_clipping import _all_reduce_scalar\n"  # noqa: E501
    "    from torch.distributed.tensor import DTensor, Shard\n"  # noqa: E501
    "\n"  # noqa: E501
    "    dist = torch.distributed\n"  # noqa: E501
    "    if not (dist.is_available() and dist.is_initialized()):\n"  # noqa: E501
    '        raise RuntimeError("Gradient scalar verification requires initialized distributed training")\n'  # noqa: E501
    "    seen = set()\n"  # noqa: E501
    "    proofs = []\n"  # noqa: E501
    "    for parameter in model.parameters():\n"  # noqa: E501
    "        if not parameter.requires_grad or not isinstance(parameter, DTensor):\n"  # noqa: E501
    "            continue\n"  # noqa: E501
    "        for axis, placement in enumerate(parameter.placements):\n"  # noqa: E501
    "            if not isinstance(placement, Shard):\n"  # noqa: E501
    "                continue\n"  # noqa: E501
    "            group = parameter.device_mesh.get_group(axis)\n"  # noqa: E501
    "            if group in seen:\n"  # noqa: E501
    "                continue\n"  # noqa: E501
    "            seen.add(group)\n"  # noqa: E501
    "            rank = dist.get_rank(group)\n"  # noqa: E501
    "            size = dist.get_world_size(group)\n"  # noqa: E501
    "            results = {}\n"  # noqa: E501
    "            for label, op, expected in (\n"  # noqa: E501
    '                ("sum", dist.ReduceOp.SUM, size * (size + 1) / 2),\n'  # noqa: E501
    '                ("max", dist.ReduceOp.MAX, size),\n'  # noqa: E501
    "            ):\n"  # noqa: E501
    '                value = torch.tensor(float(rank + 1), dtype=torch.float32, device="cpu")\n'  # noqa: E501
    "                result = _all_reduce_scalar(value, op, group)\n"  # noqa: E501
    '                if result.device.type != "cpu" or result.dtype != torch.float32:\n'  # noqa: E501
    '                    raise RuntimeError("Gradient scalar collective changed device or dtype")\n'  # noqa: E501
    "                if result.item() != expected:\n"  # noqa: E501
    '                    raise RuntimeError("Gradient scalar collective produced an incorrect reduction")\n'  # noqa: E501
    "                results[label] = result.item()\n"  # noqa: E501
    "            proofs.append(\n"  # noqa: E501
    "                {\n"  # noqa: E501
    '                    "axis": axis,\n'  # noqa: E501
    '                    "rank": rank,\n'  # noqa: E501
    '                    "world_size": size,\n'  # noqa: E501
    '                    "backend": str(dist.get_backend(group)),\n'  # noqa: E501
    '                    "backend_config": dist.get_backend_config(group),\n'  # noqa: E501
    "                    **results,\n"  # noqa: E501
    "                }\n"  # noqa: E501
    "            )\n"  # noqa: E501
    "    if not proofs:\n"  # noqa: E501
    '        raise RuntimeError("No trainable DTensor shard group found for scalar verification")\n'  # noqa: E501
    '    print(json.dumps({"stage": "training_gradient_scalar_verified", "groups": proofs}), flush=True)\n'  # noqa: E501
    "    return proofs\n"  # noqa: E501
    "\n"  # noqa: E501
    "\n"  # noqa: E501
    "class EditTrainer(AxolotlTrainer):\n"  # noqa: E501
    "    def _get_train_sampler(self, train_dataset=None):\n"  # noqa: E501
    "        return SequentialSampler(train_dataset if train_dataset is not None else self.train_dataset)\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):\n"  # noqa: E501
    "        if model.training and (num_items_in_batch is None or not self.model_accepts_loss_kwargs):\n"  # noqa: E501
    '            raise RuntimeError("CCE must normalize by the entire distributed accumulation window")\n'  # noqa: E501
    "        return super().compute_loss(\n"  # noqa: E501
    "            model, inputs, return_outputs=return_outputs, num_items_in_batch=num_items_in_batch\n"  # noqa: E501
    "        )\n"  # noqa: E501
    "\n"  # noqa: E501
    "\n"  # noqa: E501
    "class SaveAndAudit(TrainerCallback):\n"  # noqa: E501
    "    def __init__(self, trainer):\n"  # noqa: E501
    "        self.trainer = trainer\n"  # noqa: E501
    '        self.settings = json.loads(os.environ["EXP005_SETTINGS"])\n'  # noqa: E501
    "        self.last_save = time.monotonic()\n"  # noqa: E501
    "        self.first_parameters = None\n"  # noqa: E501
    "        self.first_grad = None\n"  # noqa: E501
    "        self.losses = []\n"  # noqa: E501
    "        self.first_verified = False\n"  # noqa: E501
    "        self.audit_learning_rates = None\n"  # noqa: E501
    "        self.zero_lr_steps = []\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def on_train_begin(self, args, state, control, model=None, **kwargs):\n"  # noqa: E501
    '        if "axolotl_gradient_scalar" in self.settings.get("dependency_repairs", {}):\n'  # noqa: E501
    "            verify_gradient_scalar_collectives(model)\n"  # noqa: E501
    '        if "axolotl_fsdp2_buffers" in self.settings.get("dependency_repairs", {}):\n'  # noqa: E501
    "            scalars = {}\n"  # noqa: E501
    "            for name, buffer in model.named_buffers():\n"  # noqa: E501
    "                match = re.search(\n"  # noqa: E501
    '                    r"\\.language_model\\.layers\\.(\\d+)\\."\n'  # noqa: E501
    '                    r"(?:_checkpoint_wrapped_module\\.)?layer_scalar$",\n'  # noqa: E501
    "                    name,\n"  # noqa: E501
    "                )\n"  # noqa: E501
    "                if match:\n"  # noqa: E501
    "                    index = int(match[1])\n"  # noqa: E501
    "                    if index in scalars or tuple(buffer.shape) != (1,):\n"  # noqa: E501
    '                        raise RuntimeError("Unexpected Gemma4 layer scalar buffer")\n'  # noqa: E501
    "                    if buffer.device != self.trainer.accelerator.device:\n"  # noqa: E501
    '                        raise RuntimeError(f"Gemma4 layer scalar is on wrong device: {name}")\n'  # noqa: E501
    "                    if not torch.isfinite(buffer).all():\n"  # noqa: E501
    '                        raise RuntimeError("Nonfinite Gemma4 layer scalar")\n'  # noqa: E501
    "                    scalars[index] = name\n"  # noqa: E501
    "            if set(scalars) != set(range(60)):\n"  # noqa: E501
    '                raise RuntimeError("Expected all 60 Gemma4 layer scalar buffers")\n'  # noqa: E501
    "            print(\n"  # noqa: E501
    "                json.dumps(\n"  # noqa: E501
    "                    {\n"  # noqa: E501
    '                        "stage": "training_decoder_buffers_verified",\n'  # noqa: E501
    '                        "layers": len(scalars),\n'  # noqa: E501
    '                        "device": str(self.trainer.accelerator.device),\n'  # noqa: E501
    "                    }\n"  # noqa: E501
    "                ),\n"  # noqa: E501
    "                flush=True,\n"  # noqa: E501
    "            )\n"  # noqa: E501
    '        if state.global_step and self.settings.get("resume_from"):\n'  # noqa: E501
    "            progress = json.loads(\n"  # noqa: E501
    '                (Path(self.settings["resume_from"]) / "exp005_progress.json").read_text()\n'  # noqa: E501
    "            )\n"  # noqa: E501
    '            self.trainer.exp005_max_backward_length = progress.get("max_backward_length", 0)\n'  # noqa: E501
    '            self.trainer.exp005_input_lengths.update(progress.get("input_lengths", []))\n'  # noqa: E501
    '            self.losses.extend(progress.get("finite_logged_losses", []))\n'  # noqa: E501
    "        if not self.trainer.args.average_tokens_across_devices:\n"  # noqa: E501
    '            raise RuntimeError("Global teacher-token normalization is disabled")\n'  # noqa: E501
    "        if args.gradient_accumulation_steps > 1 and torch.distributed.is_initialized():\n"  # noqa: E501
    '            if not self.trainer.accelerator.gradient_state.plugin_kwargs.get("sync_each_batch"):\n'  # noqa: E501
    '                raise RuntimeError("CPU offload requires gradient synchronization each microbatch")\n'  # noqa: E501
    "        trainable = [\n"  # noqa: E501
    "            (name, parameter)\n"  # noqa: E501
    "            for name, parameter in model.named_parameters()\n"  # noqa: E501
    "            if parameter.requires_grad\n"  # noqa: E501
    "        ]\n"  # noqa: E501
    '        if not trainable or any("lora_" not in name for name, _ in trainable):\n'  # noqa: E501
    '            raise RuntimeError("Unexpected trainable base parameter")\n'  # noqa: E501
    "        if any(parameter.dtype != torch.float32 for _, parameter in trainable):\n"  # noqa: E501
    '            raise RuntimeError("LoRA and optimizer state must use FP32")\n'  # noqa: E501
    "        self.first_parameters = {name: parameter.detach().clone() for name, parameter in trainable}\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def on_pre_optimizer_step(self, args, state, control, model=None, optimizer=None, **kwargs):\n"  # noqa: E501
    "        if not self.first_verified:\n"  # noqa: E501
    '            rates = [float(group["lr"]) for group in optimizer.param_groups]\n'  # noqa: E501
    "            if not rates or any(not math.isfinite(rate) or rate < 0 for rate in rates):\n"  # noqa: E501
    '                raise RuntimeError("Invalid optimizer learning rates during first-update audit")\n'  # noqa: E501
    "            if all(rate == 0 for rate in rates):\n"  # noqa: E501
    "                if (\n"  # noqa: E501
    "                    state.global_step != 0\n"  # noqa: E501
    "                    or self.zero_lr_steps\n"  # noqa: E501
    '                    or self.settings["warmup_ratio"] <= 0\n'  # noqa: E501
    "                ):\n"  # noqa: E501
    '                    raise RuntimeError("Unexpected zero learning rate outside initial warmup step")\n'  # noqa: E501
    "            elif any(rate == 0 for rate in rates):\n"  # noqa: E501
    '                raise RuntimeError("Unexpected mixed zero and positive learning rates")\n'  # noqa: E501
    "            # Trainer advances its scheduler before on_step_end: retain the rates actually used.\n"  # noqa: E501
    "            self.audit_learning_rates = rates\n"  # noqa: E501
    "            total = torch.zeros((), device=self.trainer.accelerator.device)\n"  # noqa: E501
    "            for parameter in model.parameters():\n"  # noqa: E501
    "                if parameter.requires_grad and parameter.grad is not None:\n"  # noqa: E501
    "                    grad = parameter.grad\n"  # noqa: E501
    '                    if hasattr(grad, "to_local"):\n'  # noqa: E501
    "                        grad = grad.to_local()\n"  # noqa: E501
    "                    total += grad.float().square().sum().to(total.device)\n"  # noqa: E501
    "            if torch.distributed.is_initialized():\n"  # noqa: E501
    "                torch.distributed.all_reduce(total)\n"  # noqa: E501
    "            if not torch.isfinite(total) or total <= 0:\n"  # noqa: E501
    '                raise RuntimeError("First ordinary step has zero or nonfinite gradients")\n'  # noqa: E501
    "            self.first_grad = float(total)\n"  # noqa: E501
    "            print(\n"  # noqa: E501
    "                json.dumps(\n"  # noqa: E501
    "                    {\n"  # noqa: E501
    '                        "stage": "training_first_update_check_start",\n'  # noqa: E501
    '                        "optimizer_step": state.global_step + 1,\n'  # noqa: E501
    '                        "learning_rates": rates,\n'  # noqa: E501
    '                        "gradient_squared_norm": self.first_grad,\n'  # noqa: E501
    "                    }\n"  # noqa: E501
    "                ),\n"  # noqa: E501
    "                flush=True,\n"  # noqa: E501
    "            )\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def on_step_end(self, args, state, control, model=None, optimizer=None, **kwargs):\n"  # noqa: E501
    "        if not self.first_verified:\n"  # noqa: E501
    "            if self.audit_learning_rates is None:\n"  # noqa: E501
    '                raise RuntimeError("Missing pre-optimizer learning rate evidence")\n'  # noqa: E501
    "            changed = torch.zeros((), device=self.trainer.accelerator.device)\n"  # noqa: E501
    "            for name, parameter in model.named_parameters():\n"  # noqa: E501
    "                if name in self.first_parameters:\n"  # noqa: E501
    "                    delta = parameter.detach() - self.first_parameters[name]\n"  # noqa: E501
    '                    if hasattr(delta, "to_local"):\n'  # noqa: E501
    "                        delta = delta.to_local()\n"  # noqa: E501
    "                    changed += delta.float().square().sum().to(changed.device)\n"  # noqa: E501
    "            if torch.distributed.is_initialized():\n"  # noqa: E501
    "                torch.distributed.all_reduce(changed)\n"  # noqa: E501
    "            if not torch.isfinite(changed):\n"  # noqa: E501
    '                raise RuntimeError("First ordinary step produced nonfinite LoRA parameters")\n'  # noqa: E501
    "            for values in optimizer.state.values():\n"  # noqa: E501
    '                for name in ("exp_avg", "exp_avg_sq"):\n'  # noqa: E501
    "                    if name in values and values[name].dtype != torch.float32:\n"  # noqa: E501
    '                        raise RuntimeError("AdamW optimizer state is not FP32")\n'  # noqa: E501
    "            if all(rate == 0 for rate in self.audit_learning_rates):\n"  # noqa: E501
    "                if state.global_step != 1 or changed != 0:\n"  # noqa: E501
    '                    raise RuntimeError("Initial zero-learning-rate step changed LoRA parameters")\n'  # noqa: E501
    "                self.zero_lr_steps.append(state.global_step)\n"  # noqa: E501
    "                print(\n"  # noqa: E501
    "                    json.dumps(\n"  # noqa: E501
    "                        {\n"  # noqa: E501
    '                            "stage": "training_warmup_zero_lr_verified",\n'  # noqa: E501
    '                            "optimizer_step": state.global_step,\n'  # noqa: E501
    '                            "learning_rates": self.audit_learning_rates,\n'  # noqa: E501
    '                            "gradient_squared_norm": self.first_grad,\n'  # noqa: E501
    '                            "parameter_squared_delta": float(changed),\n'  # noqa: E501
    "                        }\n"  # noqa: E501
    "                    ),\n"  # noqa: E501
    "                    flush=True,\n"  # noqa: E501
    "                )\n"  # noqa: E501
    "            else:\n"  # noqa: E501
    "                if changed <= 0:\n"  # noqa: E501
    '                    raise RuntimeError("First ordinary step did not update LoRA parameters")\n'  # noqa: E501
    "                self.first_verified = True\n"  # noqa: E501
    "                self.first_parameters = None\n"  # noqa: E501
    "                proof = {\n"  # noqa: E501
    '                    "optimizer_step": state.global_step,\n'  # noqa: E501
    '                    "learning_rates": self.audit_learning_rates,\n'  # noqa: E501
    '                    "initial_zero_lr_steps": self.zero_lr_steps,\n'  # noqa: E501
    '                    "gradient_squared_norm": self.first_grad,\n'  # noqa: E501
    '                    "parameter_squared_delta": float(changed),\n'  # noqa: E501
    '                    "trainable_parameters": sum(\n'  # noqa: E501
    "                        p.numel() for p in model.parameters() if p.requires_grad\n"  # noqa: E501
    "                    ),\n"  # noqa: E501
    "                }\n"  # noqa: E501
    "                if state.is_world_process_zero:\n"  # noqa: E501
    '                    Path(args.output_dir, "first_update.json").write_text(json.dumps(proof))\n'  # noqa: E501
    '                print(json.dumps({"stage": "training_first_update_verified", **proof}), flush=True)\n'  # noqa: E501
    "            self.audit_learning_rates = None\n"  # noqa: E501
    "        now = time.monotonic()\n"  # noqa: E501
    '        deadline = self.settings.get("job_deadline_unix")\n'  # noqa: E501
    '        due = now - self.last_save >= self.settings["save_minutes"] * 60\n'  # noqa: E501
    "        stop = bool(\n"  # noqa: E501
    '            deadline and time.time() >= deadline - self.settings["deadline_margin_minutes"] * 60\n'  # noqa: E501
    "        )\n"  # noqa: E501
    "        if torch.distributed.is_initialized():\n"  # noqa: E501
    "            flags = torch.tensor(\n"  # noqa: E501
    "                [due, stop], device=self.trainer.accelerator.device, dtype=torch.int32\n"  # noqa: E501
    "            )\n"  # noqa: E501
    "            torch.distributed.all_reduce(flags, op=torch.distributed.ReduceOp.MAX)\n"  # noqa: E501
    "            due, stop = map(bool, flags.tolist())\n"  # noqa: E501
    "        if due or stop or state.global_step == state.max_steps:\n"  # noqa: E501
    "            control.should_save = True\n"  # noqa: E501
    "        if stop:\n"  # noqa: E501
    "            control.should_training_stop = True\n"  # noqa: E501
    "        return control\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def on_log(self, args, state, control, logs=None, **kwargs):\n"  # noqa: E501
    '        if logs and "loss" in logs:\n'  # noqa: E501
    '            if not math.isfinite(logs["loss"]):\n'  # noqa: E501
    '                raise RuntimeError("Nonfinite training loss")\n'  # noqa: E501
    '            self.losses.append(logs["loss"])\n'  # noqa: E501
    "\n"  # noqa: E501
    "    def on_save(self, args, state, control, **kwargs):\n"  # noqa: E501
    "        self.last_save = time.monotonic()\n"  # noqa: E501
    "        if state.is_world_process_zero:\n"  # noqa: E501
    '            checkpoint = Path(args.output_dir) / f"checkpoint-{state.global_step}"\n'  # noqa: E501
    '            shutil.copy2(os.environ["EXP005_CONTRACT"], checkpoint / "exp005_contract.json")\n'  # noqa: E501
    '            (checkpoint / "exp005_progress.json").write_text(\n'  # noqa: E501
    "                json.dumps(\n"  # noqa: E501
    "                    {\n"  # noqa: E501
    '                        "optimizer_steps": state.global_step,\n'  # noqa: E501
    '                        "epoch": state.epoch,\n'  # noqa: E501
    '                        "sampler_position": min(\n'  # noqa: E501
    '                            state.global_step * self.settings["effective_batch"],\n'  # noqa: E501
    '                            self.settings["real_example_count"],\n'  # noqa: E501
    "                        ),\n"  # noqa: E501
    '                        "data_order_seed": self.settings["seed"],\n'  # noqa: E501
    '                        "max_backward_length": self.trainer.exp005_max_backward_length,\n'  # noqa: E501
    '                        "input_lengths": sorted(self.trainer.exp005_input_lengths),\n'  # noqa: E501
    '                        "finite_logged_losses": self.losses,\n'  # noqa: E501
    "                    }\n"  # noqa: E501
    "                )\n"  # noqa: E501
    "            )\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def on_train_end(self, args, state, control, **kwargs):\n"  # noqa: E501
    "        if state.is_world_process_zero and state.global_step == state.max_steps:\n"  # noqa: E501
    '            Path(args.output_dir, "epoch_complete.json").write_text(\n'  # noqa: E501
    "                json.dumps(\n"  # noqa: E501
    "                    {\n"  # noqa: E501
    '                        "optimizer_steps": state.global_step,\n'  # noqa: E501
    '                        "epoch": state.epoch,\n'  # noqa: E501
    '                        "first_update_verified": self.first_verified,\n'  # noqa: E501
    '                        "finite_logged_losses": self.losses,\n'  # noqa: E501
    '                        "peak_host_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,\n'  # noqa: E501
    '                        "peak_gpu_allocated_bytes": torch.cuda.max_memory_allocated(),\n'  # noqa: E501
    '                        "peak_gpu_reserved_bytes": torch.cuda.max_memory_reserved(),\n'  # noqa: E501
    '                        "max_backward_length": self.trainer.exp005_max_backward_length,\n'  # noqa: E501
    '                        "input_lengths": sorted(self.trainer.exp005_input_lengths),\n'  # noqa: E501
    "                    }\n"  # noqa: E501
    "                )\n"  # noqa: E501
    "            )\n"  # noqa: E501
    "\n"  # noqa: E501
    "\n"  # noqa: E501
    "class EditSFTPlugin(BasePlugin):\n"  # noqa: E501
    "    def get_trainer_cls(self, cfg):\n"  # noqa: E501
    "        return EditTrainer\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def get_training_args(self, cfg):\n"  # noqa: E501
    "        return {\n"  # noqa: E501
    '            "average_tokens_across_devices": True,\n'  # noqa: E501
    '            "remove_unused_columns": False,\n'  # noqa: E501
    '            "prediction_loss_only": True,\n'  # noqa: E501
    "        }\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def post_trainer_create(self, cfg, trainer):\n"  # noqa: E501
    "        collator = trainer.data_collator\n"  # noqa: E501
    "        maximum = int(cfg.sequence_len)\n"  # noqa: E501
    "        pad_id = trainer.processing_class.pad_token_id\n"  # noqa: E501
    "        trainer.exp005_input_lengths = set()\n"  # noqa: E501
    "        trainer.exp005_max_backward_length = 0\n"  # noqa: E501
    "        first = True\n"  # noqa: E501
    "\n"  # noqa: E501
    "        def collate(features):\n"  # noqa: E501
    "            nonlocal first\n"  # noqa: E501
    '            trainer.exp005_input_lengths.update(len(row["input_ids"]) for row in features)\n'  # noqa: E501
    "            if first and trainer.state.global_step == 0:\n"  # noqa: E501
    "                # Exercise the contracted maximum in the first ordinary backward,\n"  # noqa: E501
    "                # using masked padding around real examples rather than an extra run.\n"  # noqa: E501
    "                features = [{key: list(value) for key, value in row.items()} for row in features]\n"  # noqa: E501
    "                for row in features:\n"  # noqa: E501
    '                    count = maximum - len(row["input_ids"])\n'  # noqa: E501
    '                    row["input_ids"].extend([pad_id] * count)\n'  # noqa: E501
    '                    row["attention_mask"].extend([0] * count)\n'  # noqa: E501
    '                    row["labels"].extend([-100] * count)\n'  # noqa: E501
    "            first = False\n"  # noqa: E501
    "            batch = collator(features)\n"  # noqa: E501
    "            trainer.exp005_max_backward_length = max(\n"  # noqa: E501
    '                trainer.exp005_max_backward_length, batch["input_ids"].shape[1]\n'  # noqa: E501
    "            )\n"  # noqa: E501
    "            return batch\n"  # noqa: E501
    "\n"  # noqa: E501
    "        trainer.data_collator = collate\n"  # noqa: E501
    "\n"  # noqa: E501
    "    def post_model_load(self, cfg, model):\n"  # noqa: E501
    "        text_config = model.config.get_text_config()\n"  # noqa: E501
    "        if text_config.num_hidden_layers != 60 or text_config.final_logit_softcapping != 30:\n"  # noqa: E501
    '            raise RuntimeError("Unexpected Gemma4 text configuration/softcap")\n'  # noqa: E501
    "        model.config.use_cache = False\n"  # noqa: E501
    "        layers = {\n"  # noqa: E501
    '            int(re.search(r"\\.layers\\.(\\d+)\\.", name).group(1))\n'  # noqa: E501
    "            for name, parameter in model.named_parameters()\n"  # noqa: E501
    "            if parameter.requires_grad\n"  # noqa: E501
    "        }\n"  # noqa: E501
    "        if layers != set(range(60)):\n"  # noqa: E501
    '            raise RuntimeError("LoRA must cover all 60 decoder layers")\n'  # noqa: E501
    "\n"  # noqa: E501
    "    def add_callbacks_post_trainer(self, cfg, trainer):\n"  # noqa: E501
    "        return [SaveAndAudit(trainer)]\n"  # noqa: E501
)


# %% [markdown]
# ## 5. Setup and input contract
# Install verified wheels once, then execute this source in a fresh Python process.
# The Notebook waits and relays its logs; the original deadline and all inputs stay fixed.


# %%
RUN_TRAINING = False
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError(
            "Default full training runs on Kaggle; Colab requires an explicit execution destination"
        )
    SOURCE = PACKAGE_DIR / "exp005_external_rebench_edit_sft_train.py"
    PROFILE = CONFIG["training"]["profiles"][CONFIG["training"]["profile"]]
    GPUS = check_training_hardware(PROFILE)
    print(json.dumps({"stage": "training_hardware_verified", "gpus": GPUS}), flush=True)
    if PROFILE["world_size"] * PROFILE["accumulation"] != CONFIG["training"]["effective_batch"]:
        raise ValueError("effective_batch_mismatch")
    RECEIPT = os.environ.get("EXP005_TRAINING_PROCESS_RECEIPT")
    if RECEIPT:
        WHEELS = load_training_process_receipt(CONFIG, SOURCE, RECEIPT)
        RUN_TRAINING = True
    else:
        STARTED = time.time()
        CONFIG["training"]["job_deadline_unix"] = (
            STARTED + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600
        )
        print(json.dumps({"stage": "training_wheels_verify_start"}), flush=True)
        WHEELS = install_training_wheels(CONFIG)
        launch_fresh_training(CONFIG, SOURCE, WHEELS)

if __name__ == "__main__" and RUN_TRAINING:
    VERSIONS = verify_training_stack(CONFIG)
    print(
        json.dumps(
            {
                "stage": "training_packages_verified",
                "versions": VERSIONS,
                "pid": os.getpid(),
                "deadline": CONFIG["training"]["job_deadline_unix"],
            }
        ),
        flush=True,
    )
    REPAIRS = apply_training_dependency_repairs(CONFIG, verify_only=True)
    print(
        json.dumps({"stage": "training_dependency_repairs_verified", "repairs": REPAIRS}),
        flush=True,
    )
    print(json.dumps({"stage": "training_dependency_supplement_import_start"}), flush=True)
    SUPPLEMENT = verify_training_supplement_imports(CONFIG)
    print(
        json.dumps({"stage": "training_dependency_supplement_verified", "supplement": SUPPLEMENT}),
        flush=True,
    )
    print(json.dumps({"stage": "training_accelerate_import_start"}), flush=True)
    ACCELERATE_VERSION = verify_accelerate_imports()
    print(
        json.dumps({"stage": "training_accelerate_import_verified", "version": ACCELERATE_VERSION}),
        flush=True,
    )
    print(json.dumps({"stage": "training_vision_runtime_start"}), flush=True)
    VISION = verify_training_vision_runtime(CONFIG)
    print(json.dumps({"stage": "training_vision_runtime_verified", "vision": VISION}), flush=True)
    print(json.dumps({"stage": "training_gemma_import_start"}), flush=True)
    GEMMA_IMPORTS = verify_training_gemma_imports()
    print(
        json.dumps({"stage": "training_gemma_import_verified", "classes": GEMMA_IMPORTS}),
        flush=True,
    )
    TOKENIZER = verify_tokenizers(
        CONFIG["training"]["model_dir"], CONFIG["training"]["tokenizer_dir"]
    )
    print(
        json.dumps(
            {
                "stage": "training_tokenizer_verified",
                "numpy_version": getattr(sys.modules.get("numpy"), "__version__", None),
            }
        ),
        flush=True,
    )
    CORPUS = resolve_training_corpus(CONFIG)
    CORPUS_MANIFEST = verify_input_manifest(CORPUS, CONFIG["external_data"]["revision"])
    if not CORPUS_MANIFEST.get("execution_finished"):
        raise RuntimeError("Finish all corpus preparation before training")
    print(json.dumps({"stage": "training_corpus_verified"}), flush=True)
    MODEL_DIR = Path(CONFIG["training"]["model_dir"])
    print(json.dumps({"stage": "training_model_hash_start"}), flush=True)
    MODEL_MANIFEST = {
        str(path.relative_to(MODEL_DIR)): file_sha(path)
        for path in sorted(MODEL_DIR.rglob("*"))
        if path.is_file()
    }
    if not MODEL_MANIFEST or not any(name.endswith(".safetensors") for name in MODEL_MANIFEST):
        raise FileNotFoundError("Pinned unquantized QAT model weights are missing")
    OUTPUT = PACKAGE_DIR / "artifacts" / "training"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    print(
        json.dumps(
            {
                "profile": PROFILE,
                "gpus": GPUS,
                "versions": VERSIONS,
                "training_conditions": 1,
                "control_retraining": False,
            }
        ),
        flush=True,
    )


# %% [markdown]
# ## 6. Prepare the fixed epoch


# %%
if __name__ == "__main__" and RUN_TRAINING:
    from datasets import Dataset

    ROWS = [json.loads(line) for line in (CORPUS / "train.jsonl").read_text().splitlines()]
    validate_rows(ROWS, CONFIG["training"]["max_tokens"])
    EDIT_SUPERVISION = validate_edit_supervision(ROWS, TOKENIZER)
    PADDED, REAL_COUNT = pad_epoch(
        ROWS,
        CONFIG["training"]["effective_batch"],
        TOKENIZER.pad_token_id,
        CONFIG["training"]["seed"],
    )
    CONFIG["training"]["real_example_count"] = REAL_COUNT
    DATA_DIR = OUTPUT / "tokenized_epoch"
    Dataset.from_list(PADDED).save_to_disk(str(DATA_DIR))
    AXOLOTL = axolotl_config(
        CONFIG,
        CONFIG["training"]["profile"],
        MODEL_DIR,
        CONFIG["training"]["tokenizer_dir"],
        DATA_DIR,
        OUTPUT,
    )
    DEV_ROWS = [json.loads(line) for line in (CORPUS / "dev.jsonl").read_text().splitlines()]
    if DEV_ROWS:
        validate_rows(DEV_ROWS, CONFIG["training"]["max_tokens"])
        DEV_EDIT_SUPERVISION = validate_edit_supervision(DEV_ROWS, TOKENIZER)
        DEV_DIR = OUTPUT / "tokenized_dev"
        Dataset.from_list(
            [
                {key: row[key] for key in ("input_ids", "attention_mask", "labels")}
                for row in DEV_ROWS
            ]
        ).save_to_disk(str(DEV_DIR))
        AXOLOTL["test_datasets"] = [{"path": str(DEV_DIR), "type": None, "split": "train"}]
        AXOLOTL["eval_strategy"] = "epoch"
        AXOLOTL["load_best_model_at_end"] = False
    SUPERVISION_PROOF = {
        "stage": "training_edit_supervision_verified",
        "train": EDIT_SUPERVISION,
        "dev": DEV_EDIT_SUPERVISION,
        "corpus_manifest_sha256": file_sha(CORPUS / "input_manifest.json"),
        "resume_from": CONFIG["training"]["resume_from"],
    }
    save_json(OUTPUT / "edit_supervision_verification.json", SUPERVISION_PROOF)
    print(json.dumps(SUPERVISION_PROOF), flush=True)
    CONTRACT = checkpoint_contract(CONFIG, CORPUS_MANIFEST, MODEL_MANIFEST)
    CONTRACT["source_sha256"] = file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_train.py")
    CONTRACT["tokenizer_files"] = {
        name: file_sha(Path(CONFIG["training"]["tokenizer_dir"]) / name)
        for name in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja")
    }
    CONTRACT["wheel_manifest"] = WHEELS
    CONTRACT["dependency_repairs"] = REPAIRS
    save_json(
        OUTPUT / "runtime.json",
        {
            "gpus": GPUS,
            "versions": VERSIONS,
            "dependency_repairs": REPAIRS,
            "real_examples": REAL_COUNT,
            "padded_examples": len(PADDED) - REAL_COUNT,
            "optimizer_steps": training_steps(REAL_COUNT, CONFIG["training"]["effective_batch"]),
            "model_manifest": MODEL_MANIFEST,
            "wheel_manifest": WHEELS,
        },
    )


# %% [markdown]
# ## 7. Train and resume
# Save only at complete optimizer steps; a deadline stop does not produce a final adapter claim.


# %%
if __name__ == "__main__" and RUN_TRAINING:
    COMPLETION = launch_training(CONFIG, AXOLOTL, TRAINING_PLUGIN_SOURCE, CONTRACT, OUTPUT)
    print(json.dumps(COMPLETION), flush=True)


# %% [markdown]
# ## 8. Adapter export and evidence


# %%
if __name__ == "__main__" and RUN_TRAINING and COMPLETION["epoch_complete"]:
    import torch
    from peft import LoraConfig
    from safetensors.torch import load_file, save_file

    ADAPTER = OUTPUT / "adapter_model.safetensors"
    ADAPTER_CONFIG = OUTPUT / "adapter_config.json"
    LoraConfig.from_pretrained(str(OUTPUT))
    STATE = load_file(str(ADAPTER), device="cpu")
    if not STATE or not all(torch.isfinite(value).all() for value in STATE.values()):
        raise RuntimeError("Exported adapter has missing or nonfinite weights")
    ROUNDTRIP = OUTPUT / "adapter_roundtrip.safetensors"
    save_file(STATE, str(ROUNDTRIP))
    RELOADED = load_file(str(ROUNDTRIP), device="cpu")
    if any(not torch.equal(value, RELOADED[name]) for name, value in STATE.items()):
        raise RuntimeError("Adapter tensor roundtrip failed")
    ROUNDTRIP.unlink()
    save_json(
        OUTPUT / "adapter_manifest.json",
        {
            "epoch_complete": True,
            "reload_verified": True,
            "serving_probability_check": "pending_inference",
            "training": COMPLETION,
            "files": {path.name: file_sha(path) for path in (ADAPTER, ADAPTER_CONFIG)},
            "contract_sha256": file_sha(OUTPUT / "exp005_contract.json"),
        },
    )
    print((OUTPUT / "adapter_manifest.json").read_text(), flush=True)
elif __name__ == "__main__" and RUN_TRAINING:
    save_json(OUTPUT / "resume_required.json", COMPLETION)
    print(json.dumps({"resume_required": COMPLETION}), flush=True)
