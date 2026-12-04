"""Bounded read-only diagnosis of saved inference v2; never execute model work."""

import argparse
import hashlib
import json
import re
import statistics
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
EVIDENCE = ART / "comparison_v2_evidence_20261102"
OUT = ART / "adapter_investigation_20261102"
PREFIX = "artifacts/comparison/"


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def local():
    sealed = load(EVIDENCE / "comparison_sha256.json")
    records = {variant: {} for variant in ("base", "adapter")}
    for variant in records:
        for path in (EVIDENCE / f"repeat_01/{variant}/tasks").glob("*/agent/*/result.json"):
            assert (
                hashlib.sha256(path.read_bytes()).hexdigest()
                == sealed[str(path.relative_to(EVIDENCE))]
            )
            record = load(path)
            records[variant][record["instance_id"]] = record
    common = sorted(records["adapter"].keys() & records["base"].keys())
    rows, wanted, summary = [], {}, {}
    for variant in records:
        selected = [records[variant][key] for key in common]
        summary[variant] = dict(
            tasks=len(selected),
            resolved=sum(bool(r["resolved"]) for r in selected),
            errors=dict(Counter(r.get("error_message") or "none" for r in selected)),
            median_seconds=statistics.median(r["duration_seconds"] for r in selected),
            median_llm_calls=statistics.median(r["total_llm_calls"] for r in selected),
            empty_patch=sum(not r.get("agent_patch", "").strip() for r in selected),
        )
        for key, record in zip(common, selected, strict=True):
            relative = record["trace_path"].split("/artifacts/comparison/", 1)[1]
            assert relative in sealed
            wanted[relative] = sealed[relative]
            rows.append(
                dict(
                    variant=variant,
                    instance_id=key,
                    task_id=record["task_id"],
                    resolved=record["resolved"],
                    seconds=record["duration_seconds"],
                    calls=record["total_llm_calls"],
                    error=record.get("error_message"),
                    patch_bytes=len(record.get("agent_patch", "").encode()),
                    trace=relative,
                )
            )
    save(OUT / "paired_results.json", rows)
    save(OUT / "wanted_traces.json", wanted)
    save(OUT / "result_summary.json", summary)
    print(json.dumps(summary))
    manifest = load(EVIDENCE / "comparison_manifest.json")
    print("manifest keys:", list(manifest))
    print(
        "sealed extra names:", [k for k in sealed if not k.startswith(("repeat_", "tasks/"))][:45]
    )


def fetch():
    import requests
    import run_comparison_20261031 as run
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

    wanted = load(OUT / "wanted_traces.json")
    fetched = {}
    total = 0
    for name, digest in wanted.items():
        path = OUT / "traces" / name
        if path.is_file():
            raw = path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == digest
            fetched[name] = dict(bytes=len(raw), sha256=digest)
            total += len(raw)
    api = KaggleApi()
    api.authenticate()
    token = None
    skipped = {}
    with api.build_kaggle_client() as client:
        for page in range(30):
            request = ApiListKernelSessionOutputRequest()
            request.user_name = "kentookumura"
            request.kernel_slug = "exp005-external-rebench-edit-sft-inference"
            request.version_label, request.page_size = "v2", 200
            request.page_token = token
            result = run.read_with_deadline(
                lambda req=request: client.kernels.kernels_api_client.list_kernel_session_output(
                    req
                ),
                90,
            )
            for item in result.files or []:
                name = item.file_name.removeprefix(PREFIX)
                if not item.file_name.startswith(PREFIX) or name not in wanted or name in fetched:
                    continue
                assert not Path(name).is_absolute() and ".." not in Path(name).parts
                raw = bytearray()
                try:
                    with requests.get(item.url, timeout=(15, 45), stream=True) as response:
                        assert response.status_code == 200, f"HTTP {response.status_code}"
                        for block in response.iter_content(65536):
                            raw.extend(block)
                            if len(raw) > 2 * 1024**2 or total + len(raw) > 32 * 1024**2:
                                break
                except requests.RequestException as error:
                    raise RuntimeError(type(error).__name__) from None
                if len(raw) > 2 * 1024**2 or total + len(raw) > 32 * 1024**2:
                    skipped[name] = "bounded_download_limit"
                    continue
                digest = hashlib.sha256(raw).hexdigest()
                assert digest == wanted[name], f"Hash mismatch: {name}"
                path = OUT / "traces" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                fetched[name] = dict(bytes=len(raw), sha256=digest)
                total += len(raw)
            save(
                OUT / "trace_receipt.json",
                dict(
                    kernel="kentookumura/exp005-external-rebench-edit-sft-inference",
                    version=2,
                    files=fetched,
                    total_bytes=total,
                    skipped=skipped,
                ),
            )
            print(
                json.dumps(
                    dict(page=page + 1, fetched=len(fetched), bytes=total, skipped=len(skipped))
                ),
                flush=True,
            )
            token = result.next_page_token
            if not token or wanted.keys() <= fetched.keys() | skipped.keys():
                break
            time.sleep(2)


def schema():
    for variant in ("base", "adapter"):
        paths = sorted((OUT / "traces" / f"repeat_01/{variant}").rglob("trace_*.json"))
        if not paths:
            continue
        value = load(paths[0])
        print(variant, paths[0].name, "bytes", paths[0].stat().st_size)
        print("keys", list(value), "steps", len(value["steps"]))
        for step in value["steps"][2:9]:
            print(json.dumps(step, ensure_ascii=False)[:2300])


def contract():
    manifest = load(EVIDENCE / "comparison_manifest.json")
    config = manifest["config"]
    print("config keys", list(config))
    print(
        "agent", json.dumps({k: v for k, v in config["agent"].items() if k != "instruction"})[:2500]
    )
    print("model_files", json.dumps(manifest["model_files"])[:1800])
    print("corpus files", json.dumps(manifest["corpus"]["files"])[:2500])
    contract = load(ART / "training_v11_completion_evidence_20261030/exp005_contract.json")
    print("training contract", json.dumps(contract)[:3000])


def analyze():
    records = load(OUT / "paired_results.json")
    receipt = load(OUT / "trace_receipt.json")
    assert len(receipt["files"]) == len(records) == 92
    details, variants, starts = [], {}, {}
    for row in records:
        path = OUT / "traces" / row["trace"]
        assert (
            hashlib.sha256(path.read_bytes()).hexdigest()
            == receipt["files"][row["trace"]]["sha256"]
        )
        trace = load(path)
        steps = [s for s in trace["steps"] if s["source"] == "agent"]
        starts[(row["variant"], row["instance_id"])] = [
            s.get("message") for s in trace["steps"][:2]
        ]
        tools, errors, repeated = Counter(), Counter(), Counter()
        edits = noop = edit_errors = thoughts = blank = max_token_calls = marker_loop_steps = 0
        completion = prompt = 0
        gap_seconds, observation_seconds, calls, example_errors = [], [], [], []
        last_elapsed = 0.0
        for step in steps:
            metrics = step.get("metrics", {})
            completion += metrics.get("completion_tokens", 0)
            max_token_calls += metrics.get("completion_tokens", 0) >= 8192
            marker_loop_steps += bool(re.search(r'(?:<\|"\|>){20,}', step.get("message", "")))
            prompt += metrics.get("prompt_tokens", 0)
            thoughts += step.get("extra", {}).get("event_type") == "thinking"
            blank += not step.get("message") and not step.get("tool_calls")
            now = step.get("extra", {}).get("elapsed_s", last_elapsed)
            gap_seconds.append(max(0, now - last_elapsed))
            obs = step.get("observation", {})
            done = obs.get("extra", {}).get("elapsed_s", now)
            observation_seconds.append(max(0, done - now))
            last_elapsed = done
            value = obs.get("content", "")
            try:
                value = json.loads(value)
            except (ValueError, TypeError):
                value = {}
            if not isinstance(value, dict):
                value = {}
            for call in step.get("tool_calls", []):
                name, args = call["function_name"], call["arguments"]
                signature = json.dumps([name, args], sort_keys=True, ensure_ascii=False)
                tools[name] += 1
                repeated[signature] += 1
                calls.append(
                    dict(
                        step_id=step["step_id"],
                        name=name,
                        signature_sha256=hashlib.sha256(signature.encode()).hexdigest(),
                        seconds=now,
                        status=value.get("status"),
                        error=value.get("error_message"),
                    )
                )
                if value.get("status") == "error":
                    errors[value.get("error_type", "unspecified")] += 1
                    if len(example_errors) < 2:
                        example_errors.append(
                            dict(
                                step_id=step["step_id"],
                                tool=name,
                                error=value.get("error_message", "")[:300],
                            )
                        )
                if name in {"edit_file", "write_file"}:
                    edits += 1
                    edit_errors += value.get("status") == "error"
                    noop += name == "edit_file" and args.get("old_string") == args.get("new_string")
        item = dict(
            **row,
            agent_steps=len(steps),
            thought_steps=thoughts,
            blank_steps=blank,
            tool_counts=dict(tools),
            tool_errors=dict(errors),
            edit_calls=edits,
            edit_errors=edit_errors,
            identical_replacement_calls=noop,
            repeated_calls=sum(n - 1 for n in repeated.values()),
            output_limit_calls=max_token_calls,
            repeated_quote_marker_steps=marker_loop_steps,
            max_identical_calls=max(repeated.values(), default=0),
            completion_tokens=completion,
            prompt_tokens=prompt,
            observation_seconds=sum(observation_seconds),
            between_observation_and_next_step_seconds=sum(gap_seconds),
            example_errors=example_errors,
            calls_detail=calls,
            final_metrics=trace.get("final_metrics"),
        )
        details.append(item)
    common = {r["instance_id"] for r in records}
    assert all(starts[("base", i)] == starts[("adapter", i)] for i in common)
    for variant in ("base", "adapter"):
        rows = [r for r in details if r["variant"] == variant]
        aggregate = dict(tasks=len(rows), identical_initial_prompts=True)
        for name in ("tool_counts", "tool_errors"):
            count = Counter()
            for row in rows:
                count.update(row[name])
            aggregate[name] = dict(count)
        for name in (
            "thought_steps",
            "blank_steps",
            "edit_calls",
            "edit_errors",
            "identical_replacement_calls",
            "repeated_calls",
            "completion_tokens",
            "output_limit_calls",
            "repeated_quote_marker_steps",
        ):
            aggregate[name] = sum(r[name] for r in rows)
            aggregate["tasks_with_" + name] = sum(r[name] > 0 for r in rows)
        for name in (
            "seconds",
            "agent_steps",
            "max_identical_calls",
            "completion_tokens",
            "observation_seconds",
            "between_observation_and_next_step_seconds",
        ):
            aggregate["median_" + name] = statistics.median(r[name] for r in rows)
        aggregate["tasks_repeated_at_least_5_identical_calls"] = sum(
            r["max_identical_calls"] >= 5 for r in rows
        )
        variants[variant] = aggregate
    save(
        OUT / "trace_analysis.json",
        dict(
            variants=variants, details=details, scope="46 common public tasks, exact inference v2"
        ),
    )
    print(json.dumps(variants, indent=2))
    print(
        "adapter examples",
        json.dumps(
            [
                {
                    k: v
                    for k, v in r.items()
                    if k
                    in {
                        "task_id",
                        "resolved",
                        "seconds",
                        "edit_calls",
                        "edit_errors",
                        "max_identical_calls",
                        "thought_steps",
                        "blank_steps",
                        "example_errors",
                        "tool_counts",
                    }
                }
                for r in details
                if r["variant"] == "adapter"
            ][:10],
            indent=2,
        ),
    )


def reproduce_mask():
    import importlib.util

    from jinja2.sandbox import ImmutableSandboxedEnvironment

    spec = importlib.util.spec_from_file_location("investigated_data", EXP / "data_pipeline.py")
    data = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(data)
    template_path = ART / "tokenizer_input_20261023/serving/chat_template.jinja"
    template = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True).from_string(
        template_path.read_text()
    )

    class TemplateTokenizer:
        def apply_chat_template(self, messages, **kwargs):
            return template.render(messages=messages, bos_token="<bos>", **kwargs)

        def __call__(self, rendered, **kwargs):
            return dict(
                input_ids=[ord(c) for c in rendered],
                offset_mapping=[(i, i + 1) for i in range(len(rendered))],
            )

    messages = [
        {"role": "system", "content": "Fix the issue."},
        {"role": "user", "content": "Return two instead of one."},
        data.call_message("read_file", {"filepath": "a.py"}, 0),
        data.response_message("read_file", {"status": "ok", "content": "return 1\n"}, 0),
        data.call_message(
            "edit_file",
            {
                "filepath": "a.py",
                "old_string": "return 1",
                "new_string": "return 2",
                "allow_multiple": False,
            },
            1,
        ),
    ]
    row = data.tokenize_edit(TemplateTokenizer(), messages, [], 8192)
    selected = "".join(chr(t) for t in row["labels"] if t != -100)
    rendered = "".join(chr(t) for t in row["input_ids"])
    report = dict(
        template_sha256=hashlib.sha256(template_path.read_bytes()).hexdigest(),
        source_sha256=hashlib.sha256((EXP / "data_pipeline.py").read_bytes()).hexdigest(),
        model_turn_headers=rendered.count("<|turn>model\n"),
        supervised_read_call="call:read_file" in selected,
        supervised_tool_response="<|tool_response>" in selected,
        supervised_tool_calls=selected.count("<|tool_call>"),
        selected_text=selected,
        method=(
            "Exact pinned Jinja template with character offsets, "
            "no model or tokenization assumption"
        ),
    )
    save(OUT / "mask_reproduction.json", report)
    print(json.dumps(report, indent=2))


def training_sample():
    import requests
    import run_comparison_20261031 as run
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

    api = KaggleApi()
    api.authenticate()
    needed = {
        "artifacts/training_corpus/train.jsonl",
        "artifacts/training_corpus/input_manifest.json",
    }
    files, token = {}, None
    with api.build_kaggle_client() as client:
        for _ in range(5):
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = "kentookumura", "exp005-corpus-training-input"
            request.version_label, request.page_size, request.page_token = "v1", 200, token
            result = run.read_with_deadline(
                lambda req=request: client.kernels.kernels_api_client.list_kernel_session_output(
                    req
                ),
                90,
            )
            for item in result.files or []:
                if item.file_name in needed:
                    raw = bytearray()
                    try:
                        with requests.get(item.url, timeout=(15, 45), stream=True) as response:
                            assert response.status_code == 200
                            for block in response.iter_content(65536):
                                raw.extend(block)
                                if len(raw) >= 512 * 1024:
                                    break
                    except requests.RequestException as error:
                        raise RuntimeError(type(error).__name__) from None
                    name = Path(item.file_name).name
                    if name == "train.jsonl":
                        raw = raw[: raw.rfind(b"\n") + 1]
                        name = "train_prefix.jsonl"
                    (OUT / name).write_bytes(raw)
                    files[name] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            token = result.next_page_token
            if len(files) == 2 or not token:
                break
            time.sleep(2)
    assert len(files) == 2
    manifest = load(OUT / "input_manifest.json")
    assert manifest == load(EVIDENCE / "comparison_manifest.json")["corpus"]
    config = load(ART / "training_v11_completion_evidence_20261030/exp005_contract.json")
    save(
        OUT / "training_sample_receipt.json",
        dict(
            kernel="kentookumura/exp005-corpus-training-input",
            version=1,
            files=files,
            manifest_matches_comparison=True,
            full_train_file_verified=False,
            declared_full_train_sha256=manifest["files"]["train.jsonl"],
            training_contract_keys=list(config),
        ),
    )
    print(json.dumps(files))


def inspect_training_sample():
    tokenizer = load(ART / "tokenizer_input_20261023/serving/tokenizer.json")
    expected_files = load(EVIDENCE / "comparison_manifest.json")["model_files"]
    for filename in ("tokenizer.json", "chat_template.jinja"):
        path = ART / "tokenizer_input_20261023/serving" / filename
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_files[filename]
    vocab = tokenizer["model"]["vocab"]
    mapping = (
        {i: token for token, i in vocab.items()}
        if isinstance(vocab, dict)
        else {i: v[0] for i, v in enumerate(vocab)}
    )
    mapping.update({v["id"]: v["content"] for v in tokenizer["added_tokens"]})
    rows = [json.loads(line) for line in (OUT / "train_prefix.jsonl").read_text().splitlines()]
    report = []
    for row in rows:
        labels = row["labels"]
        chosen = [i for i, t in enumerate(labels) if t != -100]
        selected = "".join(mapping[t] for t in labels if t != -100).replace("▁", " ")
        text = "".join(mapping[t] for t in row["input_ids"]).replace("▁", " ")
        call_start = max(i for i, t in enumerate(row["input_ids"]) if mapping[t] == "<|tool_call>")
        call_end = (
            next(
                i
                for i in range(call_start, len(labels))
                if mapping[row["input_ids"][i]] == "<tool_call|>"
            )
            + 1
        )
        current_count = call_end - call_start
        details = dict(
            instance_id=row["instance_id"],
            edit_index=row["edit_index"],
            supervised_tokens=len(chosen),
            total_tokens=len(labels),
            current_edit_tokens=current_count,
            extra_supervised_tokens=len(chosen) - current_count,
            supervised_read_calls=selected.count("call:read_file"),
            supervised_edit_calls=selected.count("call:edit_file"),
            supervised_tool_responses=selected.count("<|tool_response>"),
            supervised_thought_marker=selected.count("<|channel>thought"),
            selected_start=selected[:300],
            selected_end=selected[-200:],
        )
        report.append(details)
        (OUT / f"training_sample_{len(report)}_selected.txt").write_text(selected)
        (OUT / f"training_sample_{len(report)}_input.txt").write_text(text)
    save(
        OUT / "training_sample_analysis.json",
        dict(
            rows=report,
            scope=(
                "First complete rows within 512 KiB of immutable training input v1; "
                "not a random or full-corpus sample"
            ),
        ),
    )
    print(json.dumps(report, indent=2))


def examples():
    data = load(OUT / "trace_analysis.json")["details"]
    for task in ("fastapi_14099", "fastapi_12942", "requests_7505", "fastapi_14372"):
        for row in (r for r in data if r["task_id"] == task):
            trace = load(OUT / "traces" / row["trace"])
            print(row["variant"], task, row["resolved"], row["seconds"], row["tool_counts"])
            print("final", json.dumps(trace["final_metrics"])[:1000])
            for step in trace["steps"][-3:]:
                print(
                    "tail",
                    json.dumps(
                        {
                            "id": step["step_id"],
                            "source": step["source"],
                            "type": step.get("extra", {}).get("event_type"),
                            "message_length": len(step.get("message", "")),
                            "message_tail": step.get("message", "")[-150:],
                            "usage": step.get("metrics"),
                        }
                    )[:500],
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=(
            "local",
            "fetch",
            "schema",
            "contract",
            "analyze",
            "mask",
            "training-sample",
            "inspect-training",
            "examples",
        ),
    )
    args = parser.parse_args()
    {
        "local": local,
        "fetch": fetch,
        "schema": schema,
        "contract": contract,
        "analyze": analyze,
        "mask": reproduce_mask,
        "training-sample": training_sample,
        "inspect-training": inspect_training_sample,
        "examples": examples,
    }[args.mode]()
