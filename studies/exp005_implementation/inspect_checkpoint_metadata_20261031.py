"""Read only the small DCP indexes; inspect pickle opcodes without executing pickle."""

import json
import pickletools

import requests
import run_training_20261030 as first
import verify_training_completion_20261030 as completion


def main():
    job = first.load(first.ART / "training_v9_run_20261030.json")
    remote = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert remote["matches_latest_version"] and remote["version_status"]["status"] == "COMPLETE"
    files = completion.inventory(job)
    root = first.ART / "training_checkpoint_v9_20261031/evidence/checkpoint-95"
    for kind in ("optimizer_0", "pytorch_model_fsdp_0"):
        name = f"artifacts/training/checkpoint-95/{kind}/.metadata"
        try:
            with requests.get(files[name], stream=True, timeout=(15, 60)) as response:
                if response.status_code != 200:
                    raise ValueError(f"Metadata HTTP {response.status_code}")
                raw = bytearray()
                for block in response.iter_content(65536):
                    raw.extend(block)
                    if len(raw) > 2 * 1024 * 1024:
                        raise ValueError("DCP index exceeds small metadata limit")
        except requests.RequestException as error:
            raise RuntimeError(type(error).__name__) from None
        path = root / kind / ".metadata"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        strings = [
            value
            for op, value, _ in pickletools.genops(raw)
            if op.name in {"SHORT_BINUNICODE", "BINUNICODE"}
        ]
        selected = [
            v for v in strings if "param_group" in v or "transform" in v or v.startswith("torch.")
        ]
        selected += [v for v in strings if "lora_" in v][:8]
        print(
            json.dumps(
                {
                    "kind": kind,
                    "bytes": len(raw),
                    "sha256": first.sha(path),
                    "index_fields": selected[:75],
                }
            )
        )


if __name__ == "__main__":
    main()
