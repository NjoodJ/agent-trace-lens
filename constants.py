ISSUE_TYPES = [
    "tool_loop",
    "handoff_ping_pong",
    "redundant_call",
    "ungrounded_argument",
    "schema_violation",
    "ignored_error",
    "unsupported_claim",
    "token_blowup",
]

SEVERITY = {
    "ungrounded_argument": "critical",
    "unsupported_claim":   "critical",
    "ignored_error":       "high",
    "schema_violation":    "high",
    "tool_loop":           "high",
    "handoff_ping_pong":   "medium",
    "redundant_call":      "low",
    "token_blowup":        "low",
}

CAUSAL_PRIORITY = {
    "schema_violation":    0,
    "ungrounded_argument": 0,
    "ignored_error":       1,
    "tool_loop":           2,
    "handoff_ping_pong":   2,
    "unsupported_claim":   3,
    "redundant_call":      4,
    "token_blowup":        5,
}

SEVERITY_ORDER = {
    "none":     0,
    "low":      1,
    "medium":   2,
    "high":     3,
    "critical": 4,
}

AGENT_NAMES = {
    "load_agent":        "Load Trace",
    "control_agent":     "Control Flow Checks",
    "tool_agent":        "Tool Checks",
    "grounding_agent":   "Grounding Checks",
    "attribution_agent": "Root Cause",
    "judge_agent":       "Explanation",
    "report_agent":      "Report",
}
