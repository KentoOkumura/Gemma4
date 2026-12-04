"""Serve the unchanged pinned JSON-LD document through PyLD's document-loader API."""

import copy
import hashlib
import json
import os
from pathlib import Path


def frozen_loader(manifest_path, expected_sha256, jsonld):
    manifest_path = Path(manifest_path).resolve()
    if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != expected_sha256:
        raise ValueError("hydrus_vocabulary_manifest_mismatch")
    manifest = json.loads(manifest_path.read_text())
    documents = {}
    for url, spec in manifest["sources"].items():
        path = (manifest_path.parent / spec["file"]).resolve()
        if not path.is_relative_to(manifest_path.parent):
            raise ValueError("hydrus_vocabulary_unsafe_path")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError("hydrus_vocabulary_file_mismatch")
        documents[url] = {
            "contextUrl": None,
            "documentUrl": spec["document_url"],
            "document": json.loads(data),
            "contentType": spec["content_type"],
        }

    def load(url, options=None):
        if url not in documents:
            raise jsonld.JsonLdError(
                "URL is absent from the pinned offline vocabulary",
                "jsonld.LoadDocumentError",
                code="loading document failed",
                details={"url": url},
            )
        return copy.deepcopy(documents[url])

    return load


def pytest_configure(config):
    from pyld import jsonld

    loader = frozen_loader(
        os.environ["EXP005_HYDRUS_VOCABULARY"],
        os.environ["EXP005_HYDRUS_VOCABULARY_SHA256"],
        jsonld,
    )
    jsonld.set_document_loader(loader)
