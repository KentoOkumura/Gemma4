"""Read current accelerator policy, quota and pinned inputs before the first training run."""

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelRequest

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402
from api_deadline import read_with_deadline  # noqa: E402
from inspect_output_inventory import inspect  # noqa: E402


def main():
    api = KaggleApi()
    api.authenticate()
    config = execution.config()
    metadata = json.loads((EXP / "kaggle/train/kernel-metadata.json").read_text())
    pages = read_with_deadline(lambda: api.competition_list_pages("gemma-4-developer-agent"), 90)
    guidance = next(p.content for p in pages if "accelerator" in p.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower(), "Official policy changed"
    raw_quota = (ART / "training_gpu_quota_20261030.json").read_text()
    quota = json.loads(raw_quota[raw_quota.index("[") :])
    limit = execution.quota_seconds(
        quota,
        2,
        config["runtime"]["notebook_time_limit_hours"] * 3600,
        config["training"]["deadline_margin_minutes"] * 60,
    )
    source = read_with_deadline(
        lambda: inspect(
            {
                "kind": "corpus_training_input",
                "kernel": config["training"]["corpus_input"]["kernel"],
                "version": 1,
            }
        ),
        90,
    )
    assert source["matches_latest_version"] and source["version_status"]["status"] == "COMPLETE"
    wheels = "kentookumura/exp005-training-wheels"
    rows = read_with_deadline(
        lambda: api.dataset_list(mine=True, search="exp005-training-wheels"), 90
    )
    row = next(r for r in rows if r and r.ref == wheels)
    wheel_status = read_with_deadline(lambda: api.dataset_status(wheels), 90)
    assert row.is_private and row.current_version_number == 1 and wheel_status == "ready"
    metrics = json.loads((EXP / "metrics.json").read_text())
    previous = metrics["evidence"]["execution"].get("jobs", {}).get("train", {})
    assert not previous, "Prior training exists; inspect before starting any repeat"
    with api.build_kaggle_client() as client:
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = metadata["id"].split("/")
        try:
            response = read_with_deadline(
                lambda: client.kernels.kernels_api_client.get_kernel(request), 90
            )
        except Exception as error:
            response = getattr(error, "response", None)
            code = response.status_code if response is not None else None
            if code not in {403, 404}:
                raise
        else:
            raise RuntimeError("Training kernel already exists; inspect, never overwrite blindly")
    owned = read_with_deadline(
        lambda: api.kernels_list(mine=True, search=metadata["title"], page_size=100), 90
    )
    assert not any(r and r.ref == metadata["id"] for r in owned or [])
    result = dict(
        at_jst=datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
        kernel=metadata["id"],
        new_kernel_checked=True,
        kernel_read_http_status=code,
        metadata=metadata,
        input=source,
        training_wheels=dict(dataset=wheels, version=1, status=wheel_status),
        quota=quota,
        multiplier=2,
        official_guidance=guidance,
        official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
        gpu_session_limit_seconds=limit,
        active_variants=1,
        model_configs=1,
        training_runs=1,
        folds=1,
        cross_validation=False,
        booster_count=0,
        control_retraining=False,
        training_examples=2047,
        dev_examples=101,
        authorization="2026-10-30 user: 次に進んでください（検証済み入力を使うGPU学習への続行）",
    )
    execution.save(ART / "training_preflight_20261030.json", result)
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in {"input", "metadata"}}, ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()
