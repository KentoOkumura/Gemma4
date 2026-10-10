"""Save host-authored pages and the complete paginated competition inventory.

Run from the repository root with the repository's uv environment.
Only public metadata is saved; file download URLs and credentials are omitted.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
SLUG = "gemma-4-developer-agent"
OUT = ROOT / "docs/official/archive/host-data-20261010"


def main() -> None:
    api = KaggleApi()
    api.authenticate()
    OUT.mkdir(parents=True, exist_ok=True)
    retrieved_at = datetime.now(UTC).isoformat()
    pages = api.competition_list_pages(SLUG)
    selected = [
        {"name": p.name, "content": p.content}
        for p in pages
        if p.name.lower() in {"data-description", "evaluation"}
    ]
    (OUT / "pages.json").write_text(
        json.dumps(
            {"retrieved_at": retrieved_at, "competition": SLUG, "pages": selected},
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    files = []
    token = None
    seen = set()
    while True:
        response = api.competition_list_files(SLUG, page_token=token, page_size=200)
        for f in response.files:
            files.append({"name": f.name, "size_bytes": f.total_bytes})
        token = response.next_page_token
        if not token:
            break
        if token in seen:
            raise RuntimeError("Repeated pagination token")
        seen.add(token)
    assert len(files) == len({f["name"] for f in files})
    (OUT / "files.json").write_text(
        json.dumps(
            {"retrieved_at": retrieved_at, "competition": SLUG, "files": files},
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    print(f"Saved {len(selected)} pages and {len(files)} file entries to {OUT}")
    for p in selected:
        print(f"\n--- {p['name']} ---\n{p['content']}")


if __name__ == "__main__":
    main()
