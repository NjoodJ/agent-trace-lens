from typing import Any, Dict

from langgraph.graph import END, StateGraph

from agents import attribution_node, control_node, grounding_node, judge_node, load_node, report_node, tool_node
from state import LensState


def after_load(state: Dict[str, Any]) -> str:
    return "control_agent" if state.get("trace") else "report_agent"


def after_attribution(state: Dict[str, Any]) -> str:
    return "judge_agent" if state.get("root_cause") else "report_agent"


def build_graph():
    workflow = StateGraph(LensState)

    workflow.add_node("load_agent",        load_node)
    workflow.add_node("control_agent",     control_node)
    workflow.add_node("tool_agent",        tool_node)
    workflow.add_node("grounding_agent",   grounding_node)
    workflow.add_node("attribution_agent", attribution_node)
    workflow.add_node("judge_agent",       judge_node)
    workflow.add_node("report_agent",      report_node)

    workflow.set_entry_point("load_agent")

    workflow.add_conditional_edges(
        "load_agent",
        after_load,
        {"control_agent": "control_agent", "report_agent": "report_agent"},
    )
    workflow.add_edge("control_agent",     "tool_agent")
    workflow.add_edge("tool_agent",        "grounding_agent")
    workflow.add_edge("grounding_agent",   "attribution_agent")

    workflow.add_conditional_edges(
        "attribution_agent",
        after_attribution,
        {"judge_agent": "judge_agent", "report_agent": "report_agent"},
    )
    workflow.add_edge("judge_agent",       "report_agent")
    workflow.add_edge("report_agent",      END)

    return workflow.compile()
