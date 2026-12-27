import json
import os
from typing import Any, Dict

from dotenv import load_dotenv

from config import OPENAI_BASE_URL, OPENAI_MODEL


load_dotenv(override=True)


def safe_json_loads(value: str) -> Dict[str, Any]:
    if not value:
        return {"_raw_model_output": value, "_parse_error": "Model output was empty."}

    text = value.strip()
    if text.startswith("```json"):
        text = text.replace("```json", "", 1).strip()
    if text.startswith("```"):
        text = text.replace("```", "", 1).strip()
    if text.endswith("```"):
        text = text[:-3].strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass

    return {"_raw_model_output": value, "_parse_error": "Model output was not valid JSON."}


MOCK_FIXES = {
    "tool_loop":           "Stop the agent after two identical calls and make it change its arguments or hand back.",
    "handoff_ping_pong":   "Give the router a rule for who owns this step, or a maximum number of handoffs.",
    "redundant_call":      "Cache tool results in the graph state and read them before calling again.",
    "ungrounded_argument": "Pass IDs only from tool results; validate arguments against earlier outputs before calling.",
    "schema_violation":    "Validate tool arguments against the schema and return the error to the model.",
    "ignored_error":       "Route tool errors to a retry or fallback node instead of the final answer.",
    "unsupported_claim":   "Build the final answer from tool outputs in the state, not from the model's memory.",
    "token_blowup":        "Trim the context passed to this agent and summarize long tool outputs.",
}


def mock_response(system_prompt: str, user_prompt: str) -> Dict[str, Any]:
    if "agent trace reviewer" in system_prompt:
        root = json.loads(user_prompt.split("Root cause:", 1)[-1].split("Downstream:", 1)[0])
        return {
            "summary": f"The run went wrong at step {root['step']} in '{root['agent']}': {root['detail']}",
            "fix":     MOCK_FIXES.get(root["issue"], "Review this step."),
        }
    return {"message": "Mock response"}


def run_json_llm(system_prompt: str, user_prompt: str) -> Dict[str, Any]:
    if os.getenv("MOCK_MODE", "false").lower() == "true":
        return mock_response(system_prompt, user_prompt)

    from openai import OpenAI

    client = OpenAI(
        api_key=os.getenv("OPENAI_API_KEY", "EMPTY"),
        base_url=os.getenv("OPENAI_BASE_URL", OPENAI_BASE_URL),
    )

    try:
        response = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", OPENAI_MODEL),
            temperature=0.0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
    except Exception as exc:
        return {"error": f"LLM request failed: {exc}"}

    return safe_json_loads(response.choices[0].message.content)
