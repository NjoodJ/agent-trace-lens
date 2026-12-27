import copy
import json
import random

from generator import TOOLS, build_trace
from tools.attribution import find_root_cause, run_all_checks
from utils.adapters import from_openai_messages


def base_trace():
    return {
        "trace_id": "t",
        "goal": "Find flights from RUH to JED on March 3",
        "tools": TOOLS,
        "steps": [
            {"id": 1, "agent": "planner", "type": "handoff", "to": "flight_agent"},
            {"id": 2, "agent": "flight_agent", "type": "tool_call", "tool": "search_flights",
             "args": {"origin": "RUH", "destination": "JED", "date": "2027-03-03"}},
            {"id": 3, "agent": "search_flights", "type": "tool_result", "call_id": 2, "tool": "search_flights",
             "output": {"flights": [{"flight_id": "SV1020", "price": 420}]}},
            {"id": 4, "agent": "responder", "type": "final", "content": "Cheapest is SV1020 at $420."},
        ],
    }


def issues(trace):
    return {(f["issue"], f["step"]) for f in run_all_checks(trace)}


def test_clean_trace_has_no_findings():
    assert issues(base_trace()) == set()


def test_unsupported_price_in_final_answer():
    trace = base_trace()
    trace["steps"][3]["content"] = "Cheapest is SV1020 at $380."
    assert ("unsupported_claim", 4) in issues(trace)


def test_ungrounded_argument():
    trace = base_trace()
    trace["steps"].insert(3, {"id": 10, "agent": "booking_agent", "type": "tool_call", "tool": "book",
                              "args": {"flight_id": "SV9999", "passenger": "Sara"}})
    assert ("ungrounded_argument", 10) in issues(trace)


def test_schema_violation_wrong_type():
    trace = base_trace()
    trace["steps"][1]["args"]["cabin"] = "first"
    assert ("schema_violation", 2) in issues(trace)


def test_tool_loop_and_no_redundant_double_count():
    trace = base_trace()
    call, result = trace["steps"][1], trace["steps"][2]
    steps = [trace["steps"][0]]
    for i in range(4):
        c = dict(call, id=10 + 2 * i)
        r = dict(result, id=11 + 2 * i, call_id=10 + 2 * i)
        steps += [c, r]
    trace["steps"] = steps + [dict(trace["steps"][3], id=30)]
    found = issues(trace)
    assert ("tool_loop", 12) in found
    assert not any(issue == "redundant_call" for issue, _ in found)


def test_retry_after_error_is_not_ignored_error():
    trace = base_trace()
    failed = {"id": 2, "agent": "flight_agent", "type": "tool_call", "tool": "search_flights",
              "args": trace["steps"][1]["args"]}
    error = {"id": 3, "agent": "search_flights", "type": "tool_result", "call_id": 2, "tool": "search_flights",
             "error": "timeout"}
    trace["steps"] = [trace["steps"][0], failed, error] + [dict(s, id=s["id"] + 2) for s in trace["steps"][1:]]
    trace["steps"][4]["call_id"] = 4
    assert not any(issue == "ignored_error" for issue, _ in issues(trace))


def test_root_cause_prefers_upstream_cause():
    rng = random.Random(3)
    trace, truth = build_trace(rng, "ungrounded_argument")
    root = find_root_cause(run_all_checks(trace))
    assert (root["issue"], root["step"], root["agent"]) == ("ungrounded_argument", truth["step"], truth["agent"])


def test_every_injection_is_localized():
    rng = random.Random(7)
    for injection in ["tool_loop", "handoff_ping_pong", "redundant_call", "schema_violation",
                      "ignored_error", "unsupported_claim", "token_blowup"]:
        trace, truth = build_trace(rng, injection)
        assert (truth["issue"], truth["step"]) in issues(trace), injection


def test_openai_messages_adapter():
    messages = [
        {"role": "user", "content": "Weather in Riyadh?"},
        {"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "get_weather", "arguments": json.dumps({"city": "Riyadh"})}}]},
        {"role": "tool", "tool_call_id": "c1", "name": "get_weather", "content": json.dumps({"temp_c": 31})},
        {"role": "assistant", "content": "It is 31°C in Riyadh."},
    ]
    tools = [{"type": "function", "function": {"name": "get_weather", "parameters": {
        "type": "object", "required": ["city"], "properties": {"city": {"type": "string"}}}}}]

    trace = from_openai_messages(copy.deepcopy(messages), tools)
    assert [s["type"] for s in trace["steps"]] == ["tool_call", "tool_result", "final"]
    assert issues(trace) == set()

    messages[3]["content"] = "It is 35°C in Riyadh."
    assert ("unsupported_claim", 3) in issues(from_openai_messages(messages, tools))
