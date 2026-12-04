"""Axolotl worker plugin, emitted into the execution directory by the notebook."""

from __future__ import annotations

import json
import math
import os
import re
import resource
import shutil
import time
from pathlib import Path

import torch
from axolotl.core.trainers.base import AxolotlTrainer
from axolotl.integrations.base import BasePlugin
from torch.utils.data import SequentialSampler
from transformers import TrainerCallback


def verify_gradient_scalar_collectives(model):
    """Check CPU scalar reductions on the same shard groups used by gradient clipping."""
    from axolotl.utils.gradient_clipping import _all_reduce_scalar
    from torch.distributed.tensor import DTensor, Shard

    dist = torch.distributed
    if not (dist.is_available() and dist.is_initialized()):
        raise RuntimeError("Gradient scalar verification requires initialized distributed training")
    seen = set()
    proofs = []
    for parameter in model.parameters():
        if not parameter.requires_grad or not isinstance(parameter, DTensor):
            continue
        for axis, placement in enumerate(parameter.placements):
            if not isinstance(placement, Shard):
                continue
            group = parameter.device_mesh.get_group(axis)
            if group in seen:
                continue
            seen.add(group)
            rank = dist.get_rank(group)
            size = dist.get_world_size(group)
            results = {}
            for label, op, expected in (
                ("sum", dist.ReduceOp.SUM, size * (size + 1) / 2),
                ("max", dist.ReduceOp.MAX, size),
            ):
                value = torch.tensor(float(rank + 1), dtype=torch.float32, device="cpu")
                result = _all_reduce_scalar(value, op, group)
                if result.device.type != "cpu" or result.dtype != torch.float32:
                    raise RuntimeError("Gradient scalar collective changed device or dtype")
                if result.item() != expected:
                    raise RuntimeError("Gradient scalar collective produced an incorrect reduction")
                results[label] = result.item()
            proofs.append(
                {
                    "axis": axis,
                    "rank": rank,
                    "world_size": size,
                    "backend": str(dist.get_backend(group)),
                    "backend_config": dist.get_backend_config(group),
                    **results,
                }
            )
    if not proofs:
        raise RuntimeError("No trainable DTensor shard group found for scalar verification")
    print(json.dumps({"stage": "training_gradient_scalar_verified", "groups": proofs}), flush=True)
    return proofs


class EditTrainer(AxolotlTrainer):
    def _get_train_sampler(self, train_dataset=None):
        return SequentialSampler(train_dataset if train_dataset is not None else self.train_dataset)

    def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
        if model.training and (num_items_in_batch is None or not self.model_accepts_loss_kwargs):
            raise RuntimeError("CCE must normalize by the entire distributed accumulation window")
        return super().compute_loss(
            model, inputs, return_outputs=return_outputs, num_items_in_batch=num_items_in_batch
        )


class SaveAndAudit(TrainerCallback):
    def __init__(self, trainer):
        self.trainer = trainer
        self.settings = json.loads(os.environ["EXP005_SETTINGS"])
        self.last_save = time.monotonic()
        self.first_parameters = None
        self.first_grad = None
        self.losses = []
        self.first_verified = False
        self.audit_learning_rates = None
        self.zero_lr_steps = []

    def on_train_begin(self, args, state, control, model=None, **kwargs):
        if "axolotl_gradient_scalar" in self.settings.get("dependency_repairs", {}):
            verify_gradient_scalar_collectives(model)
        if "axolotl_fsdp2_buffers" in self.settings.get("dependency_repairs", {}):
            scalars = {}
            for name, buffer in model.named_buffers():
                match = re.search(
                    r"\.language_model\.layers\.(\d+)\."
                    r"(?:_checkpoint_wrapped_module\.)?layer_scalar$",
                    name,
                )
                if match:
                    index = int(match[1])
                    if index in scalars or tuple(buffer.shape) != (1,):
                        raise RuntimeError("Unexpected Gemma4 layer scalar buffer")
                    if buffer.device != self.trainer.accelerator.device:
                        raise RuntimeError(f"Gemma4 layer scalar is on wrong device: {name}")
                    if not torch.isfinite(buffer).all():
                        raise RuntimeError("Nonfinite Gemma4 layer scalar")
                    scalars[index] = name
            if set(scalars) != set(range(60)):
                raise RuntimeError("Expected all 60 Gemma4 layer scalar buffers")
            print(
                json.dumps(
                    {
                        "stage": "training_decoder_buffers_verified",
                        "layers": len(scalars),
                        "device": str(self.trainer.accelerator.device),
                    }
                ),
                flush=True,
            )
        if state.global_step and self.settings.get("resume_from"):
            progress = json.loads(
                (Path(self.settings["resume_from"]) / "exp005_progress.json").read_text()
            )
            self.trainer.exp005_max_backward_length = progress.get("max_backward_length", 0)
            self.trainer.exp005_input_lengths.update(progress.get("input_lengths", []))
            self.losses.extend(progress.get("finite_logged_losses", []))
        if not self.trainer.args.average_tokens_across_devices:
            raise RuntimeError("Global teacher-token normalization is disabled")
        if args.gradient_accumulation_steps > 1 and torch.distributed.is_initialized():
            if not self.trainer.accelerator.gradient_state.plugin_kwargs.get("sync_each_batch"):
                raise RuntimeError("CPU offload requires gradient synchronization each microbatch")
        trainable = [
            (name, parameter)
            for name, parameter in model.named_parameters()
            if parameter.requires_grad
        ]
        if not trainable or any("lora_" not in name for name, _ in trainable):
            raise RuntimeError("Unexpected trainable base parameter")
        if any(parameter.dtype != torch.float32 for _, parameter in trainable):
            raise RuntimeError("LoRA and optimizer state must use FP32")
        self.first_parameters = {name: parameter.detach().clone() for name, parameter in trainable}

    def on_pre_optimizer_step(self, args, state, control, model=None, optimizer=None, **kwargs):
        if not self.first_verified:
            rates = [float(group["lr"]) for group in optimizer.param_groups]
            if not rates or any(not math.isfinite(rate) or rate < 0 for rate in rates):
                raise RuntimeError("Invalid optimizer learning rates during first-update audit")
            if all(rate == 0 for rate in rates):
                if (
                    state.global_step != 0
                    or self.zero_lr_steps
                    or self.settings["warmup_ratio"] <= 0
                ):
                    raise RuntimeError("Unexpected zero learning rate outside initial warmup step")
            elif any(rate == 0 for rate in rates):
                raise RuntimeError("Unexpected mixed zero and positive learning rates")
            # Trainer advances its scheduler before on_step_end: retain the rates actually used.
            self.audit_learning_rates = rates
            total = torch.zeros((), device=self.trainer.accelerator.device)
            for parameter in model.parameters():
                if parameter.requires_grad and parameter.grad is not None:
                    grad = parameter.grad
                    if hasattr(grad, "to_local"):
                        grad = grad.to_local()
                    total += grad.float().square().sum().to(total.device)
            if torch.distributed.is_initialized():
                torch.distributed.all_reduce(total)
            if not torch.isfinite(total) or total <= 0:
                raise RuntimeError("First ordinary step has zero or nonfinite gradients")
            self.first_grad = float(total)
            print(
                json.dumps(
                    {
                        "stage": "training_first_update_check_start",
                        "optimizer_step": state.global_step + 1,
                        "learning_rates": rates,
                        "gradient_squared_norm": self.first_grad,
                    }
                ),
                flush=True,
            )

    def on_step_end(self, args, state, control, model=None, optimizer=None, **kwargs):
        if not self.first_verified:
            if self.audit_learning_rates is None:
                raise RuntimeError("Missing pre-optimizer learning rate evidence")
            changed = torch.zeros((), device=self.trainer.accelerator.device)
            for name, parameter in model.named_parameters():
                if name in self.first_parameters:
                    delta = parameter.detach() - self.first_parameters[name]
                    if hasattr(delta, "to_local"):
                        delta = delta.to_local()
                    changed += delta.float().square().sum().to(changed.device)
            if torch.distributed.is_initialized():
                torch.distributed.all_reduce(changed)
            if not torch.isfinite(changed):
                raise RuntimeError("First ordinary step produced nonfinite LoRA parameters")
            for values in optimizer.state.values():
                for name in ("exp_avg", "exp_avg_sq"):
                    if name in values and values[name].dtype != torch.float32:
                        raise RuntimeError("AdamW optimizer state is not FP32")
            if all(rate == 0 for rate in self.audit_learning_rates):
                if state.global_step != 1 or changed != 0:
                    raise RuntimeError("Initial zero-learning-rate step changed LoRA parameters")
                self.zero_lr_steps.append(state.global_step)
                print(
                    json.dumps(
                        {
                            "stage": "training_warmup_zero_lr_verified",
                            "optimizer_step": state.global_step,
                            "learning_rates": self.audit_learning_rates,
                            "gradient_squared_norm": self.first_grad,
                            "parameter_squared_delta": float(changed),
                        }
                    ),
                    flush=True,
                )
            else:
                if changed <= 0:
                    raise RuntimeError("First ordinary step did not update LoRA parameters")
                self.first_verified = True
                self.first_parameters = None
                proof = {
                    "optimizer_step": state.global_step,
                    "learning_rates": self.audit_learning_rates,
                    "initial_zero_lr_steps": self.zero_lr_steps,
                    "gradient_squared_norm": self.first_grad,
                    "parameter_squared_delta": float(changed),
                    "trainable_parameters": sum(
                        p.numel() for p in model.parameters() if p.requires_grad
                    ),
                }
                if state.is_world_process_zero:
                    Path(args.output_dir, "first_update.json").write_text(json.dumps(proof))
                print(json.dumps({"stage": "training_first_update_verified", **proof}), flush=True)
            self.audit_learning_rates = None
        now = time.monotonic()
        deadline = self.settings.get("job_deadline_unix")
        due = now - self.last_save >= self.settings["save_minutes"] * 60
        stop = bool(
            deadline and time.time() >= deadline - self.settings["deadline_margin_minutes"] * 60
        )
        if torch.distributed.is_initialized():
            flags = torch.tensor(
                [due, stop], device=self.trainer.accelerator.device, dtype=torch.int32
            )
            torch.distributed.all_reduce(flags, op=torch.distributed.ReduceOp.MAX)
            due, stop = map(bool, flags.tolist())
        if due or stop or state.global_step == state.max_steps:
            control.should_save = True
        if stop:
            control.should_training_stop = True
        return control

    def on_log(self, args, state, control, logs=None, **kwargs):
        if logs and "loss" in logs:
            if not math.isfinite(logs["loss"]):
                raise RuntimeError("Nonfinite training loss")
            self.losses.append(logs["loss"])

    def on_save(self, args, state, control, **kwargs):
        self.last_save = time.monotonic()
        if state.is_world_process_zero:
            checkpoint = Path(args.output_dir) / f"checkpoint-{state.global_step}"
            shutil.copy2(os.environ["EXP005_CONTRACT"], checkpoint / "exp005_contract.json")
            (checkpoint / "exp005_progress.json").write_text(
                json.dumps(
                    {
                        "optimizer_steps": state.global_step,
                        "epoch": state.epoch,
                        "sampler_position": min(
                            state.global_step * self.settings["effective_batch"],
                            self.settings["real_example_count"],
                        ),
                        "data_order_seed": self.settings["seed"],
                        "max_backward_length": self.trainer.exp005_max_backward_length,
                        "input_lengths": sorted(self.trainer.exp005_input_lengths),
                        "finite_logged_losses": self.losses,
                    }
                )
            )

    def on_train_end(self, args, state, control, **kwargs):
        if state.is_world_process_zero and state.global_step == state.max_steps:
            Path(args.output_dir, "epoch_complete.json").write_text(
                json.dumps(
                    {
                        "optimizer_steps": state.global_step,
                        "epoch": state.epoch,
                        "first_update_verified": self.first_verified,
                        "finite_logged_losses": self.losses,
                        "peak_host_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        "peak_gpu_allocated_bytes": torch.cuda.max_memory_allocated(),
                        "peak_gpu_reserved_bytes": torch.cuda.max_memory_reserved(),
                        "max_backward_length": self.trainer.exp005_max_backward_length,
                        "input_lengths": sorted(self.trainer.exp005_input_lengths),
                    }
                )
            )


class EditSFTPlugin(BasePlugin):
    def get_trainer_cls(self, cfg):
        return EditTrainer

    def get_training_args(self, cfg):
        return {
            "average_tokens_across_devices": True,
            "remove_unused_columns": False,
            "prediction_loss_only": True,
        }

    def post_trainer_create(self, cfg, trainer):
        collator = trainer.data_collator
        maximum = int(cfg.sequence_len)
        pad_id = trainer.processing_class.pad_token_id
        trainer.exp005_input_lengths = set()
        trainer.exp005_max_backward_length = 0
        first = True

        def collate(features):
            nonlocal first
            trainer.exp005_input_lengths.update(len(row["input_ids"]) for row in features)
            if first and trainer.state.global_step == 0:
                # Exercise the contracted maximum in the first ordinary backward,
                # using masked padding around real examples rather than an extra run.
                features = [{key: list(value) for key, value in row.items()} for row in features]
                for row in features:
                    count = maximum - len(row["input_ids"])
                    row["input_ids"].extend([pad_id] * count)
                    row["attention_mask"].extend([0] * count)
                    row["labels"].extend([-100] * count)
            first = False
            batch = collator(features)
            trainer.exp005_max_backward_length = max(
                trainer.exp005_max_backward_length, batch["input_ids"].shape[1]
            )
            return batch

        trainer.data_collator = collate

    def post_model_load(self, cfg, model):
        text_config = model.config.get_text_config()
        if text_config.num_hidden_layers != 60 or text_config.final_logit_softcapping != 30:
            raise RuntimeError("Unexpected Gemma4 text configuration/softcap")
        model.config.use_cache = False
        layers = {
            int(re.search(r"\.layers\.(\d+)\.", name).group(1))
            for name, parameter in model.named_parameters()
            if parameter.requires_grad
        }
        if layers != set(range(60)):
            raise RuntimeError("LoRA must cover all 60 decoder layers")

    def add_callbacks_post_trainer(self, cfg, trainer):
        return [SaveAndAudit(trainer)]
