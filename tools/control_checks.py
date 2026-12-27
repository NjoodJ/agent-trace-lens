from typing import Any, Dict, List

from config import LOOP_MIN_REPEATS, PING_PONG_MIN_CYCLES, STEP_TOKEN_BUDGET, TRACE_TOKEN_BUDGET
from utils.findings import make_finding
from utils.trace import call_key, result_for, tool_calls


def find_tool_loops(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = []
    calls = tool_calls(trace)
    run_start = 0

    for index in range(1, len(calls) + 1):
        same = index < len(calls) and call_key(calls[index]) == call_key(calls[run_start]) \
            and calls[index]["agent"] == calls[run_start]["agent"]
        if same:
            continue

        run_length = index - run_start
        if run_length >= LOOP_MIN_REPEATS:
            first = calls[run_start]
            run = calls[run_start:index]
            succeeded = [i for i, c in enumerate(run[:-1]) if not result_for(trace, c).get("error")]
            flagged = run[succeeded[0] + 1] if succeeded else run[1]
            findings.append(make_finding(
                "tool_loop", flagged,
                f"'{first['agent']}' called {first['tool']} with the same arguments {run_length} times in a row.",
                extra={"repeats": run_length, "steps": [c["id"] for c in calls[run_start:index]]},
            ))
        run_start = index

    return findings


def find_handoff_ping_pong(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = []
    steps = trace["steps"]
    handoffs = []

    for step in steps:
        if step["type"] == "tool_call":
            handoffs = []
        elif step["type"] == "handoff":
            handoffs.append(step)

            if len(handoffs) >= 2 * PING_PONG_MIN_CYCLES:
                window = handoffs[-2 * PING_PONG_MIN_CYCLES:]
                pairs = {(h["agent"], h.get("to")) for h in window}
                agents = {h["agent"] for h in window}
                if len(agents) == 2 and len(pairs) == 2:
                    findings.append(make_finding(
                        "handoff_ping_pong", window[2],
                        f"'{window[0]['agent']}' and '{window[0].get('to')}' handed the task back and forth "
                        f"{len(window)} times without calling any tool.",
                        extra={"steps": [h["id"] for h in window]},
                    ))
                    handoffs = []

    return findings


def find_token_blowups(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = []
    total = 0
    total_flagged = False

    for step in trace["steps"]:
        tokens = int(step.get("tokens") or 0)
        total += tokens

        if tokens > STEP_TOKEN_BUDGET:
            findings.append(make_finding(
                "token_blowup", step, f"One step used {tokens:,} tokens (budget {STEP_TOKEN_BUDGET:,}).",
                extra={"tokens": tokens},
            ))
        elif total > TRACE_TOKEN_BUDGET and not total_flagged:
            findings.append(make_finding(
                "token_blowup", step, f"The run passed {TRACE_TOKEN_BUDGET:,} tokens in total at this step.",
                extra={"tokens": total},
            ))
            total_flagged = True

    return findings


def run_control_checks(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    return find_tool_loops(trace) + find_handoff_ping_pong(trace) + find_token_blowups(trace)
