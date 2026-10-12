"""Reissue only the expired public test client certificate using its original key/CA."""

import hashlib
import tarfile
from datetime import datetime
from pathlib import Path

import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
path = EXP / "config.yaml"
config = yaml.safe_load(path.read_text())
policy = config["runtime"]["evaluation_environment"]["certificate_repair"]
with tarfile.open(EXP / "artifacts/repair_inputs/requests_6757.tgz") as archive:

    def read(name):
        return archive.extractfile("./" + name).read()

    original_bytes = read(policy["target"])
    if hashlib.sha256(original_bytes).hexdigest() != policy["original_sha256"]:
        raise ValueError("Original public client certificate changed")
    original = x509.load_pem_x509_certificate(original_bytes)
    ca = x509.load_pem_x509_certificate(read("tests/certs/expired/ca/ca.crt"))
    ca_key = serialization.load_pem_private_key(
        read("tests/certs/expired/ca/ca-private.key"), password=None
    )
    client_key = serialization.load_pem_private_key(
        read("tests/certs/mtls/client/client.key"), password=None
    )
builder = (
    x509.CertificateBuilder()
    .subject_name(original.subject)
    .issuer_name(original.issuer)
    .public_key(original.public_key())
    .serial_number(original.serial_number)
    .not_valid_before(datetime.fromisoformat(policy["valid_from"]))
    .not_valid_after(datetime.fromisoformat(policy["valid_until"]))
)
for extension in original.extensions:
    builder = builder.add_extension(extension.value, critical=extension.critical)
replacement = builder.sign(ca_key, hashes.SHA256())
replacement.verify_directly_issued_by(ca)
assert replacement.public_key().public_numbers() == client_key.public_key().public_numbers()
data = replacement.public_bytes(serialization.Encoding.PEM)
output = EXP / "artifacts/repair_wheelhouse" / policy["source_file"]
output.write_bytes(data)
policy["replacement_sha256"] = hashlib.sha256(data).hexdigest()
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print("Reissued public client certificate; original subject/key/CA/extensions preserved")
