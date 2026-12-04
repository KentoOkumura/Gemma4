"""Observe pinned vLLM outputs without changing requests, parsing, or responses.

Loaded through vLLM's --tool-parser-plugin option only for the diagnostic run.
No parser is registered or replaced; forwarding wrappers record stage boundaries.
"""

from __future__ import annotations

import contextvars
import functools
import hashlib
import inspect
import json
import os
from datetime import UTC, datetime
from pathlib import Path

REQUEST_ID = contextvars.ContextVar("exp004_capture_request_id", default=None)


def serializable(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: serializable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [serializable(item) for item in value]
    return value


def record(event, **values):
    directory = Path(os.environ["EXP004_RAW_CAPTURE_DIR"])
    directory.mkdir(parents=True, exist_ok=True)
    row = {
        "event": event,
        "request_id": REQUEST_ID.get(),
        "recorded_at": datetime.now(UTC).isoformat(),
        "pid": os.getpid(),
        **values,
    }
    # A process-local file avoids interleaving between API server workers.
    with (directory / f"capture-{os.getpid()}.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(serializable(row), ensure_ascii=False) + "\n")
        handle.flush()


async def observe_engine(generator):
    async for result in generator:
        record(
            "engine_output",
            engine_request_id=result.request_id,
            finished=result.finished,
            outputs=[
                {
                    "index": output.index,
                    "text": output.text,
                    "token_ids": list(output.token_ids),
                    "finish_reason": output.finish_reason,
                    "stop_reason": output.stop_reason,
                }
                for output in result.outputs
            ],
        )
        yield result


def wrap_full(original):
    signature = inspect.signature(original)

    @functools.wraps(original)
    async def captured(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        token = REQUEST_ID.set(bound.arguments["request_id"])
        try:
            record("request", mode="full", request=bound.arguments["request"])
            bound.arguments["result_generator"] = observe_engine(
                bound.arguments["result_generator"]
            )
            response = await original(*bound.args, **bound.kwargs)
            record("response", mode="full", response=response)
            return response
        except BaseException as error:
            record("request_error", error_type=type(error).__name__)
            raise
        finally:
            REQUEST_ID.reset(token)

    return captured


def wrap_stream(original):
    signature = inspect.signature(original)

    @functools.wraps(original)
    async def captured(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        token = REQUEST_ID.set(bound.arguments["request_id"])
        try:
            record("request", mode="stream", request=bound.arguments["request"])
            bound.arguments["result_generator"] = observe_engine(
                bound.arguments["result_generator"]
            )
            async for chunk in original(*bound.args, **bound.kwargs):
                record("response_chunk", chunk=chunk)
                yield chunk
            record("response_finished", mode="stream")
        except BaseException as error:
            record("request_error", error_type=type(error).__name__)
            raise
        finally:
            REQUEST_ID.reset(token)

    return captured


def wrap_parser(original):
    signature = inspect.signature(original)

    @functools.wraps(original)
    def captured(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        inputs = {
            key: value for key, value in bound.arguments.items() if key not in {"self", "request"}
        }
        record("parser_input", method=original.__name__, inputs=inputs)
        result = original(*args, **kwargs)
        record("parser_output", method=original.__name__, result=result)
        return result

    return captured


def install_capture(serving, parser):
    if getattr(serving, "_exp004_raw_capture_installed", False):
        return
    serving.chat_completion_full_generator = wrap_full(serving.chat_completion_full_generator)
    serving.chat_completion_stream_generator = wrap_stream(serving.chat_completion_stream_generator)
    parser.extract_tool_calls = wrap_parser(parser.extract_tool_calls)
    parser.extract_tool_calls_streaming = wrap_parser(parser.extract_tool_calls_streaming)
    serving._exp004_raw_capture_installed = True
    record(
        "capture_installed",
        capture_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )


def install_pinned_capture():
    from vllm.entrypoints.openai.chat_completion.serving import OpenAIServingChat
    from vllm.tool_parsers.gemma4_tool_parser import Gemma4ToolParser

    expected = json.loads(os.environ["EXP004_RAW_CAPTURE_SOURCE_SHA256"])
    for name, cls in (("serving", OpenAIServingChat), ("parser", Gemma4ToolParser)):
        path = Path(inspect.getfile(cls))
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
            raise RuntimeError(f"Raw capture requires the pinned {name} source")
    install_capture(OpenAIServingChat, Gemma4ToolParser)


if os.environ.get("EXP004_RAW_CAPTURE_DIR"):
    install_pinned_capture()
