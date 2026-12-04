"""Dispatch each authorized adapter partition once, retaining every version's output."""

import argparse
import ast
import base64
import fcntl
import gzip
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import run_comparison_v13_20261107 as run
from inspect_output_inventory import session_status
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
)

ART = run.prior.ART / "adapter_partitions_20261107"
PLAN, STATE = ART / "prepared.json", ART / "execution.json"
TERMINAL = {"COMPLETE", "ERROR", "CANCEL_ACKNOWLEDGED", "CANCELED", "CANCELLED"}


def inspect(job):
    api = KaggleApi()
    api.authenticate()
    owner, slug = job["kernel"].split("/")
    with api.build_kaggle_client() as client:
        service = client.kernels.kernels_api_client
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = owner, slug
        metadata = run.read(lambda: service.get_kernel(request), 60).metadata.to_dict()
        request = ApiGetKernelSessionStatusRequest()
        request.user_name, request.kernel_slug = owner, slug
        request.version_label = f"v{job['version']}"
        response = run.read(lambda: service.get_kernel_session_status(request), 60)
    return dict(
        kernel=job["kernel"],
        version=job["version"],
        latest_version=metadata["currentVersionNumber"],
        matches_latest_version=metadata["currentVersionNumber"] == job["version"],
        version_status=session_status(response),
    )


def small_file(job, name, root):
    """Fetch an explicit version/file directly, without enumerating large outputs."""
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or not name.endswith(".json"):
        raise ValueError("Unsafe evidence name")
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug, request.kernel_slug = job["kernel"].split("/")
        request.version_number = job["version"]
        request.file_path = "artifacts/comparison/" + name

        def download():
            try:
                response = client.kernels.kernels_api_client.download_kernel_output(request)
                try:
                    response.raise_for_status()
                    raw = bytearray()
                    for block in response.iter_content(65536):
                        raw.extend(block)
                        if len(raw) > 2 * 1024**2:
                            raise ValueError("Evidence exceeds 2 MiB")
                finally:
                    response.close()
            except Exception as error:
                raise RuntimeError("Evidence download failed: " + type(error).__name__) from None
            return bytes(raw)

        raw = run.read(download, 90)
    value = json.loads(raw)
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return value


def ensure_unused_kernel(kernel):
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = kernel.split("/")
        try:
            run.read(lambda: client.kernels.kernels_api_client.get_kernel(request), 60)
        except Exception as error:
            response = getattr(error, "response", None)
            if response is None or response.status_code not in {403, 404}:
                raise RuntimeError("Cannot establish unused kernel") from None
        else:
            raise ValueError("Kernel already exists; refusing an additional push")


def state_save(state):
    state["updated_at_jst"] = run.now()
    run.execution.save(STATE, state)


def record_summary(state):
    evidence = "artifacts/adapter_partitions_20261107/execution.json"
    jobs = "、".join(f"{j['kind']} v{j['version']}={j['phase']}" for j in state["jobs"])
    message = (
        f"{run.now()} 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。"
        f"継続処理={state['phase']}。{jobs}。"
        "旧比較v3のユーザー取消をversion指定APIで確認済み。"
        "対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。"
        "旧trace等の全ファイル内容を今回再検証したものではない。"
        "各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。"
        f"定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠]({evidence})"
    )
    run.execution.record({"execution.adapter_partitions_20261107.phase": state["phase"]})
    notes = run.EXP / "SESSION_NOTES.md"
    text = notes.read_text()
    text = re.sub(
        r"(## 現在の作業\n).*?(?=\n## )", r"\1\n- " + message + "\n", text, count=1, flags=re.S
    )
    text = text.replace("## コマンドログ\n", "## コマンドログ\n\n- " + message + "\n", 1)
    notes.write_text(text)
    result = run.EXP / "result.md"
    result.write_text(
        result.read_text().replace("## 実行証拠\n", "## 実行証拠\n\n- " + message + "\n", 1)
    )
    readme = run.EXP / "README.md"
    next_action = (
        "分割評価の保存結果を統合し、全167課題の比較と未完了課題を確認する。"
        if state["phase"] == "awaiting_review"
        else "分割評価の各versionの進捗・保存出力と継続処理を確認する。"
    )
    if state["phase"] == "attention_required":
        next_action = "継続処理の停止原因を確認する。追加pushや再起動を繰り返さない。"
    for path, heading in ((notes, "次のアクション"), (result, "次")):
        path.write_text(
            re.sub(
                rf"(## {heading}\n).*?(?=\n## |\Z)",
                lambda match: match[1] + f"\n{next_action}[実行証拠]({evidence})\n",
                path.read_text(),
                count=1,
                flags=re.S,
            )
        )
    readme.write_text(
        re.sub(
            r"^- 次:.*$",
            f"- 次: {next_action}定期監視はPAUSED。 [実行証拠]({evidence})",
            readme.read_text(),
            count=1,
            flags=re.M,
        )
    )


def preflight():
    assert not STATE.exists(), "Execution already exists; observe instead"
    plan, cfg = run.load(PLAN), run.execution.config()
    assert plan["config_sha256"] == run.sha(run.EXP / "config.yaml")
    old = inspect(dict(kind="inference", kernel=run.KERNEL, version=3))
    assert old["version_status"]["status"] in TERMINAL, "Wait for the user's v3 stop"
    assert old["matches_latest_version"], "Unexpected new inference version"
    run.execution.save(ART / "old_v3_stop.json", old)
    baseline = inspect(dict(kind="baseline", kernel=run.KERNEL, version=2))
    assert baseline["version_status"]["status"] == "COMPLETE"
    policy = cfg["comparison"]["saved_base"]
    for name, digest in {
        "comparison_manifest.json": policy["manifest_sha256"],
        "comparison_sha256.json": policy["checksums_sha256"],
    }.items():
        small_file(dict(kernel=run.KERNEL, version=2), name, ART / "baseline_remote")
        assert run.sha(ART / "baseline_remote" / name) == digest
    inputs = {}
    for key in ("adapter_input", "corpus_input"):
        item = cfg["comparison"][key]
        remote = inspect(dict(kind=key, kernel=item["kernel"], version=item["version"]))
        assert remote["matches_latest_version"] and remote["version_status"]["status"] == "COMPLETE"
        inputs[key] = remote
    api = KaggleApi()
    api.authenticate()
    absent = []
    with api.build_kaggle_client() as client:
        for part in plan["partitions"]:
            request = ApiGetKernelRequest()
            request.user_name, request.kernel_slug = part["kernel"].split("/")
            try:
                run.read(
                    lambda request=request: client.kernels.kernels_api_client.get_kernel(request),
                    60,
                )
            except Exception as error:
                response = getattr(error, "response", None)
                status = response.status_code if response is not None else None
                if status not in {403, 404}:
                    raise RuntimeError("Cannot establish new kernel absence") from None
            else:
                raise ValueError("Partition kernel already exists; never overwrite")
            matches = run.read(
                lambda request=request: api.kernels_list(
                    mine=True, search=request.kernel_slug, page_size=100
                ),
                60,
            )
            assert not any(row.ref == part["kernel"] for row in matches or [])
            absent.append(part["kernel"])
    raw = run.execution.kaggle("quota", "--format", "json").stdout
    quota = json.loads(raw[raw.index("[") :])
    proof = dict(
        at_jst=run.now(),
        old_v3=old,
        baseline_v2=baseline,
        inputs=inputs,
        new_kernel_absence_checked=absent,
        quota=quota,
        quota_as_deadline=False,
        notebook_limit_seconds=43200,
        baseline_generations=0,
        adapter_generations=167,
        partitions=5,
        concurrent_notebooks=1,
        gpus_per_notebook=4,
        control_training_runs=0,
        new_training_runs=0,
    )
    run.execution.save(ART / "preflight.json", proof)
    print(
        json.dumps(dict(old_v3_status=old["version_status"], new_kernels=len(absent), quota=quota))
    )


def packages(only_kind=None):
    plan = run.load(PLAN)
    assert plan["config_sha256"] == run.sha(run.EXP / "config.yaml")
    saved = ART / "packages.json"
    result = run.load(saved) if saved.exists() else {}
    for part in plan["partitions"]:
        kind = part["kind"]
        if only_kind is not None and kind != only_kind:
            continue
        run.execution.make(
            "prepare-kaggle-notebooks",
            f"EXTRA_ARGS=--notebook {kind} --no-src --run-on-push --kernel-id {part['kernel']}",
        )
        root = run.EXP / "kaggle" / kind
        metadata = run.load(root / "kernel-metadata.json")
        assert metadata["id"] == part["kernel"]
        assert metadata["is_private"] and metadata["enable_gpu"]
        assert metadata["machine_shape"] == "NvidiaL4"
        assert not metadata["enable_internet"] and not metadata["enable_tpu"]
        assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
        notebook = run.load(root / metadata["code_file"])
        assert notebook["cells"][1:] == run.load(run.EXP / metadata["code_file"])["cells"]
        constants = {
            node.targets[0].id: ast.literal_eval(node.value)
            for node in ast.parse("".join(notebook["cells"][0]["source"])).body
            if isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
        }
        with zipfile.ZipFile(
            io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))
        ) as archive:
            assert set(archive.namelist()) == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
            for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
                raw = archive.read(name)
                assert len(raw) == expected["bytes"]
                assert run.hashlib.sha256(raw).hexdigest() == expected["sha256"]
            selected = json.loads(archive.read("comparison_partition.json"))
            assert selected == {k: part[k] for k in ("index", "public_ids", "confirm_ids")}
            assert archive.read("config.yaml") == (run.EXP / "config.yaml").read_bytes()
            assert archive.read(run.prior.SOURCE.name) == run.prior.SOURCE.read_bytes()
        result[kind] = dict(
            metadata=metadata,
            sha256=run.sha(root / metadata["code_file"]),
            metadata_sha256=run.sha(root / "kernel-metadata.json"),
        )
    run.execution.save(ART / "packages.json", result)


def completed_evidence(job, plan):
    """Fetch result JSONs only; verify all consumed bytes against sealed output."""
    root = ART / "outputs" / job["kind"]
    root.mkdir(parents=True, exist_ok=True)
    names = [
        "comparison_manifest.json",
        "comparison_sha256.json",
        "paired_results.json",
        "baseline_reuse.json",
        "adapter_probability_check.json",
    ]
    values = {}
    for name in names:
        values[name] = small_file(job, name, root)
    sealed = values["comparison_sha256.json"]
    for name in names:
        if name != "comparison_sha256.json":
            assert run.sha(root / name) == sealed[name]
    manifest = values["comparison_manifest.json"]
    part = next(p for p in plan["partitions"] if p["kind"] == job["kind"])
    assert manifest["source_sha256"] == plan["source_sha256"]
    assert (
        manifest["public_ids"] == part["public_ids"]
        and manifest["confirm_ids"] == part["confirm_ids"]
    )
    adapter = run.load(run.TRAIN / "completion_evidence/training/adapter_manifest.json")
    assert manifest["adapter_manifest"]["files"] == adapter["files"]
    assert values["adapter_probability_check.json"]["verified"]
    records = {"public": [], "external": []}
    for name, digest in sealed.items():
        if not name.startswith("repeat_01/adapter/") or not name.endswith("/result.json"):
            continue
        parts = Path(name).parts
        assert len(parts) == 7 and ".." not in parts and parts[4] in {"agent", "external"}
        directory = root / name
        directory.parent.mkdir(parents=True, exist_ok=True)
        value = small_file(job, name, root)
        assert run.sha(directory) == digest
        records["public" if parts[4] == "agent" else "external"].append(value)
        time.sleep(2)
    for group, key in (("public", "public_ids"), ("external", "confirm_ids")):
        ids = [r["instance_id"] for r in records[group]]
        assert len(ids) == len(set(ids)) and set(ids) <= set(part[key])
    result = dict(
        records=records,
        complete=all(
            set(r["instance_id"] for r in records[group]) == set(part[key])
            for group, key in (("public", "public_ids"), ("external", "confirm_ids"))
        ),
        manifest_sha256=run.sha(root / "comparison_manifest.json"),
        checksum_sha256=run.sha(root / "comparison_sha256.json"),
        baseline_reuse_sha256=run.sha(root / "baseline_reuse.json"),
        large_files_downloaded=False,
    )
    run.execution.save(root / "assessment.json", result)
    return dict(
        complete=result["complete"],
        tasks=sum(map(len, records.values())),
        evidence=str(root / "assessment.json"),
    )


def aggregate(state, plan):
    import exp005_external_rebench_edit_sft_inference as evaluation

    cfg = run.execution.config()
    bundle = json.loads(
        gzip.decompress((run.EXP / cfg["comparison"]["saved_base"]["bundle_path"]).read_bytes())
    )
    previous = json.loads(bundle["manifest"])
    base = {"public": [], "external": []}
    for name, raw in bundle["results"].items():
        base["public" if Path(name).parts[4] == "agent" else "external"].append(json.loads(raw))
    adapter = {"public": [], "external": []}
    for job in state["jobs"]:
        if job.get("assessment"):
            result = run.load(Path(job["assessment"]["evidence"]))
            for group in adapter:
                adapter[group].extend(result["records"][group])
    for rows in adapter.values():
        assert len({r["instance_id"] for r in rows}) == len(rows)
    readouts = {
        group: evaluation.comparison_readout(base[group], adapter[group], previous[key])
        for group, key in (("public", "public_ids"), ("external", "confirm_ids"))
    }
    # Only the complete combined comparison can trigger the existing repeat policy.
    decision = evaluation.comparison_decision(readouts["public"], readouts["external"], 1, cfg)
    report = dict(
        at_jst=run.now(),
        readouts=readouts,
        decision=decision,
        base_results=167,
        adapter_results=sum(map(len, adapter.values())),
        automatic_repeat_push=False,
        experiment_judgment="pending",
    )
    run.execution.save(ART / "aggregate.json", report)
    run.execution.record({"execution.adapter_partitions_20261107.aggregate": report})


def cycle(state, plan):
    for job in state["jobs"]:
        if job["phase"] in {"submitted", "running", "queued", "publishing"}:
            remote = inspect(job)
            assert remote["matches_latest_version"], "Unexpected version; halt dispatch"
            status = remote.get("version_status", {}).get("status", "UNKNOWN")
            job.update(remote_status=status, observed_at_jst=run.now())
            if status == "COMPLETE":
                job["phase"] = "publishing"
                state_save(state)
                try:
                    job["assessment"] = completed_evidence(job, plan)
                except RuntimeError:
                    job["publication_read_failures"] = job.get("publication_read_failures", 0) + 1
                    state_save(state)
                    if job["publication_read_failures"] >= 5:
                        raise
                    return
                job["phase"] = "saved" if job["assessment"]["complete"] else "partial_saved"
            elif status in TERMINAL:
                job["phase"] = "failed"
            elif status in {"RUNNING", "QUEUED"}:
                job["phase"] = status.lower()
            state_save(state)
            run.execution.record({f"execution.adapter_partitions_20261107.jobs.{job['kind']}": job})
            if status not in TERMINAL:
                return
    if any(j["phase"] in {"dispatching", "dispatch_requires_inspection"} for j in state["jobs"]):
        raise RuntimeError("An earlier push needs inspection; never dispatch again")
    pending = next((j for j in state["jobs"] if j["phase"] == "pending"), None)
    if pending is None:
        state["phase"] = "awaiting_review"
        aggregate(state, plan)
        state_save(state)
        record_summary(state)
        return
    assert plan["source_sha256"] == run.sha(run.prior.SOURCE)
    assert plan["config_sha256"] == run.sha(run.EXP / "config.yaml")
    ensure_unused_kernel(pending["kernel"])
    raw = run.execution.kaggle("quota", "--format", "json").stdout
    quota = json.loads(raw[raw.index("[") :])
    state["last_quota"] = quota
    gpu = next(row for row in quota if row["resource"] == "GPU")
    if float(gpu["remaining"].removesuffix("h")) <= 0:
        state["waiting_for_new_job_quota"] = True
        state_save(state)
        return
    state["waiting_for_new_job_quota"] = False
    # record-exp updates metrics after each prior job; refresh immediately before
    # the push validator compares the package against current repository inputs.
    packages(pending["kind"])
    proof = run.load(ART / "packages.json")[pending["kind"]]
    root = run.EXP / "kaggle" / pending["kind"]
    assert run.sha(root / proof["metadata"]["code_file"]) == proof["sha256"]
    pending.update(phase="dispatching", attempted_at_jst=run.now())
    state_save(state)
    try:
        response = run.execution.make("push-kaggle-notebook", "NOTEBOOK=" + pending["kind"])
        match = re.search(r"Kernel version (\d+) successfully pushed", response.stdout)
        assert match and int(match[1]) == 1, "Ambiguous push response"
        pending.update(phase="submitted", pushed_at_jst=run.now())
        state_save(state)
        run.read(
            lambda: run.execution.verify_remote_metadata(pending["kind"], proof["metadata"], 1), 90
        )
        receipt = run.prior.ART / "kaggle_metadata" / f"{pending['kind']}-v1/kernel-metadata.json"
        assert run.load(receipt)["machine_shape"] == "NvidiaL4", "Unexpected GPU resource"
        pending["metadata_verified"] = True
    except BaseException:
        pending["phase"] = "dispatch_requires_inspection"
        state_save(state)
        raise
    state_save(state)
    run.execution.record(
        {f"execution.adapter_partitions_20261107.jobs.{pending['kind']}": pending}, "running"
    )
    record_summary(state)


def start():
    assert not STATE.exists(), "Already started; no duplicate runner"
    plan = run.load(PLAN)
    check = (ART / "check-exp.log").read_text()
    tests = (ART / "test-exp.log").read_text()
    assert "All checks passed" in check and " passed" in tests and "FAILED" not in tests
    assert run.load(ART / "preflight.json")["old_v3"]["version_status"]["status"] in TERMINAL
    assert len(run.load(ART / "packages.json")) == 5
    old = run.load(run.STATE)
    old.update(
        phase="user_cancelled",
        remote_status="CANCEL_ACKNOWLEDGED",
        stop_evidence=str(ART / "old_v3_stop.json"),
    )
    run.execution.save(run.STATE, old)
    run.execution.record(
        {
            "execution.comparison_v13_20261107.phase": "user_cancelled",
            "execution.comparison_v13_20261107.remote_status": "CANCEL_ACKNOWLEDGED",
            "execution.jobs.inference.3.phase": "user_cancelled",
            "execution.jobs.inference.3.remote_status": "CANCEL_ACKNOWLEDGED",
        }
    )
    state = dict(
        phase="running",
        authorization=plan["authorization"],
        jobs=[
            dict(
                kind=p["kind"],
                kernel=p["kernel"],
                version=1,
                phase="pending",
                tasks=len(p["public_ids"]) + len(p["confirm_ids"]),
            )
            for p in plan["partitions"]
        ],
    )
    state_save(state)
    detach_runner()


def detach_runner():
    log = (ART / "runner.log").open("ab", buffering=0)
    process = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "run"],
        cwd=run.prior.ROOT,
        env=run.execution.ENV,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )
    log.close()
    run.execution.save(ART / "runner.json", dict(pid=process.pid, started_at_jst=run.now()))
    print(json.dumps(dict(pid=process.pid, state=str(STATE))))


def recover_local_precheck():
    receipt = ART / "local_precheck_recovery.json"
    assert not receipt.exists(), "Local precheck recovery already used"
    previous = run.load(ART / "runner.json")
    assert not (Path("/proc") / str(previous["pid"])).exists(), "Previous runner still exists"
    with run.execution.execution_lock(ART / "execution.lock"):
        state = run.load(STATE)
        assert state["phase"] == "attention_required"
        first = state["jobs"][0]
        assert first["phase"] == "dispatch_requires_inspection"
        assert all(job["phase"] == "pending" for job in state["jobs"][1:])
        log = (ART / "runner.log").read_text()
        assert "prepared package is stale; metrics.json differs" in log
        assert ".venv/bin/kaggle kernels push" not in log
        assert "Kernel version" not in log
        ensure_unused_kernel(first["kernel"])
        run.execution.save(
            receipt,
            dict(
                at_jst=run.now(),
                previous_state=state,
                runner_log_sha256=run.sha(ART / "runner.log"),
                reason="Stale metrics rejected locally before Kaggle push; kernel absent",
                kaggle_push_attempts=0,
            ),
        )
        first.update(phase="pending", local_precheck_recovery=str(receipt))
        state.update(phase="running", error_type=None)
        state_save(state)
    detach_runner()


def observe():
    state = run.load(STATE)
    runner_info = run.load(ART / "runner.json")
    pid = runner_info["pid"]
    proc = Path("/proc") / str(pid)
    command = (
        (proc / "cmdline").read_bytes().replace(b"\x00", b" ").decode() if proc.exists() else None
    )
    with (ART / "execution.lock").open() as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock_held = True
        else:
            lock_held = False
            fcntl.flock(stream, fcntl.LOCK_UN)
    lock_details = []
    if proc.exists():
        for path in (proc / "fdinfo").iterdir():
            try:
                lock_details.extend(
                    line for line in path.read_text().splitlines() if line.startswith("lock:")
                )
            except FileNotFoundError:
                continue
    proof = dict(
        observed_at_jst=run.now(),
        phase=state["phase"],
        pid=pid,
        process_exists=proc.exists(),
        command=command,
        lock_held=lock_held,
        process_locks=lock_details,
        heartbeat=run.load(ART / "heartbeat.json") if (ART / "heartbeat.json").exists() else None,
        jobs=[],
    )
    for job in state["jobs"]:
        if job["phase"] == "pending":
            proof["jobs"].append(dict(kind=job["kind"], phase="pending", tasks=job["tasks"]))
            continue
        before = inspect(job)
        assert before["matches_latest_version"]
        code, stdout, stderr, expired = run.read_process(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
        )
        log = ART / f"{job['kind']}_v{job['version']}.log"
        log.write_text(stdout)
        log.with_suffix(".stderr").write_text(stderr)
        after = inspect(job)
        assert after["matches_latest_version"]
        events = []
        for line in stdout.splitlines():
            start = line.find("{")
            if start < 0:
                continue
            try:
                value, _ = json.JSONDecoder().raw_decode(line[start:])
            except ValueError:
                continue
            if isinstance(value, dict) and "stage" in value:
                events.append(value)
        proof["jobs"].append(
            dict(
                kind=job["kind"],
                remote=after,
                tasks=job["tasks"],
                log_sha256=run.sha(log),
                log_bytes=log.stat().st_size,
                log_returncode=code,
                log_window_expired=expired,
                latest_stage=events[-1]["stage"] if events else None,
                adapter_task_completions=len(
                    {
                        (e["group"], e["instance_id"])
                        for e in events
                        if e["stage"] == "comparison_task_finished" and e["variant"] == "adapter"
                    }
                ),
                baseline_verified=any(e["stage"] == "saved_baseline_verified" for e in events),
                inputs_verified=any(e["stage"] == "comparison_inputs_verified" for e in events),
                events=events,
            )
        )
    run.execution.save(ART / "observation.json", proof)
    run.execution.record(
        {
            "execution.adapter_partitions_20261107.observation": {
                k: v for k, v in proof.items() if k != "jobs"
            }
        }
    )
    print(json.dumps(proof, ensure_ascii=False))


def runner():
    with run.execution.execution_lock(ART / "execution.lock"):
        while True:
            state, plan = run.load(STATE), run.load(PLAN)
            try:
                cycle(state, plan)
            except BaseException as error:
                state.update(phase="attention_required", error_type=type(error).__name__)
                state_save(state)
                record_summary(state)
                raise
            run.execution.save(
                ART / "heartbeat.json",
                dict(pid=os.getpid(), at_jst=run.now(), phase=state["phase"]),
            )
            if state["phase"] != "running":
                return
            time.sleep(run.execution.config()["comparison"]["saved_base"]["poll_seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["preflight", "packages", "start", "run", "observe", "recover-local-precheck"],
    )
    args = parser.parse_args()
    {
        "preflight": preflight,
        "packages": packages,
        "start": start,
        "run": runner,
        "observe": observe,
        "recover-local-precheck": recover_local_precheck,
    }[args.action]()
