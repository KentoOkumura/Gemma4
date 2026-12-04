"""Bind only verified, published teacher output to the training consumer; never push."""

import argparse
import ast
import base64
import copy
import fcntl
import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import jupytext
import yaml
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402
from api_deadline import read_with_deadline  # noqa: E402

OUTPUT = ART / "training_input_output_20261030"
WHEELS = ART / "training_wheels_availability_20261030.json"
BINDING = ART / "training_consumer_binding_20261030.json"
ASSESSMENT = ART / "training_input_assessment_20261030.json"


def now():
    return datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def wheels(api):
    dataset = "kentookumura/exp005-training-wheels"
    previous = load(ART / "dataset_registration_verification_20261020.json")
    rows = read_with_deadline(
        lambda: api.dataset_list(mine=True, search="exp005-training-wheels"), 90
    )
    row = next(r for r in rows if r and r.ref == dataset)
    status = read_with_deadline(lambda: api.dataset_status(dataset), 90)
    assert (
        status == "ready" and row.is_private and row.current_version_number == previous["version"]
    )

    def fetch():
        with api.build_kaggle_client() as client:
            request = ApiDownloadDatasetRequest()
            request.owner_slug, request.dataset_slug = dataset.split("/")
            request.dataset_version_number = row.current_version_number
            request.file_name = "input_manifest.json"
            response = client.datasets.dataset_api_client.download_dataset(request)
            content = bytearray()
            try:
                for chunk in response.iter_content(chunk_size=65536):
                    content.extend(chunk)
                    if len(content) > 2_000_000:
                        raise ValueError("wheel manifest exceeds small-file limit")
            finally:
                response.close()
            return bytes(content)

    raw = read_with_deadline(fetch, 90)
    actual = hashlib.sha256(raw).hexdigest()
    assert actual == previous["remote_manifest_sha256"]
    manifest = json.loads(raw)
    assert manifest["git_revisions"] == execution.config()["training"]["git_revisions"]
    (ART / "training_wheels_manifest_20261030.json").write_bytes(raw)
    report = dict(
        checked_at_jst=now(),
        dataset=dataset,
        version=row.current_version_number,
        private=row.is_private,
        status=status,
        manifest_sha256=actual,
        files=len(manifest["files"]),
        wheels=sum(p.endswith(".whl") for p in manifest["files"]),
        full_wheel_verification_at_training_start=True,
        bodies_downloaded=False,
    )
    execution.save(WHEELS, report)
    print(json.dumps(report))


def fetch_output(api):
    import run_audits_20261026 as runner

    job = load(ART / "training_input_run_20261030.json")
    assert job["phase"] == "complete" and job["proof"]["all_files_verified"]
    root = "artifacts/training_corpus/"
    for name in ("input_manifest.json", "training_input_validation.json", "diagnostics.json"):
        value, actual = read_with_deadline(
            lambda name=name: runner.chain.repair.fetch_json(
                api, job["kernel"], 1, root + name, OUTPUT
            ),
            90,
        )
        if name == "input_manifest.json":
            assert actual == job["proof"]["manifest_sha256"]
            assert value["execution_finished"] is True
            assert value["processed_issues"] == value["expected_issues"] == 5219
        else:
            manifest = load(OUTPUT / root / "input_manifest.json")
            assert actual == manifest["files"][name]
    validation = load(OUTPUT / root / "training_input_validation.json")
    assert validation == job["proof"]["training_input_validation"]
    print(json.dumps(dict(phase="published_output_verified", validation=validation)))


def bind():
    assert not BINDING.exists(), "Binding already recorded"
    job = load(ART / "training_input_run_20261030.json")
    proof = job["proof"]
    root = OUTPUT / "artifacts/training_corpus"
    assert (
        job["phase"] == "complete" and sha(root / "input_manifest.json") == proof["manifest_sha256"]
    )
    wheel = load(WHEELS)
    assert wheel["status"] == "ready"
    config = execution.config()
    before = copy.deepcopy(config)
    execution.save(ART / "training_consumer_config_before_20261030.json", before)
    train_source = EXP / f"{EXP.name}_train.py"
    train_notebook = train_source.with_suffix(".ipynb")
    protected = load(ART / "training_input_prepared_20261030.json")["protected_files"]
    assert all(sha(p) == expected for p, expected in protected.items())
    source = train_source.read_text()
    original_source_sha = sha(train_source)
    module = (EXP / "training.py").read_text()
    definitions = {
        n.name: ast.get_source_segment(module, n)
        for n in ast.parse(module).body
        if isinstance(n, ast.FunctionDef)
    }
    nodes = {n.name: n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
    source = source.replace(
        ast.get_source_segment(source, nodes["install_training_wheels"]),
        definitions["install_training_wheels"],
    )
    source = source.replace(
        "def verify_tokenizers(",
        definitions["resolve_training_corpus"] + "\n\n\ndef verify_tokenizers(",
        1,
    )
    source = source.replace(
        'CORPUS = Path(CONFIG["training"]["corpus_dir"])',
        "CORPUS = resolve_training_corpus(CONFIG)",
    )
    train_source.write_text(source)
    jupytext.write(jupytext.read(train_source), train_notebook)
    kernel = job["kernel"]
    owner, slug = kernel.split("/")
    directories = [
        f"/kaggle/input/notebooks/{owner}/{slug}/artifacts/training_corpus",
        f"/kaggle/input/{slug}/artifacts/training_corpus",
    ]
    config["training"].update(
        corpus_dir=directories[0],
        wheel_manifest_sha256=wheel["manifest_sha256"],
        corpus_input=dict(
            kernel=kernel,
            version=1,
            manifest_sha256=proof["manifest_sha256"],
            expected_issues=5219,
            input_dirs=directories,
        ),
    )
    runtime = config["runtime"]["kaggle"]["train"]
    runtime["kernel_sources"] = [*runtime.get("kernel_sources", []), kernel]
    runtime["dataset_sources"] = [*runtime["dataset_sources"], wheel["dataset"]]
    runtime.update(
        include_experiment_sources=False,
        bootstrap_files=["config.yaml", train_source.name],
    )
    # Only input transport/identity and packaging changed, not the learning conditions.
    old_training = before["training"]
    comparable = {
        k: v
        for k, v in config["training"].items()
        if k not in {"corpus_input", "wheel_manifest_sha256", "corpus_dir"}
    }
    assert comparable == {k: v for k, v in old_training.items() if k != "corpus_dir"}
    assert all(
        config["runtime"]["kaggle"][k] == v
        for k, v in before["runtime"]["kaggle"].items()
        if k != "train"
    )
    assert all(
        sha(p) == expected
        for p, expected in protected.items()
        if Path(p) not in {train_source, train_notebook}
    )
    execution.write_config(config)
    execution.save(
        BINDING,
        dict(
            at_jst=now(),
            kernel=kernel,
            version=1,
            manifest_sha256=proof["manifest_sha256"],
            input=config["training"]["corpus_input"],
            training_wheels=wheel,
            original_source_sha256=original_source_sha,
            source_sha256=sha(train_source),
            notebook_sha256=sha(train_notebook),
            producer_sources_unchanged=True,
            training_conditions_unchanged=True,
            training_started=False,
            automation_status="PAUSED",
        ),
    )
    print("Training consumer bound; GPU training not launched")


def package_check():
    config = execution.config()
    directory = EXP / "kaggle/train"
    metadata = load(directory / "kernel-metadata.json")
    notebook_path = directory / metadata["code_file"]
    notebook = load(notebook_path)
    assert notebook["cells"][1:] == load(EXP / f"{EXP.name}_train.ipynb")["cells"]
    assert metadata["kernel_sources"] == config["runtime"]["kaggle"]["train"]["kernel_sources"]
    assert load(WHEELS)["dataset"] in metadata["dataset_sources"]
    assert metadata["enable_gpu"] and not metadata["enable_internet"] and metadata["is_private"]
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == {"config.yaml", "project.yml", f"{EXP.name}_train.py"}
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = z.read(name)
            assert (
                len(raw) == expected["bytes"]
                and hashlib.sha256(raw).hexdigest() == expected["sha256"]
            )
        assert yaml.safe_load(z.read("config.yaml")) == config
        assert z.read(f"{EXP.name}_train.py") == (EXP / f"{EXP.name}_train.py").read_bytes()
    report = dict(
        at_jst=now(),
        package_sha256=sha(notebook_path),
        metadata_sha256=sha(directory / "kernel-metadata.json"),
        metadata=metadata,
        all_embedded_files_verified=True,
        notebook_matches_source=True,
        pushed=False,
    )
    execution.save(ART / "training_consumer_package_checked_20261030.json", report)
    print(json.dumps(report))


def record():
    job = load(ART / "training_input_run_20261030.json")
    proof = job["proof"]
    receipt = OUTPUT / "artifacts/training_input_verification.json"
    manifest = OUTPUT / "artifacts/training_corpus/input_manifest.json"
    plan = load(ART / "training_input_plan_20261030.json")
    assert (
        job["phase"] == "complete" and job["observation"]["version_status"]["status"] == "COMPLETE"
    )
    assert job["proof_sha256"] == sha(receipt) and proof == load(receipt)
    assert sha(manifest) == proof["manifest_sha256"]
    assert proof["all_files_verified"] and proof["rows_unchanged"] and proof["execution_finished"]
    assert len(proof["source_receipts"]) == len(plan["sources"]) == 13
    for spec, source in zip(plan["sources"], proof["source_receipts"], strict=True):
        assert all(
            source[k] == spec[k]
            for k in ("name", "kernel", "version", "manifest_sha256", "teacher_examples")
        )
        assert source["all_files_verified"] and source["processed_issues"] == len(spec["task_ids"])
    checks = {}
    for target in ("check-exp", "test-exp", "validate-exp"):
        path = ART / f"training_consumer_{target}_20261030.log"
        text = path.read_text()
        assert "FAILED" not in text and "Traceback" not in text
        if target == "test-exp":
            assert re.search(r"\b\d+ passed", text) and " failed" not in text
        elif target == "check-exp":
            assert "files already formatted" in text
        else:
            assert "experiment validation passed (strict)" in text
        checks[target] = dict(path=str(path), sha256=sha(path), tail=text[-500:])
    binding = load(BINDING)
    package = load(ART / "training_consumer_package_checked_20261030.json")
    assert package["all_embedded_files_verified"] and not package["pushed"]
    assert binding["manifest_sha256"] == proof["manifest_sha256"]
    protected = load(ART / "training_input_prepared_20261030.json")["protected_files"]
    assert all(
        sha(p) == expected
        for p, expected in protected.items()
        if Path(p).stem != f"{EXP.name}_train"
    )
    proc = Path(f"/proc/{job['launcher_pid']}")
    cmdline = (proc / "cmdline").read_bytes() if proc.exists() else b""
    local = dict(
        launcher_pid=job["launcher_pid"],
        pid_exists=proc.exists(),
        controller_running=b"run_training_input_20261030.py" in cmdline,
    )
    with (ART / "execution.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            local["execution_lock"] = "held"
        else:
            local["execution_lock"] = "free"
            fcntl.flock(lock, fcntl.LOCK_UN)
    report = dict(
        at_jst=now(),
        phase="training_input_verified",
        kernel=job["kernel"],
        version=1,
        processed_issues=proof["processed_issues"],
        teacher_examples=proof["teacher_examples"],
        source_files_verified=proof["source_files_verified"],
        output_files_verified=proof["output_files_verified"],
        source_manifest_count=13,
        manifest_sha256=proof["manifest_sha256"],
        verification_receipt=str(receipt),
        verification_receipt_sha256=sha(receipt),
        input_validation=proof["training_input_validation"],
        environment_verified=proof["environment_verified"],
        rows_unchanged=True,
        source_outputs_kept_intact=True,
        all_files_verified=True,
        training_binding=str(BINDING),
        training_package=package,
        training_wheels=load(WHEELS),
        tests=checks,
        local_process=local,
        training_started=False,
        inference_started=False,
        automation_status="PAUSED",
        experiment_decision="pending",
    )
    execution.save(ASSESSMENT, report)
    execution.record(
        {
            "execution.corpus_parallel.phase": report["phase"],
            "execution.training_input": report,
            "execution.runner": dict(
                process_id=job["launcher_pid"],
                state="running" if local["controller_running"] else "controller_finished",
                entrypoint=str(
                    ROOT / "studies/exp005_implementation/run_training_input_20261030.py"
                ),
                lock=str(ART / "execution.lock"),
                heartbeat=str(ART / "training_input_run_20261030.json"),
            ),
        },
        status="running",
    )
    counts = proof["training_input_validation"]["example_counts"]
    link = "[教師データ統合と学習入力確認](artifacts/training_input_assessment_20261030.json)"
    message = (
        f"{report['at_jst']} 統合Notebook v1はCOMPLETE。"
        f"13保存元の全{proof['source_files_verified']}ファイルとmanifestを"
        "Kaggle上で再検証し、5219課題の処理結果から教師2148例"
        f"（train {counts['train']}、dev {counts.get('dev', 0)}）を統合。"
        "課題・編集操作・token列の重複、リポジトリ分割の重複、confirm教師混入は0。元のtoken・label・maskを維持。"
        "統合出力と学習wheel Datasetのmanifest SHAを固定してtrain入力へ接続し、"
        "送信前パッケージを検証。"
        "学習条件は維持。GPU学習・比較は未開始、定期監視PAUSED。 " + link
    )
    next_action = (
        "確認済み教師データとwheel入力を使う学習NotebookのGPU実行へ進む。"
        "実行前にGPU枠を確認し、実機でモデル・依存スタックと学習の成立を検証する。"
    )
    for name, current, heading, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        # Retain the original dispatch event in chronological history.
        dispatch = re.findall(r"^- .*教師統合CPU Notebook初回v1.*$", text, re.M)
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + " " + link + "\n",
            text,
            count=1,
            flags=re.S,
        )
        marker = f"## {history}\n\n"
        addition = "- " + message + "\n\n"
        for event in dispatch:
            if event not in text:
                addition += event + "\n\n"
        path.write_text(text.replace(marker, marker + addition, 1))
    path = EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$", "- 次: " + next_action + " " + link, path.read_text(), count=1, flags=re.M
    )
    marker = "## 実行入口\n\n"
    entry = (
        "- 教師データ統合v1は終了済み。学習入力の固定SHA・検査結果は"
        + link
        + "を参照する。学習Notebookのパッケージは準備済み、GPU実行は未開始。\n"
    )
    text = text.replace(marker, marker + entry, 1)
    text = text.replace(
        "並列生成の出力を検証・統合する前には起動しない。",
        "旧data出力を前提とするため、そのまま再開せず、"
        "確認済み統合出力に接続したtrain Notebookを使う。",
    )
    path.write_text(text)
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in {"tests", "training_package"}},
            ensure_ascii=False,
        )
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["wheels", "fetch", "bind", "package-check", "record"])
    action = parser.parse_args().action
    if action in {"wheels", "fetch"}:
        api = KaggleApi()
        api.authenticate()
        (wheels if action == "wheels" else fetch_output)(api)
    elif action == "bind":
        bind()
    elif action == "package-check":
        package_check()
    else:
        record()


if __name__ == "__main__":
    main()
