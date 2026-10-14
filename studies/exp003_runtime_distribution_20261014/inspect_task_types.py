"""Print task statements for human review without looking at runtime/outcome."""

import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
tasks = [json.loads(line) for line in (root / "data/raw/tasks.jsonl").read_text().splitlines()]
start, stop = (int(arg) for arg in sys.argv[1:3])
for index, task in enumerate(tasks[start:stop], start=start):
    body = re.sub(r"<!--.*?-->", "", task["problem_statement"], flags=re.S).strip()
    text = re.sub(r"\s+", " ", body)
    print(
        json.dumps(
            {
                "index": index,
                "id": task["instance_id"],
                "statement": text[:1300],
                "chars": len(text),
            },
            ensure_ascii=False,
        )
    )
