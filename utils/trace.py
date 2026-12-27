import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List


VALUE_TOKEN_RE = re.compile(r"[A-Za-z]*[-_]?\d[\w\-./:]*|\$\d[\d,]*(?:\.\d+)?")


def load_trace(path: str) -> Dict[str, Any]:
    trace = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_trace(trace)
    return trace


def validate_trace(trace: Dict[str, Any]) -> None:
    if not isinstance(trace.get("steps"), list) or not trace["steps"]:
        raise ValueError("Trace must have a non-empty 'steps' list.")

    for step in trace["steps"]:
        for key in ["id", "agent", "type"]:
            if key not in step:
                raise ValueError(f"Step is missing '{key}': {step}")


def tool_calls(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [step for step in trace["steps"] if step["type"] == "tool_call"]


def result_for(trace: Dict[str, Any], call: Dict[str, Any]) -> Dict[str, Any]:
    for step in trace["steps"]:
        if step["type"] == "tool_result" and step.get("call_id") == call["id"]:
            return step
    return {}


def call_key(step: Dict[str, Any]) -> str:
    return step.get("tool", "") + "|" + json.dumps(step.get("args", {}), sort_keys=True, ensure_ascii=False)


def flatten_values(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for item in value.values():
            yield from flatten_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from flatten_values(item)
    elif value is not None and not isinstance(value, bool):
        yield str(value)


def value_tokens(text: str) -> List[str]:
    return [token.rstrip(".,") for token in VALUE_TOKEN_RE.findall(text or "")]


def normalize_value(value: str) -> str:
    return re.sub(r"[\s$,]", "", str(value)).lower()
