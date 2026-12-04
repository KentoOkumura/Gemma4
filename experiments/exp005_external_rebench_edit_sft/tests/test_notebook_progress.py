import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "notebook_progress.py"
spec = importlib.util.spec_from_file_location("notebook_progress_test", path)
progress = importlib.util.module_from_spec(spec)
spec.loader.exec_module(progress)
now = datetime(2026, 10, 17, tzinfo=UTC)


def observe(text, **kwargs):
    return progress.observe_progress(
        text,
        now=kwargs.pop("now", now),
        started_at=(now - timedelta(hours=2)).isoformat(),
        grace_seconds=600,
        **kwargs,
    )


def test_running_without_execution_logs_is_unverified_not_confirmed_stalled():
    row = observe("500 Server Error: https://api.kaggle.com/v1/kernels/logs/stream/test\n" * 3)
    assert row["attention_required"]
    assert row["classification"] == "progress_unverified"
    assert not row["execution_output_seen"]
    assert not row["stall_confirmed"]


def test_replayed_counter_and_transport_errors_do_not_refresh_progress():
    text = '{"stage":"task_dependencies","completed":36}\n'
    first = observe(text)
    second = observe(
        text * 3 + "500 Server Error\n", previous=first, now=now + timedelta(minutes=11)
    )
    assert second["counter"] == 36
    assert second["counter_observed_at"] == first["counter_observed_at"]
    assert second["attention_required"]
    third = observe(
        text + '{"stage":"task_dependencies","completed":37}',
        previous=second,
        now=now + timedelta(minutes=12),
    )
    assert not third["attention_required"]
    assert third["counter"] == 37


def test_truncated_or_older_logs_do_not_reset_counter_or_progress_time():
    first = observe('{"stage":"task_dependencies","completed":36}')
    for text in ('{"stage":"task_dependencies","completed":35}', "500 Server Error"):
        second = observe(text, previous=first, now=now + timedelta(minutes=11))
        assert second["counter"] == 36
        assert second["counter_observed_at"] == first["counter_observed_at"]
        assert second["attention_required"]


def test_startup_messages_are_not_task_progress_and_copy_counts_are_progress():
    assert observe("Prepared 2 support files\nCC git.o")["attention_required"]
    row = observe('{"stage":"checkpoint_copy_progress","verified_files":50}')
    assert row["counter"] == 50
    assert not row["attention_required"]
    done = observe('{"artifact_copy_finished":true}')
    assert done["classification"] == "completion_log_observed"
    assert not done["attention_required"]


def test_teacher_progress_uses_completed_tasks_not_install_stage_or_example_count():
    first = observe('{"stage":"task_result","completed":24,"teacher_examples":0}')
    assert first["counter"] == 24
    second = observe(
        '{"stage":"task_install","instance_id":"next"}\n'
        '{"stage":"task_result","completed":24,"teacher_examples":100}',
        previous=first,
        now=now + timedelta(minutes=11),
    )
    assert (
        second["attention_required"]
        and second["counter_observed_at"] == first["counter_observed_at"]
    )
