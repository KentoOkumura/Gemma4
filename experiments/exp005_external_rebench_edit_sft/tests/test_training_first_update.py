"""The fixed warmup starts at LR zero; positive-rate non-updates must still fail."""

import ast
import json
import math
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

EXP = Path(__file__).resolve().parents[1]


class Tensor:
    def __init__(self, value, dtype="float32"):
        self.value, self.dtype = float(value), dtype
        self.device = "cpu"
        self.requires_grad = True
        self.grad = None

    def detach(self):
        return self

    def clone(self):
        return Tensor(self.value, self.dtype)

    def float(self):
        return self

    def square(self):
        return Tensor(self.value**2)

    def sum(self):
        return self

    def to(self, device):
        return self

    def numel(self):
        return 1

    def __float__(self):
        return self.value

    def __iadd__(self, value):
        self.value += float(value)
        return self

    def __sub__(self, value):
        return Tensor(self.value - float(value))

    def __le__(self, value):
        return self.value <= value

    def __ne__(self, value):
        return self.value != value


@pytest.fixture
def audit(tmp_path, monkeypatch):
    settings = dict(warmup_ratio=0.1, save_minutes=30, deadline_margin_minutes=10)
    monkeypatch.setenv("EXP005_SETTINGS", json.dumps(settings))
    tree = ast.parse((EXP / "training_plugin.py").read_text())
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SaveAndAudit")
    torch = SimpleNamespace(
        float32="float32",
        zeros=lambda *a, **kw: Tensor(0),
        isfinite=lambda value: math.isfinite(float(value)),
        distributed=SimpleNamespace(is_initialized=lambda: False),
    )
    ns = dict(
        TrainerCallback=object,
        torch=torch,
        math=math,
        json=json,
        os=os,
        Path=Path,
        time=SimpleNamespace(monotonic=lambda: 100, time=lambda: 100),
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), "actual_callback", "exec"), ns)
    trainer = SimpleNamespace(accelerator=SimpleNamespace(device="cpu"))
    callback = ns["SaveAndAudit"](trainer)
    parameter = Tensor(1)
    parameter.grad = Tensor(2)
    model = SimpleNamespace(
        parameters=lambda: [parameter], named_parameters=lambda: [("lora_A", parameter)]
    )
    callback.first_parameters = {"lora_A": parameter.clone()}
    optimizer = SimpleNamespace(
        param_groups=[dict(lr=0)], state={"p": dict(exp_avg=Tensor(0), exp_avg_sq=Tensor(0))}
    )
    args = SimpleNamespace(output_dir=str(tmp_path))
    state = SimpleNamespace(global_step=0, max_steps=128, is_world_process_zero=True)
    control = SimpleNamespace(should_save=False, should_training_stop=False)
    return callback, parameter, optimizer, model, args, state, control


def pre(parts):
    callback, _, optimizer, model, args, state, control = parts
    callback.on_pre_optimizer_step(args, state, control, model=model, optimizer=optimizer)


def post(parts):
    callback, _, optimizer, model, args, state, control = parts
    return callback.on_step_end(args, state, control, model=model, optimizer=optimizer)


def test_first_update_fixed_scheduler_starts_at_zero():
    ns = dict(math=math)
    exec((EXP / "assets/transformers_5_18_cosine_warmup.py.txt").read_text(), ns)
    schedule = ns["_get_cosine_schedule_with_warmup_lr_lambda"]
    kwargs = dict(num_warmup_steps=math.ceil(128 * 0.1), num_training_steps=128, num_cycles=0.5)
    assert schedule(0, **kwargs) == 0
    assert schedule(1, **kwargs) == 1 / 13
    assert schedule(13, **kwargs) == 1
    assert schedule(128, **kwargs) == 0


def test_first_update_zero_warmup_then_actual_positive_update(audit):
    callback, parameter, optimizer, _, args, state, _ = audit
    pre(audit)
    # Transformers calls scheduler.step before on_step_end. Audit must use the old LR.
    optimizer.param_groups[0]["lr"] = 5e-5 / 13
    state.global_step = 1
    post(audit)
    assert not callback.first_verified and callback.zero_lr_steps == [1]
    assert callback.first_parameters is not None
    assert not (Path(args.output_dir) / "first_update.json").exists()
    parameter.grad = Tensor(4)
    pre(audit)
    parameter.value += 0.25
    optimizer.param_groups[0]["lr"] *= 2
    state.global_step = 2
    post(audit)
    assert callback.first_verified and callback.first_parameters is None
    proof = json.loads((Path(args.output_dir) / "first_update.json").read_text())
    assert proof["optimizer_step"] == 2 and proof["initial_zero_lr_steps"] == [1]
    assert proof["learning_rates"] == [5e-5 / 13]
    assert proof["gradient_squared_norm"] == 16
    assert proof["parameter_squared_delta"] == 0.0625


@pytest.mark.parametrize("rate", [float("nan"), float("inf"), -1])
def test_first_update_rejects_invalid_learning_rate(audit, rate):
    audit[2].param_groups[0]["lr"] = rate
    with pytest.raises(RuntimeError, match="Invalid optimizer learning rates"):
        pre(audit)


@pytest.mark.parametrize("step,warmup", [(1, 0.1), (2, 0.1), (0, 0)])
def test_first_update_only_initial_scheduled_zero_is_allowed(audit, step, warmup):
    audit[5].global_step = step
    audit[0].settings["warmup_ratio"] = warmup
    with pytest.raises(RuntimeError, match="Unexpected zero learning rate"):
        pre(audit)


@pytest.mark.parametrize("gradient", [0, float("nan"), float("inf")])
def test_first_update_warmup_still_requires_finite_nonzero_gradient(audit, gradient):
    audit[1].grad = Tensor(gradient)
    with pytest.raises(RuntimeError, match="zero or nonfinite gradients"):
        pre(audit)


@pytest.mark.parametrize("rate,delta", [(0, 0.25), (1e-5, 0), (1e-5, float("nan"))])
def test_first_update_does_not_hide_bad_parameter_update(audit, rate, delta):
    audit[2].param_groups[0]["lr"] = rate
    pre(audit)
    audit[1].value += delta
    audit[5].global_step = 1
    with pytest.raises(RuntimeError, match="changed LoRA|did not update|nonfinite LoRA"):
        post(audit)


def test_first_update_zero_warmup_retains_checkpoint_timing(audit):
    audit[0].last_save = -2000
    pre(audit)
    audit[5].global_step = 1
    assert post(audit).should_save
    assert not audit[0].first_verified


@pytest.mark.parametrize("elapsed,stop", [(21 * 60, False), (12 * 3600 - 600, True)])
def test_training_only_stops_at_the_notebook_save_margin(audit, monkeypatch, elapsed, stop):
    audit[0].settings["job_deadline_unix"] = 12 * 3600
    clock = audit[0].on_step_end.__func__.__globals__["time"]
    monkeypatch.setattr(clock, "time", lambda: elapsed)
    pre(audit)
    audit[5].global_step = 1
    control = post(audit)
    assert control.should_training_stop is stop
    assert control.should_save is stop


def test_first_update_positive_rate_without_warmup(audit):
    audit[0].settings["warmup_ratio"] = 0
    audit[2].param_groups[0]["lr"] = 5e-5
    pre(audit)
    audit[1].value += 0.1
    audit[5].global_step = 1
    post(audit)
    assert audit[0].first_verified and not audit[0].zero_lr_steps


def test_first_update_requires_pre_optimizer_evidence(audit):
    audit[5].global_step = 1
    with pytest.raises(RuntimeError, match="Missing pre-optimizer"):
        post(audit)
