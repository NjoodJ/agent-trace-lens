<p align="center"><img src="assets/banner.png" width="100%"></p>

# agent-trace-lens 🔍

**Find the exact step where a multi-agent run went wrong, and the agent that owns it.**

A multi-agent run that ends with a wrong answer usually fails long before the answer. A booking agent invents a flight ID at step 19, the responder repeats it at step 21, and the user sees a confident confirmation for a flight that does not exist. agent-trace-lens reads the trace, flags every broken step, walks back to the **root cause**, and draws the run as a sequence diagram with the failure marked.

![python](https://img.shields.io/badge/python-3.10%2B-6a3fb5) ![langgraph](https://img.shields.io/badge/LangGraph-agents-4b1d8f) ![tests](https://img.shields.io/badge/tests-13%20passing-9a7fd6) ![input](https://img.shields.io/badge/input-trace%20JSON%20·%20OpenAI%20messages-cdbfee)

<p align="center"><img src="assets/example_trace.png" width="900"></p>

---

## What it catches

| Issue | Severity | The run… | How it is detected |
|-------|----------|----------|--------------------|
| `ungrounded_argument` | 🟥 critical | calls a tool with an ID, number or date that the user never gave and no tool returned | Every argument value is matched against the request and all **earlier** tool outputs |
| `unsupported_claim` | 🟥 critical | states a price, ID or number in the final answer that no tool returned | Same grounding check on the final answer |
| `ignored_error` | 🟧 high | gets a tool error and finishes without retrying or handling it | Error result, no later call to that tool, final answer exists |
| `schema_violation` | 🟧 high | passes a missing, unknown, wrong-type or out-of-enum argument | Tool JSON schema |
| `tool_loop` | 🟧 high | repeats the same call with the same arguments 3+ times | Consecutive identical call keys; retries after an error don't count |
| `handoff_ping_pong` | 🟨 medium | bounces the task between two agents without doing any work | A→B→A→B with no tool call in between |
| `redundant_call` | ⬜ low | calls a tool again with arguments that already succeeded | Successful-call cache |
| `token_blowup` | ⬜ low | spends more than the step or run token budget | Token counts per step |

The detectors find the faults, and the LLM explains them. All detection and attribution is deterministic. The LLM (optional) only explains the root cause and suggests a fix, so it cannot report a fault that isn't in the trace.

---

## Architecture

```mermaid
flowchart LR
    T[trace.json<br/>or OpenAI messages] --> L[load_agent]
    L -->|invalid| R
    L --> C[control_agent<br/>loops · ping-pong · tokens]
    C --> K[tool_agent<br/>schema · ignored errors · redundant calls]
    K --> G[grounding_agent<br/>ungrounded args · unsupported claims]
    G --> A{attribution_agent<br/>root cause}
    A -->|clean| R[report_agent]
    A -->|faulty| J[judge_agent<br/>LLM explanation + fix]
    J --> R
    R --> O[(report.md<br/>mermaid run diagram<br/>findings.json)]

    style A fill:#6a3fb5,color:#fff
    style J fill:#cdbfee
```

### Root-cause attribution

One bad step usually triggers others. The attribution agent ranks findings by **causal priority** and then by step:

```mermaid
flowchart LR
    P0["0 · bad input<br/>schema_violation<br/>ungrounded_argument"] --> P1["1 · unhandled failure<br/>ignored_error"]
    P1 --> P2["2 · stuck control flow<br/>tool_loop · handoff_ping_pong"]
    P2 --> P3["3 · wrong output<br/>unsupported_claim"]
    P3 --> P4["4–5 · waste<br/>redundant_call · token_blowup"]
```

A hallucinated ID passed to `book` (priority 0) is the root cause. The same ID showing up in the final answer (priority 3) is reported as **downstream**, not as a second root cause.

---

## Benchmark

`generator.py` builds realistic travel-booking runs with five agents (planner, flight, hotel, booking, responder) and four tools. **Clean runs** include the things that should *not* be flagged:

- a retry after a transient timeout
- a second search on an alternative date the user allowed ("June 9 or June 10")
- an extra planner → flight agent → planner check-in
- prices written as `$1,234` when the tool returned `1234`, and departure times copied from results

**Faulty runs** get one injected fault at a known step, from one known agent.

| | Value |
|---|---|
| Traces | 2,000 (1,405 faulty · 595 clean) |
| Average length | 17 steps |
| Step-level precision / recall, every issue type | **1.000 / 1.000** |
| Root cause: correct step **and** agent | **100.0%** |
| False alarms on clean runs | **0.0%** |

<p align="center"><img src="assets/benchmark.png" width="760"></p>

**What this does and does not show.** The traces are synthetic, and I wrote both the generator and the detectors, so a perfect score shows that the logic is right: every fault is found at the right step, nothing is flagged in 595 clean runs that include legitimate retries and re-searches, and the blame lands on the agent that caused the fault rather than the one that repeated it. It does not show real-world accuracy. On real traces, grounding has a known blind spot: values the model derives correctly (unit conversions, computed totals, dates such as "next Friday") are flagged as ungrounded. Run it on your own logs with the OpenAI adapter below.

```bash
python benchmark.py --n 2000
```

---

## Example

```bash
python app.py examples/hallucinated_flight_id.json
```

```
[Grounding Checks]
  findings so far: 2

[Root Cause]
  step 19 · booking_agent · ungrounded_argument

[Explanation]
  Pass IDs only from tool results; validate arguments against earlier outputs before calling.
```

| | Step | Agent | Issue | Detail |
|---|------|-------|-------|--------|
| 🟥 | 19 | `booking_agent` | `ungrounded_argument` | book was called with values that appear nowhere in the request or earlier tool results: flight_id=TK1269. |
| 🟥 | 21 | `responder` | `unsupported_claim` | The final answer states values no tool returned: TK1269. |

The report includes the Mermaid run diagram at the top of this page; GitHub renders it directly. Other examples: `clean_booking.json`, `search_loop.json`, `ignored_hotel_error.json`.

---

## Use it on your own runs

**OpenAI / vLLM function-calling logs** (`{"messages": [...], "tools": [...]}`):

```bash
python app.py my_run.json --openai-messages
```

**Any framework**: export steps in this format:

```json
{
  "trace_id": "run-42",
  "goal": "the user's request",
  "tools": {"book": {"required": ["flight_id"], "properties": {"flight_id": {"type": "string"}}}},
  "steps": [
    {"id": 1, "agent": "planner", "type": "llm", "content": "...", "tokens": 420},
    {"id": 2, "agent": "planner", "type": "handoff", "to": "booking_agent"},
    {"id": 3, "agent": "booking_agent", "type": "tool_call", "tool": "book", "args": {"flight_id": "SV1020"}},
    {"id": 4, "agent": "book", "type": "tool_result", "call_id": 3, "output": {"booking_id": "BK-1"}},
    {"id": 5, "agent": "responder", "type": "final", "content": "Booked SV1020, booking BK-1."}
  ]
}
```

---

## Project Structure

```
agent-trace-lens/
│
├── app.py                 CLI runner
├── graph.py               LangGraph state machine
├── agents.py              *_node functions
├── state.py               LensState
├── prompts.py             explanation prompt
├── llm.py                 OpenAI-compatible client + MOCK_MODE
├── constants.py           issue types, severities, causal priority
├── config.py              budgets and thresholds
├── generator.py           synthetic multi-agent traces
├── benchmark.py           injected-fault benchmark
│
├── tools/
│   ├── control_checks.py
│   ├── tool_checks.py
│   ├── grounding_checks.py
│   └── attribution.py
│
├── utils/
│   ├── trace.py
│   ├── adapters.py        OpenAI messages → trace
│   ├── report.py          Markdown + Mermaid sequence diagram
│   └── findings.py
│
├── examples/
└── tests/
```

---

## Installation & Running

```bash
conda create -n trace-lens python=3.11 -y
conda activate trace-lens

pip install -r requirements.txt
cp .env.example .env

python app.py examples/search_loop.json
```

Set `MOCK_MODE=true` to run without a model; the explanation then comes from a fix template per issue type.

---

## Tests

```bash
pytest
```

13 tests: each detector on hand-written traces, retries that must **not** count as ignored errors, loops that must not also count as redundant calls, root-cause choice, the OpenAI adapter, and the compiled graph.

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Orchestration | LangGraph |
| Detection | Plain Python, no model needed |
| Explanation | Any OpenAI-compatible LLM (vLLM, Ollama, OpenAI) |
| Report | Markdown + Mermaid · Matplotlib |
| CI | GitHub Actions |
