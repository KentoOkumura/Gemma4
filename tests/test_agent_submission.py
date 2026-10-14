from __future__ import annotations

import hashlib
import json
import stat
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import record_submission

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_agent_submission import MODEL, validate_agent_zip  # noqa: E402
from validate_submission import build_report, record_validation  # noqa: E402

AGENT = (
    f"name: developer\nmodel: {MODEL}\ninstruction: Fix the issue.\n"
    "tools: [run_command, submit_patch]\n"
)


def make_zip(tmp_path, files=None):
    path = tmp_path / "submission.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in (files or {"agent.yaml": AGENT}).items():
            archive.writestr(name, content)
    return path


def test_real_cli_and_evidence_do_not_claim_official_compilation(tmp_path, monkeypatch):
    path = make_zip(tmp_path)
    process = subprocess.run(
        [
            sys.executable,
            "scripts/validate_submission.py",
            "--submission",
            str(path),
            "--format",
            "json",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert process.returncode == 0, process.stderr + process.stdout
    result = json.loads(process.stdout)
    assert result["passed"] and result["file_count"] == 1
    assert result["submission_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["official_compile_checked"] is False
    assert result["validation_scope"] == "static"
    assert "row_count" not in result
    exp = tmp_path / "experiments" / "exp001_check"
    exp.mkdir(parents=True)
    (exp / "metrics.json").write_text(
        json.dumps(
            {
                "evidence": {
                    "submission_validation": {"row_count": 20, "prediction_mean": 1},
                }
            }
        )
    )
    monkeypatch.setitem(record_validation.__globals__, "ROOT", tmp_path)
    report = validate_agent_zip(path)
    record_validation("exp001_check", report, regenerate_summary=False)
    evidence = json.loads((exp / "metrics.json").read_text())["evidence"]
    assert evidence["submission_validation"]["submission_format"] == "agent_zip"
    assert "row_count" not in evidence["submission_validation"]
    assert evidence["artifacts"]["submission_sha"] == result["submission_sha256"]


def test_includes_nested_agents_and_optional_adapter(tmp_path):
    path = make_zip(
        tmp_path,
        {
            "agent.yaml": "name: pipeline\nagent_class: SequentialAgent\nsub_agents:\n"
            "- config_path: agents/worker.yaml\n",
            "agents/worker.yaml": AGENT.replace("Fix the issue.", "!include prompt.md")
            + "adapter: main_lora\n"
            + "sub_agents: [{config_path: reviewer.yaml}]\n"
            + "skills: [coding]\n",
            "agents/reviewer.yaml": AGENT.replace("developer", "reviewer"),
            "agents/prompt.md": "Inspect the issue, modify the code, run tests.",
            "skills/coding/SKILL.md": "---\nname: coding\ndescription: Coding\n---\nRun tests.",
            "adapters/main_lora/adapter_config.json": '{"r": 8}',
            "adapters/main_lora/adapter_model.safetensors": b"not-real-tensors",
        },
    )
    report = validate_agent_zip(path)
    assert report.passed, report.errors
    assert report.agent_count == 3
    assert report.adapters == ["main_lora"]
    assert report.official_compile_checked is False  # Weight validity is outside static scope.


def test_agent_tool_resolves_from_containing_directory_then_root(tmp_path):
    path = make_zip(
        tmp_path,
        {
            "agent.yaml": "name: pipeline\nagent_class: SequentialAgent\nsub_agents:\n"
            "- config_path: agents/worker.yaml\n",
            "agents/worker.yaml": AGENT.replace(
                "[run_command, submit_patch]", "[{agent_tool: {config_path: reviewer.yaml}}]"
            ),
            "reviewer.yaml": AGENT.replace("developer", "reviewer"),
        },
    )
    report = validate_agent_zip(path)
    assert report.passed, report.errors
    assert report.agent_count == 3


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"wrapped/agent.yaml": AGENT}, "root agent"),
        ({"agent.yaml": AGENT, "../bad.txt": "x"}, "unsafe"),
        ({"agent.yaml": AGENT, "C:/bad.txt": "x"}, "unsafe"),
        ({"agent.yaml": AGENT, "x\\bad.txt": "x"}, "unsafe"),
        ({"agent.yaml": AGENT, "run.sh": "exit 0"}, "extension"),
        ({"agent.yaml": AGENT, "a.txt": "x", "a.txt/b.txt": "x"}, "conflict"),
        ({"agent.yaml": AGENT.replace(MODEL, "gemma-3-27b")}, "permitted base model"),
        ({"agent.yaml": AGENT.replace("run_command", "python.exec")}, "unknown host tool"),
        ({"agent.yaml": AGENT + "unsafe_code: true\n"}, "schema"),
        ({"agent.yaml": AGENT.replace("Fix the issue.", "!include missing.md")}, "missing"),
        ({"agent.yaml": AGENT + "sub_agents: [{config_path: missing.yaml}]\n"}, "missing"),
        ({"agent.yaml": AGENT + "sub_agents: [{config_path: agent.yaml}]\n"}, "cyclic"),
        ({"agent.yaml": AGENT + "skills: [missing]\n"}, "missing skill"),
        ({"agent.yaml": AGENT + "adapter: missing\n"}, "missing adapter"),
        ({"agent.yaml": AGENT + "generate_content_config: {max_output_tokens: 32769}\n"}, "32768"),
        ({"agent.yaml": AGENT + "generate_content_config: {temperature: .nan}\n"}, "non-finite"),
        ({"agent.yaml": AGENT + "generate_content_config: {max_output_tokens: true}\n"}, "schema"),
        ({"agent.yaml": "&loop {name: x, instruction: *loop}"}, "cyclic YAML"),
        ({"agent.yaml": "!include agent.yaml"}, "cyclic/deep !include"),
    ],
)
def test_invalid_submissions_fail_with_diagnostic(tmp_path, files, expected):
    report = validate_agent_zip(make_zip(tmp_path, files))
    assert not report.passed
    assert expected in " ".join(report.errors)


def test_zip_limits_duplicates_symlinks_and_corruption(tmp_path, monkeypatch):
    import validate_agent_submission as checker

    path = make_zip(tmp_path)
    monkeypatch.setattr(checker, "MAX_BYTES", 10)
    assert "3 GiB" in " ".join(checker.validate_agent_zip(path).errors)
    monkeypatch.undo()
    with pytest.warns(UserWarning, match="Duplicate"):
        with zipfile.ZipFile(path, "a") as archive:
            archive.writestr("agent.yaml", AGENT)
    assert "duplicate" in " ".join(validate_agent_zip(path).errors)
    path = make_zip(tmp_path)
    with zipfile.ZipFile(path, "a") as archive:
        link = zipfile.ZipInfo("link.txt")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(link, "agent.yaml")
    assert "non-regular" in " ".join(validate_agent_zip(path).errors)
    path.write_bytes(b"not a ZIP")
    assert not validate_agent_zip(path).passed
    path = make_zip(tmp_path)
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("agent.yaml")
    corrupt = bytearray(path.read_bytes())
    # Keep the central directory intact, but make the deflate block invalid.
    payload_offset = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
    corrupt[payload_offset] = 0xFF
    path.write_bytes(corrupt)
    assert not validate_agent_zip(path).passed


def test_project_dispatches_zip_without_reading_csv_sample(tmp_path):
    report = build_report(SimpleNamespace(submission=str(make_zip(tmp_path)), sample=None))
    assert report.passed


def test_record_zip_hash_without_fabricating_rows_and_update_same_ref(tmp_path, monkeypatch):
    path = make_zip(tmp_path)
    history = tmp_path / "SUBMISSIONS.md"
    exp = tmp_path / "experiments" / "exp001_check"
    exp.mkdir(parents=True)
    metrics = {"submissions": {"12345678": {"cv": 0.1, "public_lb": 0.2}}}
    (exp / "metrics.json").write_text(json.dumps(metrics))
    monkeypatch.setattr(record_submission, "SUBMISSIONS_PATH", history)
    monkeypatch.setattr(record_submission, "EXPERIMENTS_DIR", exp.parent)
    args = SimpleNamespace(
        experiment=exp.name,
        file=str(path),
        submission_ref="12345678",
        version=None,
        notes=None,
        allow_missing_file=False,
    )
    monkeypatch.setattr(record_submission, "parse_args", lambda: args)
    record_submission.main()
    record_submission.main()
    rows = [
        record_submission.parse_table_row(line)
        for line in history.read_text().splitlines()
        if line.startswith("| v")
    ]
    assert len(rows) == 1
    assert rows[0][4:6] == ["-", "-"]
    assert rows[0][6] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert rows[0][7:9] == ["0.1", "0.2"]


def test_descriptions_and_parent_relative_includes_within_zip(tmp_path):
    files = {
        "agent.yaml": "name: root\nagent_class: SequentialAgent\ndescription: Shared analysis\n"
        "sub_agents: [{config_path: agents/worker.yaml}]\n",
        "agents/worker.yaml": AGENT.replace("Fix the issue.", "!include ../prompts/worker.md")
        + "description: Read-only analyzer\n"
        + "generate_content_config: !include ../configs/sampling.yaml\n",
        "prompts/worker.md": "Analyze the issue.",
        "configs/sampling.yaml": "temperature: 1.0\nmax_output_tokens: 2048\n",
    }
    report = validate_agent_zip(make_zip(tmp_path, files))
    assert report.passed, report.errors
    assert report.agent_count == 2
    files["agents/worker.yaml"] = files["agents/worker.yaml"].replace(
        "../prompts/worker.md", "../../outside.md"
    )
    report = validate_agent_zip(make_zip(tmp_path, files))
    assert not report.passed and "escapes submission" in " ".join(report.errors)


@pytest.mark.parametrize("description", ["true", "{}", "x" * 1_000_001])
def test_description_type_and_official_length_bound_are_enforced(tmp_path, description):
    report = validate_agent_zip(
        make_zip(tmp_path, {"agent.yaml": AGENT + f"description: {description}\n"})
    )
    assert not report.passed


def test_parent_relative_yaml_cycle_is_still_rejected(tmp_path):
    files = {
        "agent.yaml": AGENT.replace("Fix the issue.", "!include configs/a.yaml"),
        "configs/a.yaml": "!include ../configs/a.yaml",
    }
    report = validate_agent_zip(make_zip(tmp_path, files))
    assert not report.passed and "cyclic/deep !include" in " ".join(report.errors)
