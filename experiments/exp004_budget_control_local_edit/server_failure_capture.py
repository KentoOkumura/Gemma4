"""Install stack/raw recording and the configured pinned parser progress guard."""

from __future__ import annotations

import faulthandler
import importlib.util
import json
import os
import signal
from pathlib import Path


def install_stack_capture(directory, signal_name):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    signum = getattr(signal, signal_name)
    if signal.getsignal(signum) != signal.SIG_DFL:
        raise RuntimeError("Stack capture signal already has a handler")
    handle = (directory / f"server-stack-{os.getpid()}.log").open("a", buffering=1)
    faulthandler.register(signum, file=handle, all_threads=True, chain=False)
    # Keep the descriptor alive for the process lifetime, including a parser hang.
    globals()["STACK_HANDLE"] = handle
    start_ticks = Path("/proc/self/stat").read_text().rsplit(") ", 1)[1].split()[19]
    marker = {
        "pid": os.getpid(),
        "start_ticks": start_ticks,
        "signal": signal_name,
        "stack_file": handle.name,
    }
    (directory / f"server-capture-{os.getpid()}.json").write_text(json.dumps(marker) + "\n")
    return marker


if os.environ.get("EXP004_SERVER_CAPTURE_CONFIG"):
    settings = json.loads(os.environ["EXP004_SERVER_CAPTURE_CONFIG"])
    install_stack_capture(os.environ["EXP004_RAW_CAPTURE_DIR"], settings["stack_signal"])
    path = Path(__file__).with_name("raw_call_capture.py")
    spec = importlib.util.spec_from_file_location("exp004_raw_call_capture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    guard_settings = settings.get("parser_progress_guard", {})
    if guard_settings.get("enabled"):
        import hashlib

        import vllm.tool_parsers.gemma4_tool_parser as parser_module

        guard_path = Path(__file__).with_name("parser_progress_guard.py")
        if hashlib.sha256(guard_path.read_bytes()).hexdigest() != guard_settings["source_sha256"]:
            raise RuntimeError("Parser progress guard source differs from configured SHA")
        spec = importlib.util.spec_from_file_location("exp004_parser_progress_guard", guard_path)
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        guard.install_progress_guard(
            parser_module,
            json.loads(os.environ["EXP004_RAW_CAPTURE_SOURCE_SHA256"])["parser"],
            module.record,
        )
