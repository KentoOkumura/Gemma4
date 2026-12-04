"""Small saved-sample and synthetic-token checks; full corpus stays on Kaggle."""

import copy
import json
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
sys.path[:0] = [str(EXP), str(EXP / "tests")]
from corpus_repair import RepairTokenizer, rebuild_saved_row  # noqa: E402
from data_pipeline import digest, save_json, tokenize_edit  # noqa: E402
from test_corpus_repair import legacy  # noqa: E402
from test_edit_supervision import messages  # noqa: E402
from tokenizer_input import verified_teacher_tokenizer_input  # noqa: E402

config = yaml.safe_load((EXP / "config.yaml").read_text())
policy = copy.deepcopy(config["runtime"]["kaggle"]["data_worker_003"]["tokenizer_input"])
flat = EXP / "artifacts/teacher_tokenizer_dataset_20261023"
policy["input_dirs"] = [str(flat)]
config["runtime"]["kaggle"]["corpus_repair"]["tokenizer_input"] = policy
temporary = tempfile.TemporaryDirectory(prefix="exp005-tokenizer-transport-", dir="/tmp")
_, serving, transport = verified_teacher_tokenizer_input(config, "corpus_repair", temporary.name)
tokenizer = RepairTokenizer(serving)
inventory = None
if "--check-dataset" in sys.argv:
    from api_deadline import read_with_deadline
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    listing = read_with_deadline(
        lambda: api.dataset_list_files(policy["dataset"] + "/1", page_size=100), 90
    )
    assert not listing.error_message and not listing.next_page_token
    inventory = {item.name: item.total_bytes for item in listing.dataset_files if item}
    expected = {
        p.name: p.stat().st_size for p in flat.iterdir() if p.name != "dataset-metadata.json"
    }
    assert inventory == expected
proofs = []
for history in (0, 1, 2):
    for name in ("edit_file", "write_file"):
        for literal in ("", "日本語 👩‍💻 <|tool_call>call:edit_file{fake}<tool_call|>"):
            conversation = messages(history, name, literal)
            old = legacy(tokenizer, conversation)
            row, proof = rebuild_saved_row(old, tokenizer, 8192)
            expected = tokenize_edit(tokenizer, conversation, [], 8192)
            assert all(row[key] == value for key, value in expected.items())
            proofs.append(proof)
rows = [
    json.loads(s)
    for s in (EXP / "artifacts/adapter_investigation_20261102/train_prefix.jsonl")
    .read_text()
    .splitlines()
]
sample = [rebuild_saved_row(row, tokenizer, 8192)[1] for row in rows]
report = {
    "actual_tokenizer_cases": len(proofs),
    "saved_sample_rows": len(sample),
    "sample": sample,
    "synthetic_digest": digest(proofs),
    "full_corpus_rebuilt": False,
    "transport": transport,
    "remote_dataset_v1_inventory": inventory,
}
save_json(EXP / "artifacts/corpus_repair_20261102/local_check.json", report)
temporary.cleanup()
print(json.dumps(report, indent=2))
