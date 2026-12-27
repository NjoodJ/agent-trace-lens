import json
import re
from typing import Any, Dict, List, Set

from config import MIN_GROUNDED_VALUE_LENGTH
from utils.findings import make_finding
from utils.trace import flatten_values, normalize_value, value_tokens


MONTHS = {
    name: index for index, name in enumerate(
        ["january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"], 1)
}
MONTH_DAY_RE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\b|\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")\b")
ISO_DATE_RE = re.compile(r"^\d{4}-(\d{2})-(\d{2})$")


def date_fragments(text: str) -> Set[str]:
    fragments = set()
    for match in MONTH_DAY_RE.finditer((text or "").lower()):
        month = match.group(1) or match.group(4)
        day = match.group(2) or match.group(3)
        fragments.add(f"{MONTHS[month]:02d}-{int(day):02d}")
    return fragments


def build_corpus(trace: Dict[str, Any], until_step: int) -> Dict[str, Any]:
    texts = [trace.get("goal", "")]
    for step in trace["steps"]:
        if step["id"] >= until_step:
            break
        if step["type"] == "tool_result" and not step.get("error"):
            texts.append(json.dumps(step.get("output"), ensure_ascii=False))

    joined = " ".join(texts)
    return {
        "values": {normalize_value(token) for token in value_tokens(joined)} | {normalize_value(joined)},
        "text":   normalize_value(joined),
        "dates":  date_fragments(trace.get("goal", "")),
    }


def is_grounded(token: str, corpus: Dict[str, Any], min_length: int = MIN_GROUNDED_VALUE_LENGTH) -> bool:
    value = normalize_value(token)
    if len(value) < min_length:
        return True
    if value in corpus["values"]:
        return True
    if len(value) >= 4 and value in corpus["text"]:
        return True

    iso = ISO_DATE_RE.match(token)
    return bool(iso and f"{iso.group(1)}-{iso.group(2)}" in corpus["dates"])


def find_ungrounded_arguments(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    schemas = trace.get("tools") or {}
    findings = []

    for step in trace["steps"]:
        if step["type"] != "tool_call":
            continue

        corpus = build_corpus(trace, step["id"])
        properties = (schemas.get(step.get("tool")) or {}).get("properties", {})
        ungrounded = []

        for name, value in (step.get("args") or {}).items():
            if "enum" in properties.get(name, {}):
                continue
            for raw in flatten_values(value):
                tokens = value_tokens(raw) or []
                ungrounded += [f"{name}={token}" for token in tokens if not is_grounded(token, corpus)]

        if ungrounded:
            findings.append(make_finding(
                "ungrounded_argument", step,
                f"{step['tool']} was called with values that appear nowhere in the request or earlier tool results: "
                + ", ".join(ungrounded) + ".",
                extra={"values": ungrounded},
            ))

    return findings


def find_unsupported_claims(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = []

    for step in trace["steps"]:
        if step["type"] != "final":
            continue

        corpus = build_corpus(trace, step["id"])
        unsupported = [token for token in value_tokens(step.get("content", "")) if not is_grounded(token, corpus, min_length=2)]

        if unsupported:
            findings.append(make_finding(
                "unsupported_claim", step,
                "The final answer states values no tool returned: " + ", ".join(unsupported) + ".",
                extra={"values": unsupported},
            ))

    return findings


def run_grounding_checks(trace: Dict[str, Any]) -> List[Dict[str, Any]]:
    return find_ungrounded_arguments(trace) + find_unsupported_claims(trace)
