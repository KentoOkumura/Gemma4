"""Small CPU check with pinned tokenizer files; no model loading or corpus rebuild."""

import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path

from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
OUT = ART / "edit_supervision_repair_20261102"
source = EXP / "tests/test_edit_supervision.py"
spec = importlib.util.spec_from_file_location("edit_template_checks", source)
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)
tokenizer_path = ART / "tokenizer_input_20261023/serving/tokenizer.json"
expected = json.loads(
    (ART / "comparison_v2_evidence_20261102/comparison_manifest.json").read_text()
)
assert (
    hashlib.sha256(tokenizer_path.read_bytes()).hexdigest()
    == expected["model_files"]["tokenizer.json"]
)
assert (
    hashlib.sha256(checks.TEMPLATE.read_bytes()).hexdigest()
    == expected["model_files"]["chat_template.jinja"]
)
assert importlib.metadata.version("tokenizers") == "0.23.1"
backend = Tokenizer.from_file(str(tokenizer_path))
backend.no_padding()
backend.no_truncation()


class PinnedTokenizer(checks.ExactTemplateTokenizer):
    def __call__(self, text, **kwargs):
        encoded = backend.encode(text, add_special_tokens=False)
        return {"input_ids": encoded.ids, "offset_mapping": encoded.offsets}

    def decode(self, ids, **kwargs):
        return backend.decode(ids, skip_special_tokens=False)


tokenizer = PinnedTokenizer()
results = []
for history in (0, 1, 2):
    for name in ("edit_file", "write_file"):
        for literal in ("", '<|tool_call><tool_call|><|turn>model\n<|"|> 日本語 👩‍💻'):
            row = checks.DATA.tokenize_edit(
                tokenizer, checks.messages(history, name, literal), [], 8192
            )
            proof = checks.DATA.validate_edit_supervision([row], tokenizer)
            results.append(
                dict(
                    history=history,
                    name=name,
                    literal=bool(literal),
                    tokens=len(row["input_ids"]),
                    supervised_tokens=proof["supervised_tokens"],
                )
            )
legacy = ART / "adapter_investigation_20261102/train_prefix.jsonl"
rejected = 0
for line in legacy.read_text().splitlines():
    try:
        checks.DATA.validate_edit_supervision([json.loads(line)], tokenizer)
    except ValueError as error:
        assert str(error) == "missing_or_wrong_edit_supervision_contract"
        rejected += 1
    else:
        raise AssertionError("legacy row accepted")
assert rejected == 5
report = dict(
    tokenizer_version="0.23.1",
    tokenizer_sha256=expected["model_files"]["tokenizer.json"],
    template_sha256=expected["model_files"]["chat_template.jinja"],
    source_sha256=hashlib.sha256((EXP / "data_pipeline.py").read_bytes()).hexdigest(),
    cases=results,
    legacy_rows_rejected=rejected,
    full_corpus_verified=False,
    model_loaded=False,
    corpus_rebuilt=False,
)
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "real_tokenizer_check.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
