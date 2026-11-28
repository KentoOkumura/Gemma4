from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_control_and_actual_context(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from audit import verified_control

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    assert cfg["selection"]["max_context"] == 8192
    manifest, control = verified_control(ROOT.parent / cfg["lineage"]["parent"], cfg)
    assert set(manifest["confirm_ids"]) == set(control)
    assert len(control) == 38
    assert sum(row["resolved"] for row in control.values()) == 15


def test_compacted_prompt_keeps_source_and_readout_rejects_missing_ids(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from readout import paired
    from training_examples import statement

    assert (
        statement("<|turn>user\nFor context: issue summary<turn|>") == "For context: issue summary"
    )
    with pytest.raises(ValueError, match="complete identical nonempty"):
        paired(["one", "two"], {"one": {}, "two": {}}, {"one": {}})


def test_same_totals_can_hide_gains_and_losses(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from readout import paired

    expected = ["both", "new", "lost", "neither"]
    control = {}
    observed = {}
    for issue in expected:
        common = dict(repo="sample/repo", error=None, empty_patch=False, patch_sha256="a" * 64)
        control[issue] = dict(common, resolved=issue in {"both", "lost"})
        observed[issue] = dict(
            common,
            instance_id=issue,
            state="completed",
            generation_seconds=1.0,
            resolved=issue in {"both", "new"},
        )
    rows, metrics = paired(expected, control, observed)
    actual = metrics["overall"]
    assert [r["outcome"] for r in rows] == [
        "both_resolved",
        "v9_only",
        "control_only",
        "both_failed",
    ]
    assert actual["net_gain"] == 0
    assert actual["v9_resolved"] == actual["control_resolved"] == 2
    assert actual == metrics["by_repository"]["sample/repo"]
