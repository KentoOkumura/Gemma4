"""Read saved ZIP/submission evidence and discussion archive metadata; no network."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
EXP = ROOT / "experiments/exp006_budget_aware_official_tools"
SUB = EXP / "artifacts/submission_v1"
TOPICS = (743683, 747519, 751339, 751872, 752128, 752282, 752671)


def read_json(path):
    return json.loads(path.read_text())


def comments_in(value):
    if isinstance(value, list):
        for item in value:
            yield from comments_in(item)
    elif isinstance(value, dict):
        if "id" in value and "postDate" in value and "content" in value:
            yield value
        for item in value.values():
            if isinstance(item, (dict, list)):
                yield from comments_in(item)


def main():
    zip_path = SUB / "submission.zip"
    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    assert sha == read_json(SUB / "preflight.json")["submission_sha256"]
    assert sha == hashlib.sha256((SUB / "retry1/submission.zip").read_bytes()).hexdigest()
    with ZipFile(zip_path) as archive:
        bad_crc = archive.testzip()
        entries = [
            {
                "name": info.filename,
                "is_directory": info.is_dir(),
                "timestamp": list(info.date_time),
                "unix_mode": oct(info.external_attr >> 16),
                "compression": info.compress_type,
                "sha256": hashlib.sha256(archive.read(info)).hexdigest(),
            }
            for info in archive.infolist()
        ]
    submissions = []
    for path in (SUB, SUB / "retry1"):
        identity = read_json(path / "submission_identity.json")
        elapsed = (
            datetime.fromisoformat(identity["observed_at"])
            - datetime.fromisoformat(identity["submission"]["submitted_at"])
        ).total_seconds()
        submissions.append({
            "ref": identity["submission"]["ref"],
            "submitted_at": identity["submission"]["submitted_at"],
            "observed_error_at": identity["observed_at"],
            "seconds_until_observed_error": elapsed,
            "actual_scoring_elapsed_seconds": None,
            "error_description": identity["submission"]["error_description"],
        })
    topics = []
    for topic_id in TOPICS:
        paths = list((ROOT / "docs/discussions/gemma-4-developer-agent").glob(f"*-{topic_id}-*.json"))
        assert len(paths) == 1, paths
        raw = read_json(paths[0])
        comments = {comment["id"]: comment for comment in comments_in(raw["comment_pages"])}
        md = paths[0].with_suffix(".md").read_text()
        topics.append({
            "id": topic_id,
            "title": raw["topic"]["title"],
            "source": "https://www.kaggle.com" + raw["topic"]["url"],
            "archive_json": str(paths[0].relative_to(ROOT)),
            "archived_at": next(line.removeprefix("- archived_at: ") for line in md.splitlines() if line.startswith("- archived_at: ")),
            "reported_comment_count": raw["topic"]["commentCount"],
            "received_comment_count": len(comments),
            "comment_page_count": len(raw["comment_pages"]),
            "last_next_page_token": raw["comment_pages"][-1]["next_page_token"],
            "unavailable_comment_ids": [key for key, comment in comments.items() if not comment.get("content")],
        })
    result = {
        "inspected_at": datetime.now(timezone.utc).isoformat(),
        "submission_zip_sha256": sha,
        "identical_retry_zip": True,
        "bad_crc_member": bad_crc,
        "directory_entry_count": sum(entry["is_directory"] for entry in entries),
        "zip_entries": entries,
        "submissions": submissions,
        "topics": topics,
        "limitation": "Submission error observations are not scoring duration or failure-stage evidence. Local ZIP validation cannot reveal the hosted scorer's exception.",
    }
    (OUT / "evidence.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
