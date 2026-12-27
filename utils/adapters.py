import json
from typing import Any, Dict, List, Optional


def from_openai_messages(
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]] = None,
    agent: str = "assistant",
) -> Dict[str, Any]:
    steps: List[Dict[str, Any]] = []
    call_ids: Dict[str, int] = {}
    goal = ""

    def add(**fields):
        step = {"id": len(steps) + 1, **fields}
        steps.append(step)
        return step

    for message in messages:
        role = message.get("role")

        if role == "user" and not goal:
            goal = message.get("content") or ""

        elif role == "assistant":
            name = message.get("name") or agent
            tool_calls = message.get("tool_calls") or []

            if tool_calls:
                if message.get("content"):
                    add(agent=name, type="llm", content=message["content"])
                for call in tool_calls:
                    function = call.get("function", {})
                    try:
                        args = json.loads(function.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {"_unparsed": function.get("arguments")}
                    step = add(agent=name, type="tool_call", tool=function.get("name"), args=args)
                    call_ids[call.get("id")] = step["id"]
            else:
                add(agent=name, type="final", content=message.get("content") or "")

        elif role == "tool":
            content = message.get("content") or ""
            try:
                output = json.loads(content)
            except (json.JSONDecodeError, TypeError):
                output = content

            fields = {"agent": message.get("name") or "tool", "type": "tool_result",
                      "call_id": call_ids.get(message.get("tool_call_id")), "tool": message.get("name")}
            if isinstance(output, dict) and output.get("error"):
                fields["error"] = str(output["error"])
            else:
                fields["output"] = output
            add(**fields)

    finals = [s for s in steps if s["type"] == "final"]
    for step in finals[:-1]:
        step["type"] = "llm"

    schemas = {}
    for tool in tools or []:
        function = tool.get("function", tool)
        parameters = function.get("parameters", {})
        schemas[function.get("name")] = {
            "required":   parameters.get("required", []),
            "properties": parameters.get("properties", {}),
        }

    return {"trace_id": "openai-messages", "goal": goal, "tools": schemas, "steps": steps}
