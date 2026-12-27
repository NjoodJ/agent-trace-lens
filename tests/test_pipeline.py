import pytest

from agents import attribution_node, control_node, grounding_node, judge_node, load_node, report_node, tool_node


@pytest.fixture(autouse=True)
def mock_mode(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")


def run_nodes(path):
    state = {"trace_path": path, "errors": []}
    for node in [load_node, control_node, tool_node, grounding_node, attribution_node, judge_node, report_node]:
        state.update(node(state))
    return state


def test_clean_example():
    state = run_nodes("examples/clean_booking.json")
    assert state["findings"] == []
    assert state["root_cause"] is None


def test_hallucinated_id_example():
    state = run_nodes("examples/hallucinated_flight_id.json")
    assert state["root_cause"]["issue"] == "ungrounded_argument"
    assert state["root_cause"]["agent"] == "booking_agent"
    assert "mermaid" in open(state["report_path"], encoding="utf-8").read()


def test_bad_path_is_reported():
    state = load_node({"trace_path": "examples/missing.json", "errors": []})
    assert state["trace"] is None and state["errors"]
    assert report_node(state)["report_path"] is None


def test_graph_end_to_end():
    pytest.importorskip("langgraph")
    from graph import build_graph

    final = build_graph().invoke({"trace_path": "examples/search_loop.json", "errors": []})
    assert final["root_cause"]["issue"] == "tool_loop"
