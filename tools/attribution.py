from typing import Any, Dict, List, Optional

from constants import CAUSAL_PRIORITY


def find_root_cause(findings: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not findings:
        return None

    ordered = sorted(findings, key=lambda f: (CAUSAL_PRIORITY[f["issue"]], f["step"]))
    root = ordered[0]
    downstream = [f for f in findings if f is not root and f["step"] >= root["step"]]

    return {
        "issue":      root["issue"],
        "step":       root["step"],
        "agent":      root["agent"],
        "detail":     root["detail"],
        "downstream": [{"issue": f["issue"], "step": f["step"], "agent": f["agent"]} for f in downstream],
    }


def run_all_checks(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    from tools.control_checks import run_control_checks
    from tools.grounding_checks import run_grounding_checks
    from tools.tool_checks import run_tool_checks

    findings = run_control_checks(trace) + run_tool_checks(trace) + run_grounding_checks(trace)
    return sorted(findings, key=lambda f: f["step"])
