import argparse
import json
from datetime import datetime
from pathlib import Path

from constants import AGENT_NAMES


def print_result(node_name, data):
    if not isinstance(data, dict):
        return

    print(f"[{AGENT_NAMES.get(node_name, node_name)}]")

    if node_name == "load_agent":
        trace = data.get("trace") or {}
        print(f"  steps {len(trace.get('steps', []))} | errors {data.get('errors')}")
    elif node_name in {"control_agent", "tool_agent", "grounding_agent"}:
        print(f"  findings so far: {len(data.get('findings') or [])}")
    elif node_name == "attribution_agent":
        root = data.get("root_cause")
        print(f"  step {root['step']} · {root['agent']} · {root['issue']}" if root else "  clean run")
    elif node_name == "judge_agent":
        print(f"  {(data.get('explanation') or {}).get('fix', '')}")
    elif node_name == "report_agent":
        print(f"  {data.get('report_path')}")

    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("trace")
    ap.add_argument("--openai-messages", action="store_true")
    args = ap.parse_args()

    from graph import build_graph

    print("=" * 60)
    print("  agent-trace-lens")
    print("=" * 60)
    print(f"Trace   : {args.trace}")
    print(f"Started : {datetime.now().strftime('%H:%M:%S')}")
    print("=" * 60)
    print()

    initial = {"trace_path": args.trace, "errors": []}
    if args.openai_messages:
        from utils.adapters import from_openai_messages

        raw = json.loads(Path(args.trace).read_text(encoding="utf-8"))
        initial["trace"] = from_openai_messages(raw["messages"], raw.get("tools"))

    for event in build_graph().stream(initial):
        for node_name, data in event.items():
            print_result(node_name, data)


if __name__ == "__main__":
    main()
