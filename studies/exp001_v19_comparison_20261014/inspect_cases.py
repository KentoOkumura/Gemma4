import argparse

from analyze import EXP, OUT, ROOT, SOURCES, load

parser = argparse.ArgumentParser()
parser.add_argument("--group", choices=["v19_only", "exp001_only"])
parser.add_argument("--ids", nargs="*")
parser.add_argument("--tools", action="store_true")
parser.add_argument("--run", choices=["exp001", "v19"])
parser.add_argument("--limit", type=int, default=2200)
args = parser.parse_args()
details = load(OUT / "task_details.json")
results = {
    name: {r["instance_id"]: r for r in load(path / "task_results.json")}
    for name, path in SOURCES.items()
}
rescored = {
    name: {
        r["instance_id"]: r
        for r in load(
            EXP
            / f"artifacts/rescore_v1/output/artifacts/common_rescore/{label}"
            / "rescoring_task_results.json"
        )
    }
    for name, label in [("exp001", "budget_fit"), ("v19", "v19")]
}
for d in details:
    task_id = d["instance_id"]
    if args.group and d["group"] != args.group or args.ids and task_id not in args.ids:
        continue
    print("\nCASE", task_id, d["title"])
    for name in SOURCES:
        if args.run and name != args.run:
            continue
        r = results[name][task_id]
        print(name, "PATCH\n", r["agent_patch"][: args.limit])
        if not d[name + "_resolved"]:
            print(name, "FAILED TEST\n", rescored[name][task_id]["test_output"][-args.limit :])
        if args.tools:
            trace = load(ROOT / d[name]["trace"]["trace_path"])
            for step in trace["steps"]:
                if step.get("source") == "agent" and not step.get("tool_calls"):
                    print(name, "TEXT", step.get("extra"), str(step.get("message", ""))[:300])
                for call in step.get("tool_calls", []):
                    obs = step.get("observation", {}).get("content", "")
                    print(
                        name,
                        "TOOL",
                        round(call.get("extra", {}).get("elapsed_s", 0), 1),
                        call.get("extra", {}).get("author"),
                        call["function_name"],
                        str(call.get("arguments", {}))[: args.limit],
                        "RESULT",
                        str(obs)[-350:],
                    )
