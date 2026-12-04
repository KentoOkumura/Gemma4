"""Passive resource and subprocess telemetry for a separate Hydrus reproduction."""

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path


def resource_observation():
    result = {"stage": "diagnostic_resources", "monotonic": time.monotonic()}
    for name in ("memory.current", "memory.peak", "memory.max", "memory.events", "pids.current"):
        path = Path("/sys/fs/cgroup") / name
        if path.is_file():
            result[name] = path.read_text().strip()
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in {"MemTotal", "MemAvailable", "SwapFree"}:
            memory[key] = value.strip()
    result["host_memory"] = memory
    rss, count, largest = 0, 0, []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            status = dict(
                line.split(":", 1) for line in (entry / "status").read_text().splitlines()
            )
            size = int(status.get("VmRSS", "0 kB").split()[0])
            count += 1
            rss += size
            largest.append((size, int(entry.name), status.get("Name", "").strip()))
        except (OSError, ValueError):
            continue
    result.update(
        process_count=count,
        process_rss_sum_kib=rss,
        largest_processes=sorted(largest, reverse=True)[:5],
        disk_free_bytes=shutil.disk_usage("/tmp").free,
        parent_pid=os.getpid(),
    )
    return result


class DiagnosticTelemetry:
    def __init__(self, output, interval):
        self.output, self.interval = Path(output), interval
        self.output.mkdir(parents=True, exist_ok=True)
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def loop(self):
        while not self.stop_event.is_set():
            try:
                row = resource_observation()
                with (self.output / "resources.jsonl").open("a") as stream:
                    stream.write(json.dumps(row) + "\n")
                print(json.dumps(row), flush=True)
            except Exception as error:
                print(
                    json.dumps({"stage": "diagnostic_telemetry_error", "error": str(error)}),
                    flush=True,
                )
            self.stop_event.wait(self.interval)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop_event.set()
        self.thread.join(timeout=self.interval + 1)


def diagnostic_command(original, output, argv, *, timeout, **kwargs):
    start = time.monotonic()
    row = {"stage": "diagnostic_command_start", "argv": argv, "timeout": timeout}
    print(json.dumps(row), flush=True)
    try:
        result = original(argv, timeout=timeout, **kwargs)
        row.update(
            returncode=result.returncode,
            stdout_bytes=len(result.stdout or ""),
            stderr_bytes=len(result.stderr or ""),
        )
        row["stdout_tail"] = (result.stdout or "")[-2000:]
        row["stderr_tail"] = (result.stderr or "")[-2000:]
        return result
    except subprocess.TimeoutExpired as error:
        row.update(timeout_expired=True, error_type=type(error).__name__)
        raise
    except BaseException as error:
        row.update(error_type=type(error).__name__, error=str(error))
        raise
    finally:
        row.update(stage="diagnostic_command_end", elapsed_seconds=time.monotonic() - start)
        with (Path(output) / "commands.jsonl").open("a") as stream:
            stream.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)
