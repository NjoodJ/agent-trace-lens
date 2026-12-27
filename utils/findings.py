from typing import Any, Dict, Optional

from constants import SEVERITY


def make_finding(issue: str, step: Dict[str, Any], detail: str, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "issue":    issue,
        "severity": SEVERITY[issue],
        "step":     int(step["id"]),
        "agent":    step["agent"],
        "detail":   detail,
        "extra":    extra or {},
    }
