import ast
import runpy
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
SOURCE = EXP / f"{EXP.name}_inference.py"
NB = runpy.run_path(str(SOURCE), run_name="session_limit_tests")


def test_null_session_budget_disables_early_stop_even_after_platform_duration():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    assert config["runtime"]["session_budget_seconds"] is None
    assert config["runtime"]["session_stop_margin_seconds"] == 0
    deadline = NB["session_task_start_deadline"](config)
    assert deadline is None
    # Evaluate the actual task loop's stop condition, including its short circuit.
    condition = next(
        node.test
        for node in ast.walk(ast.parse(SOURCE.read_text()))
        if isinstance(node, ast.If)
        and any(
            isinstance(child, ast.Name) and child.id == "TASK_START_DEADLINE"
            for child in ast.walk(node.test)
        )
    )

    class UnexpectedClockRead:
        @staticmethod
        def perf_counter():
            raise AssertionError("Disabled stop must not consult elapsed time")

    assert (
        eval(
            compile(ast.Expression(condition), str(SOURCE), "eval"),
            {
                "TASK_START_DEADLINE": deadline,
                "time": UnexpectedClockRead,
                "NOTEBOOK_STARTED": 0,
            },
        )
        is False
    )
    assert NB["effective_evaluation"](config)["max_time_minutes"] == 7
    assert NB["effective_evaluation"](config)["max_tool_calls"] == 28


@pytest.mark.parametrize("cap", [0, -1])
def test_invalid_explicit_session_caps_are_rejected(cap):
    config = {"runtime": {"session_budget_seconds": cap}}
    with pytest.raises(ValueError, match="positive"):
        NB["session_task_start_deadline"](config)


def test_existing_explicit_cap_semantics_remain_available():
    config = {
        "runtime": {
            "session_budget_seconds": 3600,
            "notebook_time_limit_hours": 12,
            "session_stop_margin_seconds": 300,
        }
    }
    assert NB["session_task_start_deadline"](config) == 3300
