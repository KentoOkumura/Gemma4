"""Record the user's explicit single preservation-v2 retry approval."""

import run_comparison_20261031 as run
from prepare_comparison_preservation_20261101 import DIRECTORY


def main():
    path = DIRECTORY / "host_repair.json"
    repair = run.load(path)
    prior = run.load(DIRECTORY / "run.json")
    assert prior["version"] == 1 and prior["phase"] == "failed"
    assert not repair["retry_authorized"]
    repair.update(
        retry_authorized=True,
        authorization_at_jst=run.now(),
        authorization="保存検証v2を1回実行して続行する（推奨）",
        authorized_version=2,
        further_retry_authorized=False,
    )
    run.execution.save(path, repair)
    print("Recorded explicit single CPU preservation v2 approval")


if __name__ == "__main__":
    main()
