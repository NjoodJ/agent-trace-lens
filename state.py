from typing import Any, Dict, List, Optional, TypedDict


class LensState(TypedDict, total=False):
    trace_path: Optional[str]
    trace: Optional[Dict[str, Any]]

    findings: List[Dict[str, Any]]
    root_cause: Optional[Dict[str, Any]]
    explanation: Optional[Dict[str, Any]]
    report_path: Optional[str]

    errors: List[str]
