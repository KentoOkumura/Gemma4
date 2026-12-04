"""Partial output reuse requires exact provenance and complete, untampered results."""

import ast
import gzip
import importlib
import json
import signal
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("damage", [None, "missing", "duplicate", "sha", "escape", "name"])
@pytest.mark.parametrize("compression", ["gzip", "none"])
def test_private_catalog_input_is_exact_and_read_only(tmp_path, modules, damage, compression):
    transport = importlib.import_module("corpus_transport")
    root = tmp_path / "input"
    root.mkdir()
    name = "corpus_v4_output_urls.json.gz"
    path = root / name
    body = gzip.compress(b'{"version":4}') if compression == "gzip" else b'{"version":4}'
    path.write_bytes(body)
    config = {"catalog_filename": name, "catalog_sha256": modules.data_pipeline.file_sha(path)}
    config["catalog_compression"] = compression
    if damage == "missing":
        path.unlink()
    elif damage == "duplicate":
        (root / "second").mkdir()
        (root / "second" / name).write_bytes(body)
    elif damage == "sha":
        config["catalog_sha256"] = "wrong"
    elif damage == "escape":
        outside = tmp_path / "outside.gz"
        path.rename(outside)
        path.symlink_to(outside)
    elif damage == "name":
        config["catalog_filename"] = "../" + name
    if damage:
        with pytest.raises(ValueError, match="corpus_catalog_"):
            transport.read_corpus_catalog(root, config)
    else:
        assert transport.read_corpus_catalog(root, config) == {"version": 4}
        assert path.read_bytes() == body


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    return SimpleNamespace(
        **{
            n: importlib.import_module(n)
            for n in ("corpus_recovery", "data_pipeline", "data_deadline", "environment")
        }
    )


def fixture_corpus(tmp_path, modules):
    p = modules.data_pipeline
    source = tmp_path / "v4"
    tasks = [{"instance_id": n, "split": "train"} for n in ("good", "sphinx", "unsealed")]
    split = {"tasks": tasks, "counts": {"train": 3}}
    p.save_json(source / "split_manifest.json", split)
    contract = {
        "input": p.digest({"revision": "rev"}),
        "source": "old-source",
        "config": "old-config",
    }
    rows = []
    for task in tasks[:2]:
        good = task["instance_id"] == "good"
        audit = {**task, "environment_verified": good}
        if good:
            audit["teacher_tests"] = {"resolved": True}
        else:
            audit["reason"] = "test_runtime_input_path_escapes"
        examples = [{**task, "messages": ["example"]}] if good else []
        p.seal_issue(
            source / "task_audits" / task["instance_id"],
            {"task": p.digest(task), **contract},
            audit,
            examples,
        )
        rows.append(
            {
                **task,
                "environment_verified": good,
                "teacher_examples": len(examples),
                "reason": audit.get("reason"),
                "teacher_error": None,
                "teacher_rejection": None,
            }
        )
    p.save_json(source / "task_audits/unsealed/log.json", {"unfinished": True})
    plan = {
        "observed_results": rows,
        "expected_issues": 3,
        "revision": "rev",
        "contract": contract,
        "rerun_reasons": {"sphinx": "test_runtime_input_path_escapes"},
        "maximum_bytes": 10**6,
        "reserve_bytes": 0,
        "source_kernel": "owner/data",
        "source_version": 4,
    }
    return source, split, plan


def test_preserves_all_sealed_files_and_does_not_reuse_sphinx_or_unsealed(tmp_path, modules):
    m, p = modules.corpus_recovery, modules.data_pipeline
    source, split, plan = fixture_corpus(tmp_path, modules)
    originals = {f: f.read_bytes() for f in source.rglob("*") if f.is_file()}
    saved = tmp_path / "input/preserved"
    proof = m.preserve_corpus(source, saved, plan)
    assert proof["verified_issues"] == 2 and proof["retained_issues"] == 1
    assert proof["teacher_examples"] == 1 and proof["archived_issues"] == 1
    assert (saved / "history/sphinx/issue_checkpoint.json").exists()
    assert not (saved / "task_audits/unsealed").exists()
    assert all(f.read_bytes() == v for f, v in originals.items())
    config = {"external_data": {"revision": "rev"}, "runtime": {}, "experiment": {}}
    consumer = tmp_path / "package"
    consumer.mkdir()
    (consumer / (EXP.name + "_data.py")).write_text("new code")
    entry = {
        "input_root": str(tmp_path / "input"),
        "manifest_sha256": proof["manifest_sha256"],
        "plan_sha256": p.digest(plan),
        "source_contract": plan["contract"],
        "consumer_config_sha256": m.corpus_config_digest(config),
        "consumer_source_sha256": p.file_sha(consumer / (EXP.name + "_data.py")),
    }
    config["external_data"]["corpus_recovery"] = entry
    output = tmp_path / "resume"
    contracts = m.attach_corpus_recovery(
        config, output, split, {"revision": "rev"}, consumer, m.corpus_config_digest(config)
    )
    assert list(contracts) == ["good"]
    new = {
        "task": p.digest(split["tasks"][0]),
        "input": plan["contract"]["input"],
        "source": "new",
        "config": "new",
    }
    directory = output / "task_audits/good"
    assert p.resume_issue(directory, new, contracts["good"])[1][0]["instance_id"] == "good"
    with pytest.raises(ValueError, match="contract_mismatch"):
        p.resume_issue(directory, new)
    with pytest.raises(ValueError, match="inherited_identity"):
        p.resume_issue(directory, {**new, "input": "different"}, contracts["good"])
    (directory / "examples.json").write_text("[]")
    with pytest.raises(ValueError, match="content_mismatch"):
        p.resume_issue(directory, new, contracts["good"])


@pytest.mark.parametrize(
    "damage",
    [
        "content",
        "required_file",
        "contract",
        "task_order",
        "unobserved_seal",
        "symlink",
        "log",
        "rerun",
        "capacity",
    ],
)
def test_recovery_refuses_changed_or_incomplete_evidence(tmp_path, modules, damage):
    m, p = modules.corpus_recovery, modules.data_pipeline
    source, split, plan = fixture_corpus(tmp_path, modules)
    checkpoint_path = source / "task_audits/good/issue_checkpoint.json"
    checkpoint = json.loads(checkpoint_path.read_text())
    if damage == "content":
        (source / "task_audits/good/examples.json").write_text("[]")
    elif damage == "required_file":
        del checkpoint["files"]["audit.json"]
    elif damage == "contract":
        checkpoint["contract"]["source"] = "different-version"
    elif damage == "task_order":
        plan["observed_results"].reverse()
    elif damage == "unobserved_seal":
        p.save_json(source / "task_audits/unsealed/issue_checkpoint.json", checkpoint)
    elif damage == "symlink":
        f = source / "task_audits/good/audit.json"
        outside = tmp_path / "outside.json"
        outside.write_bytes(f.read_bytes())
        f.unlink()
        f.symlink_to(outside)
    elif damage == "log":
        plan["observed_results"][0]["teacher_examples"] = 10
    elif damage == "rerun":
        plan["rerun_reasons"]["sphinx"] = "other-error"
    else:
        plan["maximum_bytes"] = 1
    p.save_json(checkpoint_path, checkpoint)
    with pytest.raises((ValueError, RuntimeError)):
        m.preserve_corpus(source, tmp_path / "out", plan)
    assert not (tmp_path / "out/verification.json").exists()


def test_deadline_interrupts_command_and_restores_signal(modules):
    before = signal.getsignal(signal.SIGALRM)
    start = time.monotonic()
    with pytest.raises(modules.data_deadline.CorpusDeadline):
        with modules.data_deadline.CorpusTimeBudget(start + 0.1):
            modules.environment.run_task_command(
                [sys.executable, "-c", "import time; time.sleep(30)"], timeout=60
            )
    assert time.monotonic() - start < 5
    assert signal.getsignal(signal.SIGALRM) == before
    assert signal.getitimer(signal.ITIMER_REAL)[0] == 0


@pytest.mark.parametrize("already_expired", [False, True])
def test_notebook_deadline_keeps_later_cached_tasks_and_never_seals_interruption(
    tmp_path, modules, already_expired
):
    p, deadline = modules.data_pipeline, modules.data_deadline
    source = (EXP / (EXP.name + "_data.py")).read_text()
    assert source.index("DATA_STARTED = time.monotonic()") < source.index(
        "def prepare_official_wheel_input"
    )
    node = next(
        n
        for n in ast.parse(source).body
        if isinstance(n, ast.If)
        and any(isinstance(x, ast.Name) and x.id == "RECORDED" for x in ast.walk(n))
    )
    tasks = [{"instance_id": "new", "split": "train"}, {"instance_id": "cached", "split": "train"}]
    package = tmp_path / "package"
    package.mkdir()
    (package / (EXP.name + "_data.py")).write_text(source)
    current = {
        "task": p.digest(tasks[1]),
        "input": p.digest({}),
        "config": p.digest({}),
        "source": p.file_sha(package / (EXP.name + "_data.py")),
    }
    output = tmp_path / "out"
    p.seal_issue(
        output / "task_audits/cached",
        current,
        {**tasks[1], "environment_verified": True},
        [{**tasks[1]}],
    )
    closed = []

    class Environment:
        def __init__(self, *args):
            pass

        def install(self):
            raise deadline.CorpusDeadline()

        def close(self):
            closed.append(True)

    ns = {
        "__name__": "__main__",
        "SPLIT": {"tasks": tasks},
        "OUTPUT": output,
        "INPUT": tmp_path,
        "INPUT_MANIFEST": {},
        "DATA_CONFIG_CONTRACT": {},
        "PACKAGE_DIR": package,
        "INHERITED_CONTRACTS": {},
        "DATA_STARTED": time.monotonic() - (500 if already_expired else 0),
        "DATA_SESSION_SECONDS": 400,
        "DATA_ISSUE_LIMIT": 20,
        "DATA_DEADLINE": time.monotonic() + 10,
        "time": time,
        "CONFIG": {"external_data": {}},
        "json": json,
        "ExternalEnvironment": Environment,
        "CorpusDeadline": deadline.CorpusDeadline,
        "CorpusTimeBudget": deadline.CorpusTimeBudget,
    }
    for name in ("digest", "file_sha", "resume_issue", "seal_issue"):
        ns[name] = getattr(p, name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<replay-cell>", "exec"), ns)
    assert [a["instance_id"] for a in ns["AUDITS"]] == ["cached"]
    assert len(ns["EXAMPLES"]) == 1
    assert not (output / "task_audits/new/issue_checkpoint.json").exists()
    assert closed == ([] if already_expired else [True])


@pytest.mark.parametrize(
    "damage", [None, "version", "missing", "content", "host", "http", "size", "traversal"]
)
def test_kaggle_output_transport_is_bounded_and_keeps_unsealed_work_pending(
    tmp_path, modules, monkeypatch, damage
):
    monkeypatch.syspath_prepend(str(EXP))
    transport = importlib.import_module("corpus_transport")
    p = modules.data_pipeline
    source, split, plan = fixture_corpus(tmp_path, modules)
    catalog = {
        "kernel": plan["source_kernel"],
        "version": 4,
        "plan_sha256": p.digest(plan),
        "files": {},
    }
    bodies = {}
    for path in source.rglob("*"):
        if path.is_file():
            name = str(path.relative_to(source))
            url = "https://www.kaggleusercontent.com/private-read-reference/" + name
            catalog["files"]["artifacts/corpus/" + name] = url
            bodies[url] = path.read_bytes()
    calls = []

    class Response:
        status_code = 403 if damage == "http" else 200

        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def iter_content(self, *_):
            yield self.body

    class Session:
        def get(self, url, **kwargs):
            calls.append(url)
            assert kwargs["stream"] and kwargs["timeout"] == (30, 120)
            return Response(bodies[url])

    if damage == "version":
        catalog["version"] = 3
    elif damage == "missing":
        del catalog["files"]["artifacts/corpus/task_audits/good/examples.json"]
    elif damage == "content":
        bodies[catalog["files"]["artifacts/corpus/task_audits/good/examples.json"]] = b"[]"
    elif damage == "host":
        catalog["files"]["artifacts/corpus/split_manifest.json"] = "https://example.invalid/secret"
    elif damage == "size":
        plan["maximum_bytes"] = 1
        catalog["plan_sha256"] = p.digest(plan)
    elif damage == "traversal":
        url = catalog["files"]["artifacts/corpus/task_audits/good/issue_checkpoint.json"]
        checkpoint = json.loads(bodies[url])
        checkpoint["files"]["../../outside"] = "hash"
        bodies[url] = json.dumps(checkpoint).encode()
    output = tmp_path / "downloaded"
    if damage is not None:
        with pytest.raises((ValueError, RuntimeError)) as error:
            transport.download_corpus_source(catalog, output, plan, session=Session())
        assert "https://" not in str(error.value) and "private-read-reference" not in str(
            error.value
        )
        assert not list(output.rglob("*.partial"))
    else:
        transport.download_corpus_source(catalog, output, plan, session=Session())
        proof = modules.corpus_recovery.preserve_corpus(output, tmp_path / "preserved", plan)
        assert proof["teacher_examples"] == 1 and proof["retained_issues"] == 1
        assert not any("/unsealed/" in url for url in calls)
