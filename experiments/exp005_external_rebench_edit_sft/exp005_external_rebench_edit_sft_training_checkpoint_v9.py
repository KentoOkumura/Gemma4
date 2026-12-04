# %% [markdown]
# # Preserve and verify exp005 training v9 checkpoint
#
# Copy the pinned final checkpoint on Kaggle CPU. Verify every copied file,
# distributed tensor chunk, optimizer state, scheduler, and per-rank RNG state.
# This does not constitute completion of the one-epoch training run.

# %% [markdown]
# ## Imports and file integrity

# %%
import hashlib
import io
import json
import math
import shutil
from pathlib import Path, PurePosixPath

import yaml


def sha_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def safe_file(root, name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Unsafe checkpoint path")
    result = Path(root) / name
    if result.is_symlink() or not result.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Checkpoint path escapes root")
    return result


def copy_verified(source, output, plan):
    source, output = Path(source), Path(output)
    if output.exists():
        raise ValueError("Refusing to overwrite preserved checkpoint")
    if shutil.disk_usage(output.parent).free < plan["bytes"] + 1024**3:
        raise ValueError("Insufficient checkpoint preservation space")
    output.mkdir()
    manifest = {}
    for name, expected in sorted(plan["files"].items()):
        relative = str(PurePosixPath(name).relative_to("artifacts/training"))
        original = safe_file(source, relative)
        if not original.is_file() or original.stat().st_size != expected["bytes"]:
            raise ValueError(f"Missing or wrong-size checkpoint input: {relative}")
        before = sha_file(original)
        if expected.get("sha256") and before != expected["sha256"]:
            raise ValueError(f"Pinned evidence changed: {relative}")
        target = safe_file(output, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)
        after = sha_file(target)
        if before != after or target.stat().st_size != expected["bytes"]:
            raise ValueError(f"Checkpoint copy mismatch: {relative}")
        manifest[relative] = {"bytes": expected["bytes"], "sha256": after}
        print(
            json.dumps(
                {
                    "stage": "checkpoint_file_verified",
                    "file": relative,
                    "files": len(manifest),
                    "expected": len(plan["files"]),
                }
            ),
            flush=True,
        )
    actual = {str(p.relative_to(output)) for p in output.rglob("*") if p.is_file()}
    if actual != set(manifest):
        raise ValueError("Preserved inventory mismatch")
    return manifest


# %% [markdown]
# ## Contract, training position, and chunk coverage


# %%
def check_position(checkpoint, plan):
    checkpoint = Path(checkpoint)

    def read(name):
        return json.loads((checkpoint / name).read_text())

    contract = read("exp005_contract.json")
    if (
        contract["sha256"] != plan["contract_sha256"]
        or json_digest(contract["contract"]) != contract["sha256"]
    ):
        raise ValueError("Checkpoint contract mismatch")
    progress, state = read("exp005_progress.json"), read("trainer_state.json")
    settings = contract["contract"]["training"]
    step, maximum = plan["optimizer_steps"], plan["total_optimizer_steps"]
    if progress["optimizer_steps"] != step or state["global_step"] != step:
        raise ValueError("Checkpoint step mismatch")
    if state["max_steps"] != maximum or not 0 < step < maximum:
        raise ValueError("Checkpoint total steps mismatch")
    expected_epoch = step / maximum
    if not math.isclose(progress["epoch"], expected_epoch) or not math.isclose(
        state["epoch"], expected_epoch
    ):
        raise ValueError("Checkpoint epoch mismatch")
    position = min(step * settings["effective_batch"], settings["real_example_count"])
    if progress["sampler_position"] != position or progress["data_order_seed"] != settings["seed"]:
        raise ValueError("Checkpoint sampler mismatch")
    if progress["max_backward_length"] != settings["max_tokens"]:
        raise ValueError("Full context backward evidence missing")
    losses = progress["finite_logged_losses"]
    if len(losses) != step or not all(math.isfinite(v) for v in losses):
        raise ValueError("Incomplete or nonfinite training history")
    return settings, progress, state


def verify_chunk_coverage(size, chunks):
    size = tuple(size)
    if not chunks:
        raise ValueError("Missing tensor chunks")
    volume = 0
    rectangles = []
    for offsets, lengths in chunks:
        offsets, lengths = tuple(offsets), tuple(lengths)
        if len(offsets) != len(size) or len(lengths) != len(size):
            raise ValueError("Chunk dimensions differ")
        if any(
            o < 0 or n <= 0 or o + n > s for o, n, s in zip(offsets, lengths, size, strict=True)
        ):
            raise ValueError("Chunk outside tensor")
        for previous_offsets, previous_lengths in rectangles:
            if all(
                a < b + nb and b < a + na
                for a, na, b, nb in zip(
                    offsets, lengths, previous_offsets, previous_lengths, strict=True
                )
            ):
                raise ValueError("Overlapping tensor chunks")
        rectangles.append((offsets, lengths))
        volume += math.prod(lengths)
    if volume != math.prod(size):
        raise ValueError("Incomplete tensor chunk coverage")


# %% [markdown]
# ## Distributed model and optimizer contents


# %%
def inspect_distributed(directory, expected_step, maximum_record_bytes, adapter=None):
    import torch
    from torch.distributed.checkpoint import FileSystemReader

    directory = Path(directory)
    metadata = FileSystemReader(directory).read_metadata()
    tensor_keys, byte_values, tensors = set(), {}, 0
    optimizer_parameters = {"exp_avg": set(), "exp_avg_sq": set(), "step": set()}
    storage_paths = set()
    seen = {}
    for index, location in metadata.storage_data.items():
        path = safe_file(directory, location.relative_path)
        storage_paths.add(path.name)
        if location.offset < 0 or location.length <= 0 or location.length > maximum_record_bytes:
            raise ValueError("Invalid or oversized tensor record")
        if location.offset + location.length > path.stat().st_size:
            raise ValueError("Truncated distributed checkpoint")
        if getattr(location, "transform_descriptors", None):
            raise ValueError("Unsupported transformed checkpoint storage")
        with path.open("rb") as stream:
            stream.seek(location.offset)
            raw = stream.read(location.length)
        value = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=False)
        description = metadata.state_dict_metadata[index.fqn]
        if hasattr(description, "chunks"):
            if not isinstance(value, torch.Tensor) or not torch.isfinite(value).all().item():
                raise ValueError("Invalid or nonfinite checkpoint tensor")
            matches = [c for c in description.chunks if tuple(c.offsets) == tuple(index.offset)]
            if len(matches) != 1 or tuple(value.shape) != tuple(matches[0].sizes):
                raise ValueError("Stored tensor shape mismatch")
            if value.dtype != description.properties.dtype:
                raise ValueError("Stored tensor dtype mismatch")
            if value.dtype != torch.float32:
                raise ValueError("Training checkpoint tensors must remain FP32")
            if adapter is not None:
                key = index.fqn.removeprefix("model.")
                slices = tuple(
                    slice(o, o + n) for o, n in zip(index.offset, value.shape, strict=True)
                )
                if not torch.equal(value, adapter.get_slice(key)[slices]):
                    raise ValueError("Distributed checkpoint differs from exported adapter")
            tensor_keys.add(index.fqn)
            seen.setdefault(index.fqn, []).append((tuple(index.offset), tuple(value.shape)))
            tensors += 1
            for field in optimizer_parameters:
                if index.fqn.endswith("." + field):
                    optimizer_parameters[field].add(index.fqn.rsplit(".", 1)[0])
                    if field == "step" and (value.numel() != 1 or value.item() != expected_step):
                        raise ValueError("Optimizer step mismatch")
                    if field != "step" and value.dtype != torch.float32:
                        raise ValueError("Optimizer state must remain FP32")
                    if field == "exp_avg_sq" and not (value >= 0).all().item():
                        raise ValueError("Negative optimizer second moment")
            del value
        else:
            byte_values[index.fqn] = value
    expected_paths = {p.name for p in directory.glob("*.distcp")}
    if storage_paths != expected_paths:
        raise ValueError("Missing or unused distributed shard")
    for name, description in metadata.state_dict_metadata.items():
        if hasattr(description, "chunks"):
            verify_chunk_coverage(description.size, seen.get(name, []))
        elif name not in byte_values:
            raise ValueError("Missing checkpoint byte record")
    return {
        "tensor_keys": tensor_keys,
        "tensor_chunks": tensors,
        "optimizer_parameters": optimizer_parameters,
        "byte_values": byte_values,
    }


def verify_optimizer_groups(byte_values, settings, rates, parameter_names):
    members = []
    for group, rate in enumerate(rates):
        prefix = f"optimizer.param_groups.{group}."
        for field, expected in (
            ("betas", tuple(settings["betas"])),
            ("eps", settings["epsilon"]),
            ("weight_decay", settings["weight_decay"]),
            ("initial_lr", settings["learning_rate"]),
            ("lr", rate),
        ):
            value = byte_values[prefix + field]
            if field == "betas":
                value = tuple(value)
            if value != expected:
                raise ValueError(f"Optimizer group contract mismatch: {field}")
        members.extend(byte_values[prefix + "params"])
    if len(members) != len(set(members)) or set(members) != parameter_names:
        raise ValueError("Optimizer parameter membership mismatch")


def verify_training_state(root, plan):
    import torch
    from safetensors import safe_open

    root = Path(root)
    checkpoint = root / plan["checkpoint"]
    settings, progress, state = check_position(checkpoint, plan)
    with safe_open(root / "adapter_model.safetensors", framework="pt", device="cpu") as adapter:
        model = inspect_distributed(
            checkpoint / "pytorch_model_fsdp_0",
            plan["optimizer_steps"],
            plan["maximum_record_bytes"],
            adapter=adapter,
        )
    optimizer = inspect_distributed(
        checkpoint / "optimizer_0", plan["optimizer_steps"], plan["maximum_record_bytes"]
    )
    if len(model["tensor_keys"]) != plan["lora_tensors"] or any(
        "lora_" not in k for k in model["tensor_keys"]
    ):
        raise ValueError("Unexpected checkpoint model parameters")
    states = optimizer["optimizer_parameters"]
    if (
        not (states["step"] == states["exp_avg"] == states["exp_avg_sq"])
        or len(states["step"]) != plan["lora_tensors"]
    ):
        raise ValueError("Incomplete optimizer states")
    parameter_names = {key.removeprefix("optimizer.state.") for key in states["step"]}
    if {name.replace(".default.", ".") for name in parameter_names} != {
        key.removeprefix("model.") for key in model["tensor_keys"]
    }:
        raise ValueError("Optimizer and model parameter names differ")
    scheduler = torch.load(checkpoint / "scheduler.pt", map_location="cpu", weights_only=False)
    if (
        scheduler["last_epoch"] != plan["optimizer_steps"]
        or scheduler["_step_count"] != plan["optimizer_steps"] + 1
    ):
        raise ValueError("Scheduler position mismatch")
    rates = scheduler["_last_lr"]
    warmup = int(plan["total_optimizer_steps"] * settings["warmup_ratio"])
    expected_rate = (
        settings["learning_rate"]
        * 0.5
        * (
            1
            + math.cos(
                math.pi
                * (plan["optimizer_steps"] - warmup)
                / (plan["total_optimizer_steps"] - warmup)
            )
        )
    )
    if not rates or any(not math.isclose(v, expected_rate, rel_tol=1e-6) for v in rates):
        raise ValueError("Scheduler learning rate mismatch")
    verify_optimizer_groups(optimizer["byte_values"], settings, rates, parameter_names)
    for rank in range(plan["world_size"]):
        rng = torch.load(
            checkpoint / f"rng_state_{rank}.pth", map_location="cpu", weights_only=False
        )
        if not {"python", "numpy", "cpu", "cuda"} <= set(rng):
            raise ValueError("Incomplete rank RNG state")
        if not isinstance(rng["cpu"], torch.Tensor) or rng["cpu"].numel() == 0:
            raise ValueError("Missing CPU RNG state")
        cuda = rng["cuda"] if isinstance(rng["cuda"], (list, tuple)) else [rng["cuda"]]
        if not cuda or any(not isinstance(v, torch.Tensor) or v.numel() == 0 for v in cuda):
            raise ValueError("Missing CUDA RNG state")
    parameter_count = 0
    with safe_open(root / "adapter_model.safetensors", framework="pt", device="cpu") as adapter:
        keys = list(adapter.keys())
        if len(keys) != plan["lora_tensors"] or any("lora_" not in k for k in keys):
            raise ValueError("Unexpected exported adapter keys")
        for key in keys:
            value = adapter.get_tensor(key)
            if value.dtype != torch.float32 or not torch.isfinite(value).all().item():
                raise ValueError("Nonfinite or non-FP32 exported adapter")
            parameter_count += value.numel()
    if parameter_count != plan["trainable_parameters"]:
        raise ValueError("Exported adapter parameter count mismatch")
    return {
        "optimizer_steps": plan["optimizer_steps"],
        "total_optimizer_steps": state["max_steps"],
        "sampler_position": progress["sampler_position"],
        "epoch": progress["epoch"],
        "model_tensor_chunks": model["tensor_chunks"],
        "optimizer_tensor_chunks": optimizer["tensor_chunks"],
        "optimizer_parameters": len(states["step"]),
        "scheduler_last_epoch": scheduler["last_epoch"],
        "rng_ranks_verified": plan["world_size"],
        "trainable_parameters": parameter_count,
        "torch_version_used_for_verification": torch.__version__,
        "epoch_complete": False,
    }


# %% [markdown]
# ## Fixed input selection and preservation

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Checkpoint preservation must run on Kaggle")
    ENTRY = yaml.safe_load(Path("config.yaml").read_text())["training_checkpoint_preservation"]
    PLAN = ENTRY["plan"]
    if json_digest(PLAN) != ENTRY["plan_sha256"]:
        raise ValueError("Preservation plan changed")
    CANDIDATES = [
        p.parent.parent
        for p in Path("/kaggle/input").rglob("exp005_contract.json")
        if p.parent.name == PLAN["checkpoint"] and sha_file(p) == PLAN["contract_file_sha256"]
    ]
    if len(CANDIDATES) != 1:
        raise ValueError(f"Expected one pinned checkpoint input, found {len(CANDIDATES)}")
    OUTPUT = Path("artifacts/training_checkpoint")
    OUTPUT.parent.mkdir(exist_ok=True)
    MANIFEST = copy_verified(CANDIDATES[0], OUTPUT, PLAN)
    CONTENTS = verify_training_state(OUTPUT, PLAN)

# %% [markdown]
# ## Immutable file manifest and verified resume receipt

# %%
if __name__ == "__main__":
    MANIFEST_PATH = OUTPUT / "preservation_manifest.json"
    MANIFEST_PATH.write_text(json.dumps({"files": MANIFEST}, indent=2, sort_keys=True) + "\n")
    PROOF = {
        "source_kernel": PLAN["kernel"],
        "source_version": PLAN["version"],
        "checkpoint": PLAN["checkpoint"],
        "plan_sha256": ENTRY["plan_sha256"],
        "contract_sha256": PLAN["contract_sha256"],
        "files_verified": len(MANIFEST),
        "bytes_verified": sum(v["bytes"] for v in MANIFEST.values()),
        "manifest_sha256": sha_file(MANIFEST_PATH),
        "all_files_verified": True,
        **CONTENTS,
    }
    (OUTPUT / "verification.json").write_text(json.dumps(PROOF, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"stage": "training_checkpoint_verified", **PROOF}), flush=True)
