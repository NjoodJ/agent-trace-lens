import json
import re
from pathlib import Path
from typing import Any, Dict, List

from constants import SEVERITY_ORDER


SEVERITY_ICONS = {
    "critical": "🟥",
    "high":     "🟧",
    "medium":   "🟨",
    "low":      "⬜",
}


def _safe(text: Any, limit: int = 48) -> str:
    text = re.sub(r"[;#:{}\"<>]", " ", str(text))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _participant(name: str) -> str:
    return re.sub(r"\W", "_", name)


def sequence_diagram(trace: Dict[str, Any], findings: List[Dict[str, Any]], root_step: int = None) -> str:
    flagged = {}
    for finding in findings:
        flagged.setdefault(finding["step"], []).append(finding["issue"])

    agents, tools = [], []
    for step in trace["steps"]:
        if step["type"] == "tool_result":
            tools.append(step.get("tool") or step["agent"])
        else:
            agents.append(step["agent"])
            if step["type"] == "handoff" and step.get("to"):
                agents.append(step["to"])
        if step["type"] == "tool_call":
            tools.append(step["tool"])

    lines = ["sequenceDiagram", "    actor user as User"]
    for name in dict.fromkeys(agents):
        lines.append(f"    participant {_participant(name)} as {name}")
    for name in dict.fromkeys(tools):
        lines.append(f"    participant {_participant(name)}_tool as 🔧 {name}")

    first_agent = trace["steps"][0]["agent"]
    lines.append(f"    user->>{_participant(first_agent)}: {_safe(trace.get('goal', 'request'))}")

    for step in trace["steps"]:
        agent = _participant(step["agent"])
        kind = step["type"]

        if kind == "llm":
            lines.append(f"    Note over {agent}: {step['id']}. {_safe(step.get('content', 'thinking'), 40)}")
        elif kind == "handoff":
            lines.append(f"    {agent}->>{_participant(step['to'])}: {step['id']}. handoff")
        elif kind == "tool_call":
            args = ", ".join(f"{k}={v}" for k, v in (step.get("args") or {}).items())
            lines.append(f"    {agent}->>{_participant(step['tool'])}_tool: {step['id']}. {_safe(args, 44)}")
        elif kind == "tool_result":
            tool = _participant(step.get("tool") or step["agent"])
            caller = next((s for s in trace["steps"] if s["id"] == step.get("call_id")), None)
            target = _participant(caller["agent"]) if caller else agent
            status = f"error {_safe(step['error'], 30)}" if step.get("error") else "ok"
            lines.append(f"    {tool}_tool-->>{target}: {status}")
        elif kind == "final":
            lines.append(f"    {agent}->>user: {step['id']}. {_safe(step.get('content', ''), 44)}")

        if step["id"] in flagged:
            marker = "🎯 ROOT CAUSE" if step["id"] == root_step else "❌"
            owner = _participant(step["agent"]) if kind != "tool_result" else agent
            lines.append(f"    Note over {owner}: {marker} {', '.join(flagged[step['id']])}")

    return "\n".join(lines)


def write_report(state: Dict[str, Any], output_dir: Path) -> Path:
    trace = state["trace"]
    findings = sorted(state.get("findings") or [], key=lambda f: -SEVERITY_ORDER[f["severity"]])
    root = state.get("root_cause")
    explanation = state.get("explanation") or {}
    trace_id = trace.get("trace_id", "trace")

    agents = sorted({s["agent"] for s in trace["steps"] if s["type"] != "tool_result"})
    tokens = sum(int(s.get("tokens") or 0) for s in trace["steps"])
    calls = sum(1 for s in trace["steps"] if s["type"] == "tool_call")

    lines = [
        f"# Trace Report — `{trace_id}`",
        "",
        f"> **Goal:** {trace.get('goal', '')}",
        "",
        "| Steps | Agents | Tool calls | Tokens | Verdict |",
        "|-------|--------|------------|--------|---------|",
        f"| {len(trace['steps'])} | {len(agents)} | {calls} | {tokens:,} | "
        + ("✅ clean" if not findings else f"❌ {len(findings)} issues") + " |",
        "",
    ]

    if root:
        lines += [
            "## 🎯 Root cause",
            "",
            f"**Step {root['step']} · `{root['agent']}` · `{root['issue']}`**",
            "",
            root["detail"],
            "",
        ]
        if explanation.get("summary"):
            lines += [f"**What happened:** {explanation['summary']}", ""]
        if explanation.get("fix"):
            lines += [f"**Fix:** {explanation['fix']}", ""]

    if findings:
        lines += ["## Findings", "", "| | Step | Agent | Issue | Detail |", "|---|------|-------|-------|--------|"]
        lines += [f"| {SEVERITY_ICONS[f['severity']]} | {f['step']} | `{f['agent']}` | `{f['issue']}` | {f['detail']} |"
                  for f in findings]
        lines.append("")

    lines += [
        "## Run diagram",
        "",
        "```mermaid",
        sequence_diagram(trace, findings, root["step"] if root else None),
        "```",
    ]

    path = output_dir / f"{trace_id}_report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (output_dir / f"{trace_id}_findings.json").write_text(
        json.dumps({"root_cause": root, "findings": findings, "explanation": explanation}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return path
