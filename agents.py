import json
from typing import Any, Dict

from config import OUTPUT_DIR
from llm import run_json_llm
from prompts import EXPLAIN_PROMPT
from tools.attribution import find_root_cause
from tools.control_checks import run_control_checks
from tools.grounding_checks import run_grounding_checks
from tools.tool_checks import run_tool_checks
from utils.report import write_report
from utils.trace import load_trace, validate_trace


def load_node(state: Dict[str, Any]) -> Dict[str, Any]:
    errors = list(state.get("errors") or [])

    try:
        trace = state.get("trace") or load_trace(state["trace_path"])
        validate_trace(trace)
    except (OSError, ValueError, KeyError) as exc:
        errors.append(f"Could not load trace: {exc}")
        trace = None

    return {"trace": trace, "findings": [], "errors": errors}


def control_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return {"findings": list(state.get("findings") or []) + run_control_checks(state["trace"])}


def tool_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return {"findings": list(state.get("findings") or []) + run_tool_checks(state["trace"])}


def grounding_node(state: Dict[str, Any]) -> Dict[str, Any]:
    findings = list(state.get("findings") or []) + run_grounding_checks(state["trace"])
    return {"findings": sorted(findings, key=lambda f: f["step"])}


def attribution_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return {"root_cause": find_root_cause(state.get("findings") or [])}


def judge_node(state: Dict[str, Any]) -> Dict[str, Any]:
    root = state.get("root_cause")
    if not root:
        return {"explanation": {}}

    user_prompt = (
        f"Goal: {state['trace'].get('goal', '')}\n"
        f"Root cause: {json.dumps({k: root[k] for k in ['issue', 'step', 'agent', 'detail']}, ensure_ascii=False)}\n"
        f"Downstream: {json.dumps(root['downstream'], ensure_ascii=False)}"
    )
    result = run_json_llm(EXPLAIN_PROMPT, user_prompt)

    if "error" in result or "_parse_error" in result or "summary" not in result:
        errors = list(state.get("errors") or [])
        errors.append(f"Explanation failed: {result.get('error') or result.get('_parse_error') or 'missing summary'}")
        return {"explanation": {}, "errors": errors}

    return {"explanation": result}


def report_node(state: Dict[str, Any]) -> Dict[str, Any]:
    if not state.get("trace"):
        return {"report_path": None}
    return {"report_path": str(write_report(state, OUTPUT_DIR))}
