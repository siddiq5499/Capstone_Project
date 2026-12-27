import json
import math

CONTRACT = {
    "reasoning": {"type": "string", "description": "one sentence"},
    "customer_name": {"type": "string", "nullable": True},
    "product": {"type": "string", "nullable": True},
    "issue_type": {
        "type": "string",
        "allowed": ["billing", "technical", "cancellation", "other"],
    },
    "urgency": {"type": "string", "allowed": ["urgent", "normal", "low"]},
    "refund_requested": {"type": "boolean"},
    "amount_inr": {"type": "number", "nullable": True},
}


def clean_for_prompt(text):
    return " ".join(text.replace("!", "").split())


def build_prompt(text, feedback=""):
    lines = ["Write only valid JSON following this contract", json.dumps(CONTRACT)]
    if feedback:
        lines.append(feedback)
    lines.append("MESSAGE: " + text)
    return "\n".join(lines)


def invalid_constant(token):
    raise ValueError("Invalid JSON number " + token)


def parse(raw):
    result = json.loads(raw, parse_constant=invalid_constant)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result


def check(result):
    problems = []
    types = {"string": (str,), "boolean": (bool,), "number": (int, float)}
    for key, rule in CONTRACT.items():
        if key not in result:
            problems.append("missing " + key)
            continue
        value = result[key]
        if value is None and rule.get("nullable"):
            continue
        if type(value) not in types[rule["type"]] or (
            type(value) == float and not math.isfinite(value)
        ):
            problems.append("wrong type for " + key)
        elif "allowed" in rule and value not in rule["allowed"]:
            problems.append("invalid value for " + key)
    return problems
