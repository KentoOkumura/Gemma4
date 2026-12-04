"""Prepare/apply one replacement after v4 ended; never cancel a remote session."""

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import jupytext
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiListKernelSessionOutputRequest,
)

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402
from prepare_external_dependencies import partition_indices  # noqa: E402
from replace_dependency_worker import replacement_plan  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
artifacts = execution.ARTIFACTS
plan_path = artifacts / "worker002_v4_replacement_plan.json"
receipt_path = artifacts / "worker002_v4_replacement_applied.json"
old, new = "deps_worker_002", "deps_worker_006"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if receipt_path.exists():
    raise RuntimeError("Replacement was already attempted; inspect the receipt before any action")
with execution.execution_lock(artifacts / "execution.lock"):
    state_path = artifacts / "dependency_parallel_state.json"
    state = json.loads(state_path.read_text())
    config = execution.config()
    updated_config, updated_state = replacement_plan(config, state, old, new, 4)
    if args.apply:
        plan = json.loads(plan_path.read_text())
        if (
            digest(execution.CONFIG_PATH) != plan["config_sha256"]
            or digest(state_path) != plan["state_sha256"]
        ):
            raise RuntimeError("State changed after preparation; inspect it before replacing")
        if updated_config != plan["updated_config"] or updated_state != plan["updated_state"]:
            raise RuntimeError("The verified replacement plan changed")
        for name, expected in plan["notebook_sha256"].items():
            if digest(experiment / name) != expected:
                raise RuntimeError("Prepared notebook changed: " + name)
        kernel = state["workers"][old]["metadata"]["id"]
        api = KaggleApi()
        api.authenticate()
        with api.build_kaggle_client() as client:
            request = ApiGetKernelRequest()
            request.user_name, request.kernel_slug = kernel.split("/", 1)
            remote = client.kernels.kernels_api_client.get_kernel(request).metadata
            if remote.current_version_number != 4:
                raise RuntimeError("The old kernel has a newer version")
            status = execution.kaggle_kernel_state(kernel)
            if status != "CANCELED":
                raise RuntimeError("The old worker is not confirmed canceled: " + status)
            output_request = ApiListKernelSessionOutputRequest()
            output_request.user_name, output_request.kernel_slug = kernel.split("/", 1)
            output_request.page_size = 1
            output = client.kernels.kernels_api_client.list_kernel_session_output(output_request)
            if output.files or output.next_page_token:
                raise RuntimeError("Published output appeared; preserve it before replacing")
        receipt = {
            "at_utc": datetime.now(UTC).isoformat(),
            "old_kind": old,
            "old_version": 4,
            "old_remote_state": status,
            "new_kind": new,
            "phase": "applying",
            "cancellation_sent_by_this_script": False,
            "plan": str(plan_path.relative_to(experiment)),
        }
        execution.save(receipt_path, receipt)
        execution.write_config(updated_config)
        execution.save(state_path, updated_state)
        receipt["phase"] = "applied_not_pushed"
        execution.save(receipt_path, receipt)
        execution.record(
            {
                "execution.worker002_v4_replacement": receipt,
                "execution.jobs.deps_worker_002.4.outcome": "failed",
                "execution.jobs.deps_worker_002.4.failure_reason": (
                    "CANCEL_ACKNOWLEDGED; prior execution progress unverified; no cancel sent here"
                ),
                "execution.stop_reason": None,
                "execution.runner.state": "replacement_prepared",
            }
        )
        print(json.dumps(receipt, indent=2))
    else:
        source = experiment / f"{experiment.name}_{old}.py"
        target = experiment / f"{experiment.name}_{new}.py"
        text = source.read_text().replace(old, new)
        target.write_text(text)
        notebook = jupytext.read(target)
        jupytext.write(notebook, target.with_suffix(".ipynb"))
        assert target.read_text().replace(new, old) == source.read_text()
        assigned = partition_indices(state["total_issues"], state["workers"][old]["partition"])[0]
        plan = {
            "prepared_at_utc": datetime.now(UTC).isoformat(),
            "config_sha256": digest(execution.CONFIG_PATH),
            "state_sha256": digest(state_path),
            "new_kind": new,
            "assigned_issues": len(assigned),
            "task_positions_sha256": hashlib.sha256(json.dumps(assigned).encode()).hexdigest(),
            "inherited_processed_issues": state["inherited_processed_issues"],
            "other_four_state_unchanged": all(
                updated_state["workers"][kind] == row
                for kind, row in state["workers"].items()
                if kind != old
            ),
            "updated_config": updated_config,
            "updated_state": updated_state,
            "notebook_sha256": {
                path.name: digest(path) for path in (target, target.with_suffix(".ipynb"))
            },
        }
        execution.save(plan_path, plan)
        print(
            json.dumps(
                {key: value for key, value in plan.items() if not key.startswith("updated_")},
                indent=2,
            )
        )
