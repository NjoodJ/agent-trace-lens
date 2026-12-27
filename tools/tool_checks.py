from typing import Any, Dict, List

from utils.findings import make_finding
from utils.trace import call_key, result_for, tool_calls


TYPE_CHECKS = {
    "string":  lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number":  lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "array":   lambda value: isinstance(value, list),
    "object":  lambda value: isinstance(value, dict),
}


def find_schema_violations(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    schemas = trace.get("tools") or {}
    findings = []

    for call in tool_calls(trace):
        schema = schemas.get(call.get("tool"))
        args = call.get("args") or {}

        if schema is None:
            findings.append(make_finding("schema_violation", call, f"Unknown tool '{call.get('tool')}'."))
            continue

        problems = []
        properties = schema.get("properties", {})

        for name in schema.get("required", []):
            if name not in args:
                problems.append(f"missing '{name}'")

        for name, value in args.items():
            spec = properties.get(name)
            if spec is None:
                problems.append(f"unknown argument '{name}'")
                continue
            check = TYPE_CHECKS.get(spec.get("type"))
            if check and not check(value):
                problems.append(f"'{name}' should be {spec['type']}, got {type(value).__name__}")
            if "enum" in spec and value not in spec["enum"]:
                problems.append(f"'{name}'={value!r} is not one of {spec['enum']}")

        if problems:
            findings.append(make_finding(
                "schema_violation", call, f"{call['tool']}: " + "; ".join(problems) + ".",
                extra={"problems": problems},
            ))

    return findings


def find_ignored_errors(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = []
    steps = trace["steps"]
    has_final = any(step["type"] == "final" for step in steps)
    calls = tool_calls(trace)

    for position, call in enumerate(calls):
        result = result_for(trace, call)
        if not result or not result.get("error"):
            continue

        retried = any(later.get("tool") == call.get("tool") for later in calls[position + 1:])
        if has_final and not retried:
            findings.append(make_finding(
                "ignored_error", call,
                f"{call['tool']} failed ('{result['error']}') and the run finished without retrying or handling it.",
                extra={"result_step": result["id"]},
            ))

    return findings


def find_redundant_calls(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    from tools.control_checks import find_tool_loops

    findings = []
    calls = tool_calls(trace)
    succeeded = {}
    in_loops = {step for loop in find_tool_loops(trace) for step in loop["extra"]["steps"]}

    for call in calls:
        key = call_key(call)

        if key in succeeded and call["id"] not in in_loops:
            findings.append(make_finding(
                "redundant_call", call,
                f"{call['tool']} was called again with the same arguments as step {succeeded[key]}, "
                "which had already succeeded.",
                extra={"first_step": succeeded[key]},
            ))

        result = result_for(trace, call)
        if result and not result.get("error") and key not in succeeded:
            succeeded[key] = call["id"]

    return findings


def run_tool_checks(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    return find_schema_violations(trace) + find_ignored_errors(trace) + find_redundant_calls(trace)
