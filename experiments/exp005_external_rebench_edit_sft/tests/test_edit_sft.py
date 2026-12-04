from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXPERIMENT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location("exp005_" + name, EXPERIMENT / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


DATA = module("data_pipeline")
TRAIN = module("training")
EVAL = module("evaluation")
ENV = module("environment")
CONFIG = yaml.safe_load((EXPERIMENT / "config.yaml").read_text())


def test_cuda_runtime_wheel_link_resolves_lcudart_before_extension_build(tmp_path, monkeypatch):
    compiler = shutil.which("c++")
    if compiler is None:
        pytest.skip("C++ compiler is needed for the actual -lcudart link regression")
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    build = module("prepare_training_wheels")
    library_dir = tmp_path / "toolkit/lib"
    library_dir.mkdir(parents=True)
    runtime = library_dir / "libcudart.so.13"
    subprocess.run(
        [compiler, "-shared", "-fPIC", "-x", "c++", "-", "-o", str(runtime)],
        input='extern "C" int cudaRuntimeGetVersion(int* v) { *v=13000; return 0; }',
        text=True,
        check=True,
    )
    with pytest.raises(subprocess.CalledProcessError):
        build.check_cuda_linker(library_dir.parent, tmp_path / "probe")
    receipt = build.link_cuda_runtime(library_dir.parent)
    assert receipt["target"] == "libcudart.so.13"
    assert (library_dir / "libcudart.so").is_symlink()
    build.check_cuda_linker(library_dir.parent, tmp_path / "probe")


def test_missing_cuda_runtime_is_rejected_before_compiling(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    build = module("prepare_training_wheels")
    with pytest.raises(FileNotFoundError, match="CUDA runtime"):
        build.link_cuda_runtime(tmp_path)


def test_execution_lock_recovers_after_stale_pid_and_prevents_duplicate_workers(tmp_path):
    execution = module("run_execution")
    lock = tmp_path / "execution.lock"
    lock.write_text("999999")
    with execution.execution_lock(lock):
        with pytest.raises(RuntimeError, match="Another"):
            with execution.execution_lock(lock):
                pass
    with execution.execution_lock(lock):
        assert lock.read_text().isdigit()


def test_build_monitor_uses_current_version_and_ignores_failed_history(tmp_path, monkeypatch):
    execution = module("run_execution")
    monkeypatch.setattr(execution, "EXPERIMENT", tmp_path)
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    (tmp_path / "metrics.json").write_text(
        json.dumps(
            {
                "evidence": {
                    "execution": {
                        "build": {
                            "kernel": "kentookumura/exp005-external-rebench-edit-sft-build",
                            "version": 4,
                        }
                    }
                }
            }
        )
    )
    (tmp_path / "kaggle_build_v3.log").write_text("PapermillExecutionError")
    supervisor = execution.PreparationSupervisor()
    supervisor.log.write_text("Current build is compiling")
    supervisor.build_process = SimpleNamespace(poll=lambda: None)
    supervisor.check_build()
    assert supervisor.version == 4
    assert json.loads((tmp_path / "execution_heartbeat.json").read_text())["build_version"] == 4
    supervisor.log.write_text("PapermillExecutionError")
    with pytest.raises(RuntimeError, match="Build v4 failed"):
        supervisor.check_build()


def test_failed_preparation_step_is_reported_instead_of_waiting_forever(tmp_path, monkeypatch):
    execution = module("run_execution")
    monkeypatch.setattr(execution, "build_spec", lambda: ("kentookumura/build", 4))
    supervisor = execution.PreparationSupervisor()
    monkeypatch.setattr(
        supervisor, "start", lambda *args: SimpleNamespace(poll=lambda: 7, returncode=7)
    )
    with pytest.raises(RuntimeError, match="exited with 7"):
        supervisor.run_step("prepare_external_inputs.py", tmp_path / "input.log")


def test_failed_build_allows_supervisor_to_clean_up_its_own_input_process(tmp_path, monkeypatch):
    execution = module("run_execution")
    monkeypatch.setattr(execution, "build_spec", lambda: ("kentookumura/build", 4))
    supervisor = execution.PreparationSupervisor()
    process = subprocess.Popen(["sleep", "60"], start_new_session=True)
    supervisor.children.append(process)
    monkeypatch.setattr(supervisor, "start", lambda *args: process)

    def failed_build():
        raise RuntimeError("Build failed")

    monkeypatch.setattr(supervisor, "check_build", failed_build)
    try:
        with pytest.raises(RuntimeError, match="Build failed"):
            supervisor.run_step("prepare_external_inputs.py", tmp_path / "input.log")
    finally:
        supervisor.close()
    assert process.poll() is not None


@pytest.mark.parametrize("remaining", ["0.00h", "0.30h", "0.70h", "6.00h", "45.00h"])
@pytest.mark.parametrize("multiplier", [1, 2])
def test_weekly_gpu_quota_does_not_shorten_a_notebook_session(remaining, multiplier):
    execution = module("run_execution")
    quota = [{"resource": "GPU", "remaining": remaining}]
    assert execution.quota_seconds(quota, multiplier) == 12 * 3600
    assert execution.quota_seconds(quota, multiplier, session_limit=3600) == 3600


def test_notebook_session_must_allow_its_checkpoint_save_margin():
    execution = module("run_execution")
    with pytest.raises(ValueError, match="Notebook session limit"):
        execution.notebook_session_seconds(session_limit=600, save_margin=600)


def test_evaluation_stops_before_another_task_exceeds_the_session(monkeypatch):
    config = copy.deepcopy(CONFIG)
    config["runtime"]["gpu_session_limit_seconds"] = 4000
    monkeypatch.setattr(EVAL.time, "monotonic", lambda: 2000)
    EVAL.check_evaluation_window(config, 0)
    with pytest.raises(EVAL.EvaluationWindowExpired):
        EVAL.check_evaluation_window(config, 0, external=True)


def test_partial_training_retains_latest_complete_checkpoint(tmp_path, monkeypatch):
    import hashlib
    import io

    config = copy.deepcopy(CONFIG)
    config["training"]["resume_from"] = None
    repair_checks = []
    supplement_checks = []
    monkeypatch.setattr(
        TRAIN,
        "verify_training_dependency_supplement",
        lambda settings: supplement_checks.append(settings) or {},
    )
    monkeypatch.setattr(
        TRAIN,
        "apply_training_dependency_repairs",
        lambda settings, verify_only=False: repair_checks.append(verify_only) or {},
    )
    contract = {"fixed_epoch": "same"}
    expected = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
    checkpoint = tmp_path / "checkpoint-100"
    checkpoint.mkdir()
    (checkpoint / "exp005_contract.json").write_text(json.dumps({"sha256": expected}))
    (checkpoint / "exp005_progress.json").write_text(json.dumps({"optimizer_steps": 100}))
    for name in ("trainer_state.json", "scheduler.pt"):
        (checkpoint / name).touch()
    (tmp_path / "checkpoint-200").mkdir()
    monkeypatch.setattr(
        TRAIN.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(stdout=io.StringIO("saved\n"), wait=lambda: 0),
    )
    result = TRAIN.launch_training(config, {}, "# plugin", contract, tmp_path)
    assert repair_checks == [True]
    assert supplement_checks == [config]
    assert result["epoch_complete"] is False
    assert result["resume_checkpoint"] == "checkpoint-100"
    assert result["progress"]["optimizer_steps"] == 100


def task(repo="owner/library", instance_id="library-1", patch=None):
    return {
        "repo": repo,
        "instance_id": instance_id,
        "language": "python",
        "license": "MIT",
        "base_commit": "1" * 40,
        "problem_statement": "Fix the increment function.",
        "patch": patch
        or "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-old\n+new\n",
        "test_patch": "test specification",
        "install_config": {"install": [], "test_cmd": "pytest tests/test_a.py"},
        "FAIL_TO_PASS": ["tests/test_a.py::test_a"],
        "PASS_TO_PASS": [],
        "split": "train",
    }


def ancestry(rows, parents=None):
    parents = parents or {}
    return {
        row["repo"].lower(): {"source": parents.get(row["repo"], row["repo"]), "verified": True}
        for row in rows
    }


def test_split_is_stable_and_never_expands_an_issue_across_splits():
    rows = [task(f"owner/repo{i}", f"issue{i}") for i in range(20)]
    result = DATA.split_tasks(rows, [], ancestry(rows), CONFIG["external_data"])
    reversed_result = DATA.split_tasks(rows[::-1], [], ancestry(rows), CONFIG["external_data"])
    assert result["counts"] == {"train": 16, "dev": 2, "confirm": 2}
    assert {row["instance_id"]: row["split"] for row in result["tasks"]} == {
        row["instance_id"]: row["split"] for row in reversed_result["tasks"]
    }


def test_public_forks_and_connected_duplicates_are_removed_before_filtering():
    public = task("public/library", "public-1")
    fork = task("fork/library", "fork-1")
    duplicate = task("elsewhere/library", "public-1")
    duplicate["license"] = "UNKNOWN"
    linked = task("elsewhere/library", "different-2")
    rows = [fork, duplicate, linked]
    result = DATA.split_tasks(
        rows,
        [public],
        ancestry([*rows, public], {"fork/library": "public/library"}),
        CONFIG["external_data"],
    )
    assert result["tasks"] == []
    assert all(
        row["reason"] == "public_repository_or_connected_duplicate" for row in result["excluded"]
    )


def test_unverified_fork_metadata_fails_closed():
    with pytest.raises(ValueError, match="Fork ancestry"):
        DATA.split_tasks([task()], [], {}, CONFIG["external_data"])


def test_unavailable_repository_and_connected_issue_are_excluded():
    rows = [task("missing/repository", "one"), task("available/repository", "two")]
    for row in rows:
        row["commit_sha"] = "same-original-fix"
    metadata = ancestry(rows)
    metadata["missing/repository"] = {
        "verified": False,
        "source": "missing/repository",
        "unavailable_reason": "github_repository_http_404",
    }
    result = DATA.split_tasks(rows, [], metadata, CONFIG["external_data"])
    assert result["tasks"] == []
    assert {row["reason"] for row in result["excluded"]} == {
        "unverified_repository_metadata_or_connected_duplicate"
    }


def test_near_patch_merges_only_with_matching_base_code():
    old = " ".join("word" + str(i) for i in range(200))
    patch = (
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-"
        + old
        + "\n+updated = True\n"
    )
    first = task("one/repo", "1", patch)
    second = task("two/repo", "2", patch.replace("word199", "different199"))
    first["base_code_fingerprints"] = ["base"]
    second["base_code_fingerprints"] = ["base"]
    rows = [first, second]
    result = DATA.split_tasks(rows, [], ancestry(rows), CONFIG["external_data"])
    assert len(result["tasks"]) == 1
    assert result["tasks"][0]["group_repos"] == ["one/repo", "two/repo"]
    second["base_code_fingerprints"] = ["unrelated"]
    result = DATA.split_tasks(rows, [], ancestry(rows), CONFIG["external_data"])
    assert len(result["tasks"]) == 2


def test_short_common_patch_does_not_join_unrelated_repositories():
    rows = [task("a/repo", "1"), task("b/repo", "2")]
    result = DATA.split_tasks(rows, [], ancestry(rows), CONFIG["external_data"])
    assert len(result["group_splits"]) == 2


def test_unknown_license_is_explicitly_excluded():
    row = task()
    row["license"] = None
    result = DATA.split_tasks([row], [], ancestry([row]), CONFIG["external_data"])
    assert result["excluded"][0]["reason"] == "unsupported_or_unknown_license"


def test_reverse_hunks_and_multifile_teacher_preserve_gold(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\nunchanged = 0\ny = 2\n")
    (tmp_path / "b.py").write_text("value = False\n")
    patch = (
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
        "@@ -1 +1 @@\n-x = 1\n+x = 10\n"
        "@@ -3 +3 @@\n-y = 2\n+y = 20\n"
        "diff --git a/b.py b/b.py\n--- a/b.py\n+++ b/b.py\n"
        "@@ -1 +1 @@\n-value = False\n+value = True\n"
    )
    operations, expected = DATA.plan_edits(tmp_path, patch)
    assert [row["arguments"]["filepath"] for row in operations] == ["a.py", "a.py", "b.py"]
    assert operations[0]["start"] > operations[1]["start"]
    for operation in operations:
        args = operation["arguments"]
        path = tmp_path / args["filepath"]
        path.write_text(path.read_text().replace(args["old_string"], args["new_string"], 1))
    assert all((tmp_path / name).read_text() == text for name, text in expected.items())


def test_ambiguous_edit_is_widened(tmp_path):
    (tmp_path / "a.py").write_text("left\nsame\nright\nsame\n")
    patch = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -2 +2 @@\n-same\n+changed\n"
    operations, _ = DATA.plan_edits(tmp_path, patch)
    assert "left\n" in operations[0]["arguments"]["old_string"]


def test_new_file_uses_write_file(tmp_path):
    patch = (
        "diff --git a/new.py b/new.py\nnew file mode 100644\n"
        "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+new = True\n"
    )
    operations, expected = DATA.plan_edits(tmp_path, patch)
    assert operations[0]["name"] == "write_file"
    assert expected == {"new.py": "new = True\n"}


@pytest.mark.parametrize(
    "patch",
    [
        "diff --git a/a.py b/a.py\ndeleted file mode 100644\n--- a/a.py\n+++ /dev/null\n",
        "diff --git a/a.py b/b.py\nrename from a.py\nrename to b.py\n",
        "diff --git a/a.py b/a.py\nGIT binary patch\n",
        "diff --git a/tests/test_a.py b/tests/test_a.py\n"
        "--- a/tests/test_a.py\n+++ b/tests/test_a.py\n@@ -1 +1 @@\n-a\n+b\n",
        "diff --git a/a.py b/../escape\n--- a/a.py\n+++ b/../escape\n@@ -1 +1 @@\n-a\n+b\n",
    ],
)
def test_unsupported_or_unsafe_teacher_is_rejected(patch):
    with pytest.raises(ValueError):
        DATA.patch_sections(patch)


class CharacterTokenizer:
    chat_template = "character-tokenizer-test-template"

    def apply_chat_template(self, messages, **kwargs):
        assert kwargs["enable_thinking"] is True
        assert kwargs["tools"] == ["all_parent_tools"]
        rendered = []
        for message in messages:
            role = "model" if message["role"] == "assistant" else message["role"]
            text = f"<|turn>{role}\n" + message.get("content", "")
            if message.get("tool_calls"):
                call = message["tool_calls"][0]["function"]
                text += (
                    "<|tool_call>call:"
                    + call["name"]
                    + json.dumps(call["arguments"])
                    + "<tool_call|>"
                )
            rendered.append(
                text + ("<|tool_response>" if message.get("tool_calls") else "<turn|>\n")
            )
        return "".join(rendered)

    def __call__(self, rendered, **kwargs):
        return {
            "input_ids": [ord(char) for char in rendered],
            "offset_mapping": [(i, i + 1) for i in range(len(rendered))],
        }

    def decode(self, ids, **kwargs):
        return "".join(chr(i) for i in ids)


def test_only_current_tool_boundaries_and_arguments_are_supervised():
    messages = [
        {"role": "user", "content": "Problem in full"},
        DATA.call_message("edit_file", {"old_string": "previous"}, 1),
        DATA.response_message("edit_file", {"status": "ok"}, 1),
        DATA.call_message("edit_file", {"old_string": "current"}, 2),
    ]
    row = DATA.tokenize_edit(CharacterTokenizer(), messages, ["all_parent_tools"], 8192)
    selected = "".join(chr(value) for value in row["labels"] if value != -100)
    assert selected.startswith("<|tool_call>") and selected.endswith("<tool_call|>")
    assert "current" in selected and "previous" not in selected
    assert "thought" not in selected and "<turn|>" not in selected
    assert row["labels"][0] == -100


def test_tool_marker_in_source_does_not_shift_the_loss_boundary():
    message = DATA.call_message("write_file", {"content": "<|tool_call>literal"}, 1)
    row = DATA.tokenize_edit(CharacterTokenizer(), [message], ["all_parent_tools"], 8192)
    text = "".join(chr(value) for value in row["labels"] if value != -100)
    assert text.startswith("<|tool_call>call:write_file")


def test_no_mid_target_truncation():
    message = DATA.call_message("write_file", {"content": "x" * 100}, 1)
    assert DATA.tokenize_edit(CharacterTokenizer(), [message], ["all_parent_tools"], 10) is None


def test_padding_examples_have_no_loss_and_preserve_all_real_examples():
    rows = [
        {"input_ids": [1, 2, 3], "labels": [-100, 2, 3], "attention_mask": [1, 1, 1]}
        for _ in range(17)
    ]
    padded, real = TRAIN.pad_epoch(rows, 16, 0, 20261014)
    assert real == 17 and len(padded) == 32
    assert all(all(label == -100 for label in row["labels"]) for row in padded[17:])
    assert sum(label != -100 for row in padded for label in row["labels"]) == 34
    assert TRAIN.training_steps(real, 16) == 2


def test_profiles_keep_training_contract_and_no_control_retraining():
    kaggle = TRAIN.axolotl_config(CONFIG, "kaggle", "/model", "/tokenizer", "/data", "/out")
    colab = TRAIN.axolotl_config(CONFIG, "colab", "/model", "/tokenizer", "/data", "/out")
    assert kaggle["fsdp_version"] == 2 and kaggle["fsdp_config"]["offload_params"]
    assert "fsdp_version" not in colab
    assert kaggle["gradient_accumulation_steps"] * 4 == colab["gradient_accumulation_steps"] == 16
    assert kaggle["datasets"][0]["type"] is None
    assert kaggle["accelerator_config"]["gradient_accumulation_kwargs"]["sync_each_batch"]
    assert not kaggle["sample_packing"] and not kaggle["load_in_4bit"]
    assert kaggle["lora_r"] == 16 and kaggle["sequence_len"] == 8192


def test_colab_40gb_is_rejected(monkeypatch):
    monkeypatch.setattr(
        TRAIN.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout="NVIDIA A100-SXM4-40GB, 40960\n"),
    )
    with pytest.raises(RuntimeError, match="hardware"):
        TRAIN.check_training_hardware(CONFIG["training"]["profiles"]["colab"])


def test_manifest_rejects_data_change_and_traversal(tmp_path):
    (tmp_path / "data").write_text("fixed")
    manifest = {"revision": "pin", "files": {"data": DATA.file_sha(tmp_path / "data")}}
    DATA.save_json(tmp_path / "input_manifest.json", manifest)
    TRAIN.verify_input_manifest(tmp_path, "pin")
    (tmp_path / "data").write_text("changed")
    with pytest.raises(ValueError, match="mismatch"):
        TRAIN.verify_input_manifest(tmp_path, "pin")
    manifest["files"] = {"../escape": "x"}
    DATA.save_json(tmp_path / "input_manifest.json", manifest)
    with pytest.raises(ValueError, match="traversal"):
        TRAIN.verify_input_manifest(tmp_path, "pin")


def test_paired_results_keep_missing_and_error_tasks_in_denominator():
    base = [
        {"instance_id": "a", "resolved": False, "state": "finished"},
        {"instance_id": "b", "resolved": True, "state": "finished"},
    ]
    adapter = [{"instance_id": "a", "resolved": True, "state": "finished"}]
    result = DATA.paired_readout(base, adapter, ["a", "b", "c"])
    assert result["denominator"] == 3 and not result["execution_complete"]
    assert result["improved"] == result["regressed"] == 1
    assert result["missing_ids"] == ["b", "c"]
    adapter.append({"instance_id": "b", "resolved": False, "state": "error"})
    assert DATA.paired_readout(base, adapter, ["a", "b"])["execution_error_ids"] == ["b"]


def test_repeat_rule_and_no_automatic_adoption():
    public = {"execution_complete": True, "improved": 3, "regressed": 1}
    external = {"execution_complete": True, "improved": 5, "regressed": 0}
    assert (
        EVAL.comparison_decision(public, external, 1, CONFIG)["action"]
        == "repeat_both_conditions_all_tasks"
    )
    assert (
        EVAL.comparison_decision(public, external, 3, CONFIG)["action"]
        == "present_evidence_for_user_judgment"
    )


def test_comparison_resume_refuses_changed_patch(tmp_path):
    EVAL.initialize_comparison(tmp_path, {"config": "same"}, None)
    (tmp_path / "agent.patch").write_text("original")
    EVAL.seal_comparison(tmp_path)
    EVAL.initialize_comparison(tmp_path, {"config": "same"}, None)
    (tmp_path / "agent.patch").write_text("tampered")
    with pytest.raises(ValueError, match="content_mismatch"):
        EVAL.initialize_comparison(tmp_path, {"config": "same"}, None)


def test_checkpoint_contract_does_not_extend_schedule_or_change_data():
    original = TRAIN.checkpoint_contract(CONFIG, {"sha": "data"}, {"sha": "model"})
    changed = copy.deepcopy(CONFIG)
    changed["training"]["resume_from"] = "/resume"
    changed["training"]["job_deadline_unix"] = 9999
    assert TRAIN.checkpoint_contract(changed, {"sha": "data"}, {"sha": "model"}) == original
    changed["training"]["epochs"] = 2
    assert TRAIN.checkpoint_contract(changed, {"sha": "data"}, {"sha": "model"}) != original


def test_junit_missing_skipped_and_failed_nodes_cannot_pass(tmp_path):
    report = tmp_path / "junit.xml"
    report.write_text(
        '<testsuite><testcase file="tests/test_a.py" classname="tests.test_a" name="test_a"/>'
        '<testcase file="tests/test_a.py" classname="tests.test_a" name="test_b">'
        "<skipped/></testcase>"
        '<testcase file="tests/test_a.py" classname="tests.test_a" name="test_c">'
        "<failure/></testcase></testsuite>"
    )
    states = ENV.parse_junit(report, ["tests/test_a.py::test_" + letter for letter in "abcd"])
    assert list(states.values()) == ["passed", "skipped", "failure", "missing"]


def test_snapshot_with_symlink_cannot_escape(tmp_path):
    import io
    import tarfile

    archive = tmp_path / "source.tar"
    with tarfile.open(archive, "w") as stream:
        member = tarfile.TarInfo("../../escape")
        member.size = 1
        stream.addfile(member, io.BytesIO(b"x"))
    with pytest.raises(ValueError, match="unsafe_snapshot"):
        ENV.restore_snapshot(task(), archive, tmp_path / "workspace")


def test_compressed_snapshot_restores_only_the_base_tree(tmp_path):
    import io
    import tarfile

    archive = tmp_path / "source.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        content = b"value = 1\n"
        member = tarfile.TarInfo("module.py")
        member.size = len(content)
        stream.addfile(member, io.BytesIO(content))
    workspace = tmp_path / "workspace"
    ENV.restore_snapshot(task(), archive, workspace)
    assert (workspace / "module.py").read_bytes() == content
    commits = subprocess.run(
        ["git", "rev-list", "--count", "HEAD"],
        cwd=workspace,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert commits.strip() == "1"


def test_source_and_parent_agent_configuration_remain_fixed():
    parent = EXPERIMENT.parent / CONFIG["lineage"]["parent"]
    original = yaml.safe_load((parent / "config.yaml").read_text())
    assert CONFIG["agent"] == original["agent"]
    for name, expected in CONFIG["parent_source"].items():
        assert DATA.file_sha(parent / name) == expected
    assert CONFIG["runtime"]["vllm"] == original["runtime"]["vllm"]


def test_self_contained_notebook_definitions_compile_without_execution():
    for kind in ("build", "data", "train", "inference"):
        path = EXPERIMENT / (EXPERIMENT.name + "_" + kind + ".py")
        source = path.read_text()
        compile(source, str(path), "exec")
        assert "## Contents" in source
        assert "from data_pipeline" not in source
        assert "from training_plugin" not in source
        assert "__file__" not in source


def test_repaired_evaluation_source_is_identical_to_parent():
    parent = EXPERIMENT.parent / CONFIG["lineage"]["parent"]
    path = parent / (parent.name + "_inference.py")
    spec = importlib.util.spec_from_file_location("exp005_parent_evaluation", path)
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    current = module(EXPERIMENT.name + "_inference")
    assert current.evaluation_source_sha() == original.evaluation_source_sha()


def test_issue_resume_is_bound_to_teacher_examples_and_input_contract(tmp_path):
    audit = {"environment_verified": True, "instance_id": "one"}
    examples = [{"input_ids": [1, 2], "labels": [-100, 2]}]
    DATA.seal_issue(tmp_path, {"source": "fixed"}, audit, examples)
    assert DATA.resume_issue(tmp_path, {"source": "fixed"}) == (audit, examples)
    with pytest.raises(ValueError, match="contract_mismatch"):
        DATA.resume_issue(tmp_path, {"source": "changed"})
    (tmp_path / "examples.json").write_text("[]")
    with pytest.raises(ValueError, match="content_mismatch"):
        DATA.resume_issue(tmp_path, {"source": "fixed"})


def test_edit_preserves_no_newline_at_end_of_file(tmp_path):
    (tmp_path / "a.py").write_bytes(b"old")
    patch = (
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n"
        "-old\n\\ No newline at end of file\n+new\n\\ No newline at end of file\n"
    )
    operations, expected = DATA.plan_edits(tmp_path, patch)
    assert operations[0]["arguments"]["old_string"] == "old"
    assert expected["a.py"] == "new"


def test_teacher_pipeline_replays_all_edits_to_the_gold_patch(tmp_path):
    (tmp_path / "a.py").write_text("old\n")
    for command in (
        ["git", "init", "-q"],
        ["git", "add", "."],
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@localhost",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "base",
        ],
    ):
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True)
    calls = []

    def read_file(filepath, start_line=1, end_line=None):
        content = (tmp_path / filepath).read_text().splitlines()
        return {"status": "ok", "content": "\n".join(content[start_line - 1 : end_line])}

    def edit_file(filepath, old_string, new_string, allow_multiple=False):
        path = tmp_path / filepath
        assert path.read_text().count(old_string) == 1
        path.write_text(path.read_text().replace(old_string, new_string, 1))
        calls.append(filepath)
        return {"status": "ok", "filepath": filepath}

    def write_file(filepath, content):
        (tmp_path / filepath).write_text(content)
        calls.append(filepath)
        return {"status": "ok", "filepath": filepath}

    patch = (
        task()["patch"] + "diff --git a/new.py b/new.py\nnew file mode 100644\n"
        "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+new = True\n"
    )
    config = copy.deepcopy(CONFIG)
    config["agent"]["instruction"] = "Only edit source."
    row = task(patch=patch)
    row["test_patch"] = "secret_evaluation_patch"
    examples, replay = DATA.replay_teacher(
        row,
        tmp_path,
        {"read_file": read_file, "edit_file": edit_file, "write_file": write_file},
        ["all_parent_tools"],
        CharacterTokenizer(),
        config,
    )
    assert calls == ["a.py", "new.py"]
    assert len(examples) == 2 and replay["files"] == 2 and replay["reason"] is None
    assert (tmp_path / "a.py").read_text() == "new\n"
    assert (tmp_path / "new.py").read_text() == "new = True\n"
    assert all(
        "secret_evaluation_patch" not in "".join(chr(value) for value in example["input_ids"])
        for example in examples
    )
